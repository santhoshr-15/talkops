"""MCP server exposing TalkOps runbook search and PolicyFirewall ticket/slot tools."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from voice_agent import config
from voice_agent.booking_db import BookingDB
from voice_agent.rag import HybridKnowledgeBase
from voice_agent.tools import PolicyFirewall


def create_mcp_server(
    knowledge_base: HybridKnowledgeBase | None = None,
    firewall: PolicyFirewall | None = None,
) -> MCPServer:
    """Create and configure the MCPServer with all five restaurant tools."""
    kb = knowledge_base or HybridKnowledgeBase(config.KNOWLEDGE_DIR)
    fw = firewall or PolicyFirewall(BookingDB(config.BOOKING_DB_PATH))

    server = MCPServer(
        name="talkops",
        instructions=(
            "TalkOps MCP server. Use search_knowledge for VPN, IAM/SSO, hardware/WSL2, and "
            "incident escalation runbooks. Use check_availability before create_booking, "
            "modify_booking, or cancel_booking, and only pass confirmed=True after explicit user "
            "confirmation."
        ),
    )

    @server.tool()
    def search_knowledge(query: str, top_k: int = 3) -> dict[str, Any]:
        """Search the restaurant knowledge base using hybrid FTS5 + TF-IDF re-ranking."""
        chunks = kb.search(query, top_k=top_k)
        return {
            "query": query,
            "count": len(chunks),
            "results": [
                {
                    "source": c.source,
                    "section": c.section,
                    "text": c.text,
                    "score": round(c.score, 4),
                }
                for c in chunks
            ],
        }

    @server.tool()
    def check_availability(date: str, time_slot: str, party_size: int) -> dict[str, Any]:
        """Check open table availability for a date (YYYY-MM-DD), time (HH:MM), and party size."""
        return fw.check_availability(
            {"date": date, "time_slot": time_slot, "party_size": party_size}
        )

    @server.tool()
    def create_booking(
        customer_name: str,
        phone: str,
        party_size: int,
        date: str,
        time_slot: str,
        confirmed: bool = False,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Create a reservation. Enforces PolicyFirewall validation, confirmation, and idempotency."""
        args: dict[str, Any] = {
            "customer_name": customer_name,
            "phone": phone,
            "party_size": party_size,
            "date": date,
            "time_slot": time_slot,
            "confirmed": confirmed,
        }
        if idempotency_key:
            args["idempotency_key"] = idempotency_key
        return fw.create_booking(args)

    @server.tool()
    def modify_booking(
        booking_id: str,
        date: str | None = None,
        time_slot: str | None = None,
        party_size: int | None = None,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """Modify an existing reservation. Enforces PolicyFirewall validation and confirmation."""
        args: dict[str, Any] = {"booking_id": booking_id, "confirmed": confirmed}
        if date:
            args["date"] = date
        if time_slot:
            args["time_slot"] = time_slot
        if party_size is not None:
            args["party_size"] = party_size
        return fw.modify_booking(args)

    @server.tool()
    def cancel_booking(booking_id: str, confirmed: bool = False) -> dict[str, Any]:
        """Cancel an existing reservation. Enforces PolicyFirewall validation and confirmation."""
        return fw.cancel_booking({"booking_id": booking_id, "confirmed": confirmed})

    return server


def main() -> None:
    server = create_mcp_server()
    server.run()


if __name__ == "__main__":
    main()
