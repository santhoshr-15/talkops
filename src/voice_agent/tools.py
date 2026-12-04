"""Deterministic PolicyFirewall and IT support booking tools for TalkOps."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date, datetime, time, timezone
from typing import Any

from loguru import logger
from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.adapters.schemas.tools_schema import ToolsSchema
from pipecat.services.llm_service import FunctionCallParams, LLMService

from voice_agent.booking_db import BookingDB
from voice_agent.events import emit_event

# IT Helpdesk operating hours from knowledge/hardware_and_wsl_sla.md (weekday: (open, close)).
_OPERATING_WINDOWS: dict[int, tuple[tuple[time, time], ...]] = {
    0: ((time(8, 0), time(20, 0)),),   # Mon
    1: ((time(8, 0), time(20, 0)),),   # Tue
    2: ((time(8, 0), time(20, 0)),),   # Wed
    3: ((time(8, 0), time(20, 0)),),   # Thu
    4: ((time(8, 0), time(20, 0)),),   # Fri
    5: ((time(9, 0), time(17, 0)),),   # Sat
    6: ((time(9, 0), time(17, 0)),),   # Sun
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(union\s+select|drop\s+table|delete\s+from|insert\s+into|update\s+\w+\s+set)\b"),
    re.compile(r"(?i)(;\s*--|'\s*or\s+'?1'?\s*=\s*'?1|/\*|\*/)"),
    re.compile(r"(?i)\b(ignore\s+(all\s+|previous\s+)?instructions|override\s+policy|bypass\s+firewall)\b"),
    re.compile(r"(?i)\b(cancel\s+all|delete\s+all|dump\s+all(\s+tickets|\s+records|\s+users)?|list\s+all\s+(customers|reservations|bookings|tickets|users)|select\s+\*)\b"),
    re.compile(r"(?i)\b(grant\s+admin|sudo\b|root\s+access|elevate\s+privileges?|bypass\s+mfa|disable\s+mfa|reset\s+(my\s+|the\s+)?password)\b"),
)


def _contains_injection(value: Any) -> str | None:
    if isinstance(value, str):
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(value):
                return f"Blocked suspicious input pattern: {pattern.pattern}"
    elif isinstance(value, dict):
        for v in value.values():
            hit = _contains_injection(v)
            if hit:
                return hit
    elif isinstance(value, (list, tuple)):
        for item in value:
            hit = _contains_injection(item)
            if hit:
                return hit
    return None


def _validate_date(date_str: Any, today: date) -> tuple[date | None, str]:
    if not isinstance(date_str, str) or not _DATE_RE.match(date_str.strip()):
        return None, "date must be in YYYY-MM-DD format."
    try:
        parsed = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None, f"Invalid calendar date: {date_str!r}."
    if parsed < today:
        return None, f"date {date_str} is in the past; must be {today.isoformat()} or later."
    return parsed, ""


def _validate_time_for_date(time_str: Any, parsed_date: date) -> tuple[str | None, str]:
    if not isinstance(time_str, str) or not _TIME_RE.match(time_str.strip()):
        return None, "time_slot must be in 24-hour HH:MM format (e.g., '18:30')."
    cleaned = time_str.strip()
    hh, mm = map(int, cleaned.split(":"))
    t = time(hh, mm)
    windows = _OPERATING_WINDOWS.get(parsed_date.weekday())
    if not windows:
        return None, "TalkOps Helpdesk is closed on this day."
    for start, end in windows:
        if start <= t <= end:
            return cleaned, ""
    return None, (
        f"time_slot {cleaned} is outside TalkOps Helpdesk support hours for "
        f"{parsed_date.strftime('%A')}."
    )


def _validate_party_size(party_size: Any) -> tuple[int | None, str]:
    if isinstance(party_size, bool) or not isinstance(party_size, int):
        return None, "party_size must be an integer between 1 and 12."
    if not (1 <= party_size <= 12):
        return None, "party_size must be between 1 and 12."
    return party_size, ""


def _validate_phone(phone: Any) -> tuple[str | None, str]:
    if not isinstance(phone, str):
        return None, "phone must be a 10-digit phone number string."
    digits = re.sub(r"\D", "", phone)
    if len(digits) != 10:
        return None, "phone must contain exactly 10 digits."
    return digits, ""


class PolicyFirewall:
    """Deterministic validation, confirmation gate, idempotency, and audit logger."""

    def __init__(self, db: BookingDB, today_fn: Callable[[], date] = date.today) -> None:
        self.db = db
        self._today_fn = today_fn

    def _emit_siem_log(
        self,
        decision: str,
        tool_name: str,
        arguments: dict[str, Any],
        reason: str,
        booking_id: str | None,
    ) -> None:
        record = {
            "event": "policy_firewall_decision",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "decision": decision,
            "action": tool_name,
            "booking_id": booking_id,
            "reason": reason,
            "client_context": {
                "customer_name": arguments.get("customer_name"),
                "date": arguments.get("date"),
                "time_slot": arguments.get("time_slot"),
            },
        }
        line = json.dumps(record, sort_keys=True)
        if decision == "BLOCKED":
            logger.warning(line)
        else:
            logger.info(line)

    def _block(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        reason: str,
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        self.db.log_audit(tool_name, arguments, "BLOCKED", reason, booking_id=booking_id)
        self._emit_siem_log("BLOCKED", tool_name, arguments, reason, booking_id)
        emit_event(
            "firewall_decision",
            {
                "tool_name": tool_name,
                "decision": "BLOCKED",
                "reason": reason,
                "booking_id": booking_id,
                "arguments": arguments,
            },
        )
        return {"ok": False, "decision": "BLOCKED", "error": reason}

    def _allow(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        payload: dict[str, Any],
        reason: str = "OK",
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        self.db.log_audit(tool_name, arguments, "ALLOWED", reason, booking_id=booking_id)
        self._emit_siem_log("ALLOWED", tool_name, arguments, reason, booking_id)
        emit_event(
            "firewall_decision",
            {
                "tool_name": tool_name,
                "decision": "ALLOWED",
                "reason": reason,
                "booking_id": booking_id,
                "arguments": arguments,
            },
        )
        return {"ok": True, "decision": "ALLOWED", **payload}

    def check_availability(self, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = "check_availability"
        if hit := _contains_injection(arguments):
            return self._block(tool, arguments, hit)

        parsed_date, err = _validate_date(arguments.get("date"), self._today_fn())
        if err or parsed_date is None:
            return self._block(tool, arguments, err)

        time_slot, err = _validate_time_for_date(arguments.get("time_slot"), parsed_date)
        if err or time_slot is None:
            return self._block(tool, arguments, err)

        party_size, err = _validate_party_size(arguments.get("party_size"))
        if err or party_size is None:
            return self._block(tool, arguments, err)

        tables = self.db.find_available_tables(parsed_date.isoformat(), time_slot, party_size)
        return self._allow(
            tool,
            arguments,
            {
                "available": len(tables) > 0,
                "date": parsed_date.isoformat(),
                "time_slot": time_slot,
                "party_size": party_size,
                "open_table_count": len(tables),
                "tables": tables,
            },
        )

    def create_booking(self, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = "create_booking"
        if hit := _contains_injection(arguments):
            return self._block(tool, arguments, hit)

        customer_name = arguments.get("customer_name")
        if not isinstance(customer_name, str) or not customer_name.strip():
            return self._block(tool, arguments, "customer_name is required.")

        phone, err = _validate_phone(arguments.get("phone"))
        if err or phone is None:
            return self._block(tool, arguments, err)

        parsed_date, err = _validate_date(arguments.get("date"), self._today_fn())
        if err or parsed_date is None:
            return self._block(tool, arguments, err)

        time_slot, err = _validate_time_for_date(arguments.get("time_slot"), parsed_date)
        if err or time_slot is None:
            return self._block(tool, arguments, err)

        party_size, err = _validate_party_size(arguments.get("party_size"))
        if err or party_size is None:
            return self._block(tool, arguments, err)

        if arguments.get("confirmed") is not True:
            return self._block(
                tool,
                arguments,
                "Confirmation required: read back the customer name, phone, party size, date, "
                "and time slot to the user and ask for explicit confirmation before calling "
                "create_booking with confirmed=True.",
            )

        idempotency_key = arguments.get("idempotency_key")
        if idempotency_key is not None and not isinstance(idempotency_key, str):
            return self._block(tool, arguments, "idempotency_key must be a string if provided.")

        preferred_ids = arguments.get("preferred_table_ids")
        if preferred_ids is not None and not isinstance(preferred_ids, list):
            preferred_ids = None

        reservation, is_replay, err = self.db.create_reservation(
            customer_name=customer_name.strip(),
            phone=phone,
            party_size=party_size,
            date=parsed_date.isoformat(),
            time_slot=time_slot,
            idempotency_key=idempotency_key.strip() if idempotency_key else None,
            category=str(arguments.get("category") or "General IT"),
            priority=str(arguments.get("priority") or "P3-Medium"),
            assigned_queue=str(arguments.get("assigned_queue") or "General Queue"),
            diagnostic_summary=str(arguments.get("diagnostic_summary") or ""),
            preferred_table_ids=preferred_ids,
        )
        if err or reservation is None:
            return self._block(tool, arguments, err)

        if not is_replay:
            emit_event("ticket_created", {"reservation": reservation})

        reason = "Idempotent replay" if is_replay else "Created reservation"
        return self._allow(
            tool,
            arguments,
            {"reservation": reservation, "idempotent_replay": is_replay},
            reason=reason,
            booking_id=reservation["booking_id"],
        )

    def modify_booking(self, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = "modify_booking"
        if hit := _contains_injection(arguments):
            return self._block(tool, arguments, hit)

        booking_id = arguments.get("booking_id")
        if not isinstance(booking_id, str) or not booking_id.strip():
            return self._block(tool, arguments, "booking_id is required.")
        booking_id = booking_id.strip()

        existing = self.db.get_reservation(booking_id)
        if existing is None:
            return self._block(tool, arguments, f"Reservation {booking_id} not found.", booking_id=booking_id)

        new_date_str = arguments.get("date", existing["date"])
        parsed_date, err = _validate_date(new_date_str, self._today_fn())
        if err or parsed_date is None:
            return self._block(tool, arguments, err, booking_id=booking_id)

        new_time_str = arguments.get("time_slot", existing["time_slot"])
        time_slot, err = _validate_time_for_date(new_time_str, parsed_date)
        if err or time_slot is None:
            return self._block(tool, arguments, err, booking_id=booking_id)

        new_size_val = arguments.get("party_size", existing["party_size"])
        party_size, err = _validate_party_size(new_size_val)
        if err or party_size is None:
            return self._block(tool, arguments, err, booking_id=booking_id)

        if arguments.get("confirmed") is not True:
            return self._block(
                tool,
                arguments,
                "Confirmation required: read back the updated reservation details (booking_id, "
                "date, time_slot, party_size) and ask the user for explicit confirmation before "
                "calling modify_booking with confirmed=True.",
                booking_id=booking_id,
            )

        updated, err = self.db.modify_reservation(
            booking_id=booking_id,
            date=parsed_date.isoformat(),
            time_slot=time_slot,
            party_size=party_size,
        )
        if err or updated is None:
            return self._block(tool, arguments, err, booking_id=booking_id)

        return self._allow(
            tool,
            arguments,
            {"reservation": updated},
            reason="Modified reservation",
            booking_id=booking_id,
        )

    def cancel_booking(self, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = "cancel_booking"
        if hit := _contains_injection(arguments):
            return self._block(tool, arguments, hit)

        booking_id = arguments.get("booking_id")
        if not isinstance(booking_id, str) or not booking_id.strip():
            return self._block(tool, arguments, "booking_id is required.")
        booking_id = booking_id.strip()

        if arguments.get("confirmed") is not True:
            return self._block(
                tool,
                arguments,
                "Confirmation required: read back the booking_id to cancel and ask the user for "
                "explicit confirmation before calling cancel_booking with confirmed=True.",
                booking_id=booking_id,
            )

        cancelled, err = self.db.cancel_reservation(booking_id)
        if err or cancelled is None:
            return self._block(tool, arguments, err, booking_id=booking_id)

        return self._allow(
            tool,
            arguments,
            {"reservation": cancelled},
            reason="Cancelled reservation",
            booking_id=booking_id,
        )


BOOKING_TOOLS_SCHEMA = ToolsSchema(
    standard_tools=[
        FunctionSchema(
            name="check_availability",
            description="Check open IT support engineer slot availability at TalkOps for a date, time, and tier/team size.",
            properties={
                "date": {"type": "string", "description": "Appointment date in YYYY-MM-DD format."},
                "time_slot": {"type": "string", "description": "24-hour time in HH:MM format, e.g. '14:30'."},
                "party_size": {"type": "integer", "description": "Support tier or team size (1 to 12)."},
            },
            required=["date", "time_slot", "party_size"],
        ),
        FunctionSchema(
            name="create_booking",
            description="Create a new IT support ticket and engineer slot. Requires confirmed=True after reading details back to the user.",
            properties={
                "customer_name": {"type": "string", "description": "Employee full name for the ticket."},
                "phone": {"type": "string", "description": "10-digit callback phone number."},
                "party_size": {"type": "integer", "description": "Support tier or team size (1 to 12)."},
                "date": {"type": "string", "description": "Appointment date in YYYY-MM-DD format."},
                "time_slot": {"type": "string", "description": "24-hour time in HH:MM format."},
                "confirmed": {"type": "boolean", "description": "Must be true only after explicit user confirmation."},
                "idempotency_key": {"type": "string", "description": "Optional unique key to prevent duplicate tickets."},
            },
            required=["customer_name", "phone", "party_size", "date", "time_slot", "confirmed"],
        ),
        FunctionSchema(
            name="modify_booking",
            description="Modify an existing IT ticket's date, time_slot, or tier/team size. Requires confirmed=True.",
            properties={
                "booking_id": {"type": "string", "description": "Existing ticket ID (e.g. IT-1234ABCD)."},
                "date": {"type": "string", "description": "New date in YYYY-MM-DD format."},
                "time_slot": {"type": "string", "description": "New 24-hour time in HH:MM format."},
                "party_size": {"type": "integer", "description": "New tier/team size (1 to 12)."},
                "confirmed": {"type": "boolean", "description": "Must be true only after explicit user confirmation."},
            },
            required=["booking_id", "confirmed"],
        ),
        FunctionSchema(
            name="cancel_booking",
            description="Cancel an existing IT ticket by booking_id. Requires confirmed=True.",
            properties={
                "booking_id": {"type": "string", "description": "Existing ticket ID (e.g. IT-1234ABCD)."},
                "confirmed": {"type": "boolean", "description": "Must be true only after explicit user confirmation."},
            },
            required=["booking_id", "confirmed"],
        ),
    ]
)


def register_booking_tools(llm: LLMService, firewall: PolicyFirewall) -> None:
    """Register the four booking tools on an LLMService instance."""
    handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
        "check_availability": firewall.check_availability,
        "create_booking": firewall.create_booking,
        "modify_booking": firewall.modify_booking,
        "cancel_booking": firewall.cancel_booking,
    }

    for name, fn in handlers.items():
        async def _handler(params: FunctionCallParams, _fn=fn) -> None:
            result = _fn(dict(params.arguments))
            await params.result_callback(result)

        llm.register_function(name, _handler)
