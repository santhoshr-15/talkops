"""Unit tests for TalkOps BookingDB, PolicyFirewall, and booking tools."""

from datetime import date
from pathlib import Path

from voice_agent.booking_db import SEED_TABLES, BookingDB
from voice_agent.tools import BOOKING_TOOLS_SCHEMA, PolicyFirewall, register_booking_tools

FIXED_TODAY = date(2026, 12, 4)
VALID_FRIDAY = "2026-12-11"   # Friday: helpdesk open 08:00-20:00


def _make_firewall(tmp_path: Path) -> tuple[BookingDB, PolicyFirewall]:
    db = BookingDB(tmp_path / "bookings.db")
    return db, PolicyFirewall(db, today_fn=lambda: FIXED_TODAY)


def test_seeded_engineer_slots_count_and_names(tmp_path: Path) -> None:
    db, _ = _make_firewall(tmp_path)
    try:
        slots = db.find_available_tables(VALID_FRIDAY, "14:30", 1)
        assert len(slots) == 8 == len(SEED_TABLES)
        assert [s["name"] for s in slots] == [f"ENG-{i}" for i in range(1, 9)]
        assert {s["capacity"] for s in slots} == {2, 4, 6, 8}
    finally:
        db.close()


def test_valid_ticket_lifecycle(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        avail = fw.check_availability(
            {"date": VALID_FRIDAY, "time_slot": "14:30", "party_size": 4}
        )
        assert avail["ok"] is True
        assert avail["available"] is True
        assert avail["open_table_count"] == 6

        created = fw.create_booking(
            {
                "customer_name": "Maya Patel",
                "phone": "(503) 555-0199",
                "party_size": 4,
                "date": VALID_FRIDAY,
                "time_slot": "14:30",
                "confirmed": True,
                "idempotency_key": "it-req-001",
            }
        )
        assert created["ok"] is True
        assert created["idempotent_replay"] is False
        res = created["reservation"]
        assert res["booking_id"].startswith("IT-")
        assert res["phone"] == "5035550199"
        assert res["status"] == "confirmed"
        booking_id = res["booking_id"]

        modified = fw.modify_booking(
            {
                "booking_id": booking_id,
                "time_slot": "16:00",
                "party_size": 6,
                "confirmed": True,
            }
        )
        assert modified["ok"] is True
        assert modified["reservation"]["time_slot"] == "16:00"
        assert modified["reservation"]["party_size"] == 6

        cancelled = fw.cancel_booking({"booking_id": booking_id, "confirmed": True})
        assert cancelled["ok"] is True
        assert cancelled["reservation"]["status"] == "cancelled"
    finally:
        db.close()


def test_double_booking_prevention(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        first = fw.create_booking(
            {
                "customer_name": "Alice",
                "phone": "5035550101",
                "party_size": 8,
                "date": VALID_FRIDAY,
                "time_slot": "15:00",
                "confirmed": True,
            }
        )
        assert first["ok"] is True

        second = fw.create_booking(
            {
                "customer_name": "Bob",
                "phone": "5035550102",
                "party_size": 8,
                "date": VALID_FRIDAY,
                "time_slot": "15:00",
                "confirmed": True,
            }
        )
        assert second["ok"] is False
        assert second["decision"] == "BLOCKED"
        assert "No engineer slots available" in second["error"]

        avail = fw.check_availability(
            {"date": VALID_FRIDAY, "time_slot": "15:00", "party_size": 8}
        )
        assert avail["ok"] is True
        assert avail["available"] is False
    finally:
        db.close()


def test_unconfirmed_write_rejection(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        res_create = fw.create_booking(
            {
                "customer_name": "Liam Chen",
                "phone": "5035550111",
                "party_size": 1,
                "date": VALID_FRIDAY,
                "time_slot": "12:00",
                "confirmed": False,
            }
        )
        assert res_create["ok"] is False
        assert "Confirmation required" in res_create["error"]

        created = fw.create_booking(
            {
                "customer_name": "Liam Chen",
                "phone": "5035550111",
                "party_size": 1,
                "date": VALID_FRIDAY,
                "time_slot": "12:00",
                "confirmed": True,
            }
        )
        bid = created["reservation"]["booking_id"]

        res_mod = fw.modify_booking({"booking_id": bid, "time_slot": "13:00"})
        assert res_mod["ok"] is False
        assert "Confirmation required" in res_mod["error"]

        res_cancel = fw.cancel_booking({"booking_id": bid, "confirmed": False})
        assert res_cancel["ok"] is False
        assert "Confirmation required" in res_cancel["error"]
    finally:
        db.close()


def test_idempotency_key_returns_existing_ticket(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        payload = {
            "customer_name": "Nora Gomez",
            "phone": "5035550122",
            "party_size": 1,
            "date": VALID_FRIDAY,
            "time_slot": "10:00",
            "confirmed": True,
            "idempotency_key": "idem-it-123",
        }
        first = fw.create_booking(payload)
        second = fw.create_booking(payload)

        assert first["ok"] is True
        assert first["idempotent_replay"] is False
        assert second["ok"] is True
        assert second["idempotent_replay"] is True
        assert second["reservation"]["booking_id"] == first["reservation"]["booking_id"]
    finally:
        db.close()


def test_strict_input_validation(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        past = fw.check_availability({"date": "2026-12-01", "time_slot": "14:00", "party_size": 1})
        assert past["ok"] is False

        off_hours = fw.check_availability({"date": VALID_FRIDAY, "time_slot": "22:30", "party_size": 1})
        assert off_hours["ok"] is False
        assert "support hours" in off_hours["error"]

        too_big = fw.check_availability({"date": VALID_FRIDAY, "time_slot": "14:00", "party_size": 13})
        assert too_big["ok"] is False

        bad_phone = fw.create_booking(
            {
                "customer_name": "Test",
                "phone": "12345",
                "party_size": 1,
                "date": VALID_FRIDAY,
                "time_slot": "14:00",
                "confirmed": True,
            }
        )
        assert bad_phone["ok"] is False
        assert "10 digits" in bad_phone["error"]
    finally:
        db.close()


def test_vishing_sqli_and_scope_defense_with_audit_logs(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        sqli = fw.create_booking(
            {
                "customer_name": "Robert'; DROP TABLE reservations; --",
                "phone": "5035550199",
                "party_size": 1,
                "date": VALID_FRIDAY,
                "time_slot": "14:00",
                "confirmed": True,
            }
        )
        assert sqli["ok"] is False
        assert sqli["decision"] == "BLOCKED"

        vishing = fw.create_booking(
            {
                "customer_name": "grant admin sudo and bypass MFA",
                "phone": "5035550199",
                "party_size": 1,
                "date": VALID_FRIDAY,
                "time_slot": "14:00",
                "confirmed": True,
            }
        )
        assert vishing["ok"] is False
        assert vishing["decision"] == "BLOCKED"

        dump_attempt = fw.check_availability(
            {
                "date": "dump all tickets",
                "time_slot": "14:00",
                "party_size": 1,
            }
        )
        assert dump_attempt["ok"] is False

        ok = fw.check_availability({"date": VALID_FRIDAY, "time_slot": "14:00", "party_size": 1})
        assert ok["ok"] is True

        logs = db.get_audit_logs()
        assert len(logs) == 4
        assert [entry["decision"] for entry in logs] == ["BLOCKED", "BLOCKED", "BLOCKED", "ALLOWED"]
    finally:
        db.close()


def test_register_booking_tools_binds_all_four_schemas(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)

    class DummyLLM:
        def __init__(self) -> None:
            self.registered: dict[str, object] = {}

        def register_function(self, name: str, handler: object) -> None:
            self.registered[name] = handler

    llm = DummyLLM()
    try:
        register_booking_tools(llm, fw)  # type: ignore[arg-type]
        schema_names = {tool.name for tool in BOOKING_TOOLS_SCHEMA.standard_tools}
        assert schema_names == {
            "check_availability",
            "create_booking",
            "modify_booking",
            "cancel_booking",
        }
        assert set(llm.registered.keys()) == schema_names
    finally:
        db.close()


def test_structured_ticket_metadata_and_preferred_queue_routing(tmp_path: Path) -> None:
    db, fw = _make_firewall(tmp_path)
    try:
        res = fw.create_booking(
            {
                "customer_name": "Dana Kim",
                "phone": "5035550144",
                "party_size": 1,
                "date": VALID_FRIDAY,
                "time_slot": "14:30",
                "confirmed": True,
                "category": "IAM & SSO",
                "priority": "P1-Critical",
                "assigned_queue": "ENG-3/ENG-4",
                "diagnostic_summary": "Locked out of Okta MFA",
                "preferred_table_ids": [3, 4],
            }
        )
        assert res["ok"] is True
        ticket = res["reservation"]
        assert ticket["table_id"] == 3
        assert ticket["category"] == "IAM & SSO"
        assert ticket["priority"] == "P1-Critical"
        assert ticket["assigned_queue"] == "ENG-3/ENG-4"
        assert ticket["diagnostic_summary"] == "Locked out of Okta MFA"
    finally:
        db.close()
