"""SQLite persistence for IT support engineer slots, incident tickets, and audit logs."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SEED_TABLES: tuple[tuple[int, str, int], ...] = (
    (1, "ENG-1", 2),
    (2, "ENG-2", 2),
    (3, "ENG-3", 4),
    (4, "ENG-4", 4),
    (5, "ENG-5", 4),
    (6, "ENG-6", 6),
    (7, "ENG-7", 6),
    (8, "ENG-8", 8),
)


class BookingDB:
    """SQLite storage for TalkOps support engineer slots, tickets, and audit logs."""

    def __init__(self, db_path: Path | str = "data/bookings.db") -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tables (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    capacity INTEGER NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reservations (
                    booking_id TEXT PRIMARY KEY,
                    customer_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    party_size INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    time_slot TEXT NOT NULL,
                    table_id INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'General IT',
                    priority TEXT NOT NULL DEFAULT 'P3-Medium',
                    assigned_queue TEXT NOT NULL DEFAULT 'General Queue',
                    diagnostic_summary TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (table_id) REFERENCES tables(id)
                )
                """
            )
            existing_cols = {
                row[1]
                for row in self._conn.execute("PRAGMA table_info(reservations)").fetchall()
            }
            for col, ddl in (
                ("category", "TEXT NOT NULL DEFAULT 'General IT'"),
                ("priority", "TEXT NOT NULL DEFAULT 'P3-Medium'"),
                ("assigned_queue", "TEXT NOT NULL DEFAULT 'General Queue'"),
                ("diagnostic_summary", "TEXT NOT NULL DEFAULT ''"),
            ):
                if col not in existing_cols:
                    self._conn.execute(f"ALTER TABLE reservations ADD COLUMN {col} {ddl}")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    booking_id TEXT
                )
                """
            )
            count = self._conn.execute("SELECT COUNT(*) FROM tables").fetchone()[0]
            if count == 0:
                self._conn.executemany(
                    "INSERT INTO tables (id, name, capacity) VALUES (?, ?, ?)",
                    SEED_TABLES,
                )
            else:
                legacy = self._conn.execute(
                    "SELECT COUNT(*) FROM tables WHERE name LIKE 'T%'"
                ).fetchone()[0]
                if legacy == 8:
                    for tid, name, cap in SEED_TABLES:
                        self._conn.execute(
                            "UPDATE tables SET name = ?, capacity = ? WHERE id = ?",
                            (name, cap, tid),
                        )

    def log_audit(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        decision: str,
        reason: str,
        booking_id: str | None = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO audit_logs (timestamp, tool_name, arguments_json, decision, reason, booking_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, tool_name, json.dumps(arguments, sort_keys=True), decision, reason, booking_id),
            )

    def get_audit_logs(self, limit: int | None = None) -> list[dict[str, Any]]:
        if limit is not None:
            rows = self._conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
        rows = self._conn.execute("SELECT * FROM audit_logs ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def get_tables_with_status(self, date_str: str | None = None) -> list[dict[str, Any]]:
        """Return all 8 tables with any active confirmed reservations."""
        tables = [dict(r) for r in self._conn.execute("SELECT * FROM tables ORDER BY id ASC").fetchall()]
        if date_str:
            booked_rows = self._conn.execute(
                "SELECT table_id, booking_id, customer_name, time_slot, party_size "
                "FROM reservations WHERE date = ? AND status = 'confirmed'",
                (date_str,),
            ).fetchall()
        else:
            booked_rows = self._conn.execute(
                "SELECT table_id, booking_id, customer_name, time_slot, party_size, date "
                "FROM reservations WHERE status = 'confirmed' ORDER BY date ASC, time_slot ASC",
            ).fetchall()
        by_table: dict[int, list[dict[str, Any]]] = {}
        for r in booked_rows:
            d = dict(r)
            by_table.setdefault(int(d["table_id"]), []).append(d)
        for t in tables:
            t["reservations"] = by_table.get(int(t["id"]), [])
            t["occupied"] = len(t["reservations"]) > 0
        return tables

    def get_reservations(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM reservations ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def find_available_tables(
        self,
        date: str,
        time_slot: str,
        party_size: int,
        exclude_booking_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return open tables with capacity >= party_size, ordered by smallest fit first."""
        rows = self._conn.execute(
            """
            SELECT t.id, t.name, t.capacity
            FROM tables t
            WHERE t.capacity >= ?
              AND t.id NOT IN (
                  SELECT r.table_id
                  FROM reservations r
                  WHERE r.date = ?
                    AND r.time_slot = ?
                    AND r.status = 'confirmed'
                    AND (? IS NULL OR r.booking_id != ?)
              )
            ORDER BY t.capacity ASC, t.id ASC
            """,
            (party_size, date, time_slot, exclude_booking_id, exclude_booking_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_by_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM reservations WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        return dict(row) if row else None

    def get_reservation(self, booking_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM reservations WHERE booking_id = ?",
            (booking_id,),
        ).fetchone()
        return dict(row) if row else None

    def create_reservation(
        self,
        customer_name: str,
        phone: str,
        party_size: int,
        date: str,
        time_slot: str,
        idempotency_key: str | None = None,
        category: str = "General IT",
        priority: str = "P3-Medium",
        assigned_queue: str = "General Queue",
        diagnostic_summary: str = "",
        preferred_table_ids: list[int] | None = None,
    ) -> tuple[dict[str, Any] | None, bool, str]:
        """Create a reservation or replay an existing one for the same idempotency_key.

        Returns (reservation_dict, is_idempotent_replay, error_message).
        """
        if idempotency_key:
            existing = self.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing, True, ""

        available = self.find_available_tables(date, time_slot, party_size)
        if not available:
            return None, False, f"No engineer slots available for tier/team size {party_size} on {date} at {time_slot}."

        table = available[0]
        if preferred_table_ids:
            preferred = [t for t in available if t["id"] in preferred_table_ids]
            if preferred:
                table = preferred[0]

        booking_id = f"IT-{uuid.uuid4().hex[:8].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO reservations (
                    booking_id, customer_name, phone, party_size,
                    date, time_slot, table_id, status, idempotency_key, created_at,
                    category, priority, assigned_queue, diagnostic_summary
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?, ?, ?, ?, ?)
                """,
                (
                    booking_id,
                    customer_name,
                    phone,
                    party_size,
                    date,
                    time_slot,
                    table["id"],
                    idempotency_key,
                    created_at,
                    category,
                    priority,
                    assigned_queue,
                    diagnostic_summary,
                ),
            )
        return self.get_reservation(booking_id), False, ""

    def modify_reservation(
        self,
        booking_id: str,
        date: str | None = None,
        time_slot: str | None = None,
        party_size: int | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        existing = self.get_reservation(booking_id)
        if existing is None:
            return None, f"Reservation {booking_id} not found."
        if existing["status"] != "confirmed":
            return None, f"Reservation {booking_id} is {existing['status']} and cannot be modified."

        new_date = date or existing["date"]
        new_time = time_slot or existing["time_slot"]
        new_size = party_size if party_size is not None else existing["party_size"]

        available = self.find_available_tables(
            new_date, new_time, new_size, exclude_booking_id=booking_id
        )
        if not available:
            return None, f"No tables available for party of {new_size} on {new_date} at {new_time}."

        new_table_id = available[0]["id"]
        with self._conn:
            self._conn.execute(
                """
                UPDATE reservations
                SET date = ?, time_slot = ?, party_size = ?, table_id = ?
                WHERE booking_id = ?
                """,
                (new_date, new_time, new_size, new_table_id, booking_id),
            )
        return self.get_reservation(booking_id), ""

    def cancel_reservation(self, booking_id: str) -> tuple[dict[str, Any] | None, str]:
        existing = self.get_reservation(booking_id)
        if existing is None:
            return None, f"Reservation {booking_id} not found."
        if existing["status"] == "cancelled":
            return existing, ""

        with self._conn:
            self._conn.execute(
                "UPDATE reservations SET status = 'cancelled' WHERE booking_id = ?",
                (booking_id,),
            )
        return self.get_reservation(booking_id), ""

    def close(self) -> None:
        self._conn.close()
