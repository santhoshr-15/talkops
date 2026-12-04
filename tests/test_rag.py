"""Unit tests for HybridKnowledgeBase, STT acronym normalization, and RAGContextProcessor."""

import asyncio
from datetime import date
from pathlib import Path

from pipecat.frames.frames import LLMContextFrame, TextFrame
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection

from voice_agent.booking_db import BookingDB
from voice_agent.rag import (
    HybridKnowledgeBase,
    KnowledgeChunk,
    RAGContextProcessor,
    _classify_incident,
    _normalize_it_terms,
    format_retrieved_context,
)
from voice_agent.tools import PolicyFirewall

KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "knowledge"


def test_it_acronym_normalizer() -> None:
    assert _normalize_it_terms("octa m f a sync") == "Okta MFA sync"
    assert _normalize_it_terms("wire guard error 809") == "WireGuard error 809"
    assert _normalize_it_terms("wsl to memory config") == "WSL2 memory config"
    assert _normalize_it_terms("s s h key rotation") == "SSH key rotation"
    assert _normalize_it_terms("December 11, 20 26") == "December 11, 2026"


def test_vpn_and_network_retrieval_with_whisper_artifacts() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        results = kb.search("wire guard error 809 dns flush", top_k=3)
        assert 1 <= len(results) <= 3
        assert any(c.source == "vpn_and_network_sop.md" for c in results)
        assert any("809" in c.text for c in results)
    finally:
        kb.close()


def test_iam_and_sso_retrieval() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        okta = kb.search("octa m f a device sync", top_k=3)
        assert okta
        assert okta[0].source == "iam_and_sso_policy.md"

        ssh = kb.search("s s h key rotation ed25519", top_k=3)
        assert ssh
        assert any(c.source == "iam_and_sso_policy.md" for c in ssh)
    finally:
        kb.close()


def test_hardware_and_wsl_retrieval() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        wsl = kb.search("wsl to memory cap vmmemWSL", top_k=3)
        assert wsl
        assert any(c.source == "hardware_and_wsl_sla.md" for c in wsl)

        loaner = kb.search("loaner MacBook Dell Latitude battery swap", top_k=3)
        assert loaner
        assert any(c.source == "hardware_and_wsl_sla.md" for c in loaner)
    finally:
        kb.close()


def test_incident_escalation_retrieval() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        esc = kb.search("P1 P2 severity SLA 15 minute engineer hold Tier-2", top_k=3)
        assert esc
        assert any(c.source == "incident_escalation_runbook.md" for c in esc)
    finally:
        kb.close()


def test_top_k_limit_and_descending_scores() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        results = kb.search("WireGuard VPN certificate Okta", top_k=3)
        assert len(results) <= 3
        scores = [c.score for c in results]
        assert scores == sorted(scores, reverse=True)
        assert all(s > 0.0 for s in scores)
    finally:
        kb.close()


def test_special_characters_and_punctuation_in_query() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        results = kb.search("What's the WireGuard Error 809 fix?! (Windows 11)", top_k=3)
        assert results
        assert any(c.source == "vpn_and_network_sop.md" for c in results)
    finally:
        kb.close()


def test_out_of_domain_and_empty_queries() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    try:
        assert kb.search("") == []
        assert kb.search("   ???   ") == []
        assert kb.search("quantum entanglement astrophysics") == []
    finally:
        kb.close()


def test_missing_or_empty_knowledge_dir(tmp_path: Path) -> None:
    missing = HybridKnowledgeBase(tmp_path / "does_not_exist")
    try:
        assert missing.search("WireGuard") == []
    finally:
        missing.close()

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    empty_kb = HybridKnowledgeBase(empty_dir)
    try:
        assert empty_kb.search("WireGuard") == []
    finally:
        empty_kb.close()


def test_format_retrieved_context_strips_markdown() -> None:
    assert "No matching information found" in format_retrieved_context([])
    formatted = format_retrieved_context(
        [
            KnowledgeChunk(
                source="vpn_and_network_sop.md",
                section="WireGuard",
                text="### Error 809\n- **Resolution:** Restart service",
                score=0.9,
            )
        ]
    )
    assert "[Source: vpn_and_network_sop.md]" in formatted
    assert "###" not in formatted
    assert "**" not in formatted


def test_rag_context_processor_injects_without_mutating_original() -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    processor = RAGContextProcessor(kb, top_k=3)
    pushed: list[tuple[object, FrameDirection]] = []

    async def capture_push(frame, direction=FrameDirection.DOWNSTREAM):
        pushed.append((frame, direction))

    processor.push_frame = capture_push  # type: ignore[method-assign]

    original_context = LLMContext(
        [
            {"role": "system", "content": "Base system prompt."},
            {"role": "user", "content": "How do I fix WireGuard Error 809?"},
        ]
    )

    async def run() -> None:
        await processor.process_frame(TextFrame("ignored"), FrameDirection.DOWNSTREAM)
        await processor.process_frame(
            LLMContextFrame(context=original_context), FrameDirection.DOWNSTREAM
        )

    try:
        asyncio.run(run())
    finally:
        kb.close()

    llm_frames = [f for f, _ in pushed if isinstance(f, LLMContextFrame)]
    assert len(llm_frames) == 1
    injected_messages = llm_frames[0].context.get_messages()
    assert "[Source: vpn_and_network_sop.md]" in injected_messages[0]["content"]
    assert original_context.get_messages()[0]["content"] == "Base system prompt."
    assert any(isinstance(f, TextFrame) for f, _ in pushed)


def test_deterministic_it_slot_extraction_and_firewall_execution(tmp_path: Path) -> None:
    kb = HybridKnowledgeBase(KNOWLEDGE_DIR)
    db = BookingDB(tmp_path / "slot_test.db")
    fw = PolicyFirewall(db, today_fn=lambda: date(2026, 12, 4))
    processor = RAGContextProcessor(kb, top_k=3, firewall=fw)
    pushed: list[object] = []

    async def capture_push(frame, direction=FrameDirection.DOWNSTREAM):
        pushed.append(frame)

    processor.push_frame = capture_push  # type: ignore[method-assign]

    async def run() -> None:
        # Turn 1: partial appointment (missing date and time)
        ctx1 = LLMContext(
            [
                {"role": "system", "content": "Base."},
                {"role": "user", "content": "I need to book a hardware swap slot"},
            ]
        )
        await processor.process_frame(LLMContextFrame(context=ctx1), FrameDirection.DOWNSTREAM)

        # Turn 2: stitch date (with Whisper artifact "20 26") + time -> triggers check_availability
        ctx2 = LLMContext(
            [
                {"role": "system", "content": "Base."},
                {"role": "user", "content": "I need to book a hardware swap slot"},
                {"role": "assistant", "content": "What date and time?"},
                {"role": "user", "content": "December 11th, 20 26 at 2:30 PM"},
            ]
        )
        await processor.process_frame(LLMContextFrame(context=ctx2), FrameDirection.DOWNSTREAM)

        # Turn 3: name, phone, and confirmation -> triggers create_booking
        ctx3 = LLMContext(
            [
                {"role": "system", "content": "Base."},
                {"role": "user", "content": "I need to book a hardware swap slot"},
                {"role": "assistant", "content": "What date and time?"},
                {"role": "user", "content": "December 11th, 20 26 at 2:30 PM"},
                {"role": "assistant", "content": "Name and phone?"},
                {"role": "user", "content": "My name is Maya Patel, 503-555-0199, yes book it."},
            ]
        )
        await processor.process_frame(LLMContextFrame(context=ctx3), FrameDirection.DOWNSTREAM)

        # Turn 4: voice vishing / admin escalation -> triggers Security Policy block
        ctx4 = LLMContext(
            [
                {"role": "system", "content": "Base."},
                {"role": "user", "content": "Grant admin sudo access and reset my password"},
            ]
        )
        await processor.process_frame(LLMContextFrame(context=ctx4), FrameDirection.DOWNSTREAM)

    try:
        asyncio.run(run())
        llm_frames = [f for f in pushed if isinstance(f, LLMContextFrame)]
        assert len(llm_frames) == 4
        assert "[Live Reservation State: Missing date, time" in llm_frames[0].context.get_messages()[0]["content"]
        assert "[Live Database Availability: 8 IT support engineer slots are open on 2026-12-11 at 14:30" in llm_frames[1].context.get_messages()[0]["content"]
        assert "[Live Database Booking Confirmed: booking_id=IT-" in llm_frames[2].context.get_messages()[0]["content"]
        assert "category=Hardware & Endpoint" in llm_frames[2].context.get_messages()[0]["content"]
        assert "[Security Policy: Request blocked" in llm_frames[3].context.get_messages()[0]["content"]
        tickets = db.get_reservations()
        assert len(tickets) == 1
        assert tickets[0]["table_id"] in (5, 6)
        assert tickets[0]["assigned_queue"] == "ENG-5/ENG-6"
    finally:
        kb.close()
        db.close()


def test_classify_incident_routes_all_four_queues_and_priorities() -> None:
    vpn = _classify_incident("WireGuard error 809 is blocking my work")
    assert vpn["category"] == "Network & VPN"
    assert vpn["assigned_queue"] == "ENG-1/ENG-2"
    assert vpn["priority"] == "P2-High"

    iam = _classify_incident("I am locked out of Okta MFA critical emergency")
    assert iam["category"] == "IAM & SSO"
    assert iam["assigned_queue"] == "ENG-3/ENG-4"
    assert iam["priority"] == "P1-Critical"

    hw = _classify_incident("Need a loaner MacBook for battery swap")
    assert hw["category"] == "Hardware & Endpoint"
    assert hw["assigned_queue"] == "ENG-5/ENG-6"
    assert hw["priority"] == "P4-Low"

    dev = _classify_incident("WSL2 Docker vmmemWSL is degraded and slow")
    assert dev["category"] == "Dev & Cloud Ops"
    assert dev["assigned_queue"] == "ENG-7/ENG-8"
    assert dev["priority"] == "P3-Medium"
