"""Migrate data/test.db and data/test/*.jsonl to align with docs/new_20_case.md.

Idempotent migration script:
1. Adds missing columns: delivery_order.cod_amount (REAL), payment_transaction.settled_at (DATETIME).
2. Drops 4 redundant tables: policy_acknowledgement, data_source_status, vehicle_registry, account_security_log
   (keeps depot and reviews intact) and removes their stale schemas/tables/*.schema.json files.
3. Deletes cases whose violation_type is not in the 20 new_20_case codes, cascade-deleting
   dependent rows across all child tables in a single transaction.
4. Syncs data/test/{cases,explanations,gold_labels}.jsonl to contain only the kept cases.
5. With --sync-catalog, replaces the violation_catalog table in data/test.db from backend/violation_catalog.json.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "test.db"
CATALOG_JSON = ROOT / "backend" / "violation_catalog.json"
TEST_DATA_DIR = ROOT / "data" / "test"
SCHEMAS_TABLES_DIR = ROOT / "schemas" / "tables"

NEW_20_CODES: set[str] = {
    "FAKE_TRIP",
    "SELECTIVE_CANCEL",
    "FORCE_CUSTOMER_CANCEL",
    "GPS_OFF",
    "GPS_SPOOFING",
    "OFF_PLATFORM_TRIP",
    "OFFLINE_PASSENGER_PICKUP",
    "FARE_OVERCHARGING",
    "INCENTIVE_FARMING",
    "DELIVERY_FALSE_CONFIRM",
    "UNAUTHORIZED_DESTINATION_CHANGE",
    "ACCEPT_THEN_CANCEL",
    "DELAYED_TRIP_END",
    "BOT_AUTO_ACCEPT",
    "PREMATURE_STATUS",
    "COD_FRAUD",
    "DOUBLE_CHARGING",
    "PARCEL_THEFT_TAMPERING",
    "COLLUSION",
    "UNAUTHORIZED_TRIP_POOLING",
}

MISSING_COLUMNS: dict[str, dict[str, str]] = {
    "delivery_order": {"cod_amount": "REAL"},
    "payment_transaction": {"settled_at": "DATETIME"},
}

REDUNDANT_TABLES: tuple[str, ...] = (
    "policy_acknowledgement",
    "data_source_status",
    "vehicle_registry",
    "account_security_log",
)


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def _table_counts(con: sqlite3.Connection) -> dict[str, int]:
    tables = [
        r[0]
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}


def migrate_db(db_path: Path) -> set[str]:
    con = sqlite3.connect(str(db_path))
    try:
        before = _table_counts(con)
        print(f"=== BEFORE ({len(before)} tables) ===")
        for t, cnt in before.items():
            print(f"  {t:30s}: {cnt}")

        with con:
            # 1. Add missing columns idempotently
            for table, cols in MISSING_COLUMNS.items():
                if not _table_exists(con, table):
                    continue
                existing = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
                for col, col_type in cols.items():
                    if col not in existing:
                        con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{col}" {col_type}')
                        print(f"[ADD COLUMN] {table}.{col} {col_type}")

            # 2. Drop redundant tables
            for table in REDUNDANT_TABLES:
                if _table_exists(con, table):
                    con.execute(f'DROP TABLE "{table}"')
                    print(f"[DROP TABLE] {table}")

            # 3. Identify kept vs removed cases
            placeholders = ",".join("?" for _ in NEW_20_CODES)
            kept_rows = con.execute(
                f"SELECT case_id FROM cases WHERE violation_type IN ({placeholders})",
                tuple(sorted(NEW_20_CODES)),
            ).fetchall()
            kept_case_ids = {r[0] for r in kept_rows}

            all_case_ids = {r[0] for r in con.execute("SELECT case_id FROM cases").fetchall()}
            removed_case_ids = all_case_ids - kept_case_ids
            print(f"[CASES] total={len(all_case_ids)}, keep={len(kept_case_ids)}, remove={len(removed_case_ids)}")

            # Build helper clause for case_id NOT IN kept_case_ids
            kept_list = sorted(kept_case_ids)
            kept_ph = ",".join("?" for _ in kept_list)

            # Collect dependent IDs for removed / orphan cases
            if _table_exists(con, "chat_sessions") and _table_exists(con, "chat_messages"):
                bad_sessions = [
                    r[0]
                    for r in con.execute(
                        f"SELECT session_id FROM chat_sessions WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                        kept_list,
                    ).fetchall()
                ]
                if bad_sessions:
                    s_ph = ",".join("?" for _ in bad_sessions)
                    con.execute(f"DELETE FROM chat_messages WHERE session_id IN ({s_ph})", bad_sessions)
                con.execute(
                    f"DELETE FROM chat_sessions WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                    kept_list,
                )

            if _table_exists(con, "tickets"):
                bad_tickets = [
                    r[0]
                    for r in con.execute(
                        f"SELECT ticket_id FROM tickets WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                        kept_list,
                    ).fetchall()
                ]
                if bad_tickets:
                    t_ph = ",".join("?" for _ in bad_tickets)
                    if _table_exists(con, "agent_suggestions"):
                        con.execute(f"DELETE FROM agent_suggestions WHERE ticket_id IN ({t_ph})", bad_tickets)
                    if _table_exists(con, "ticket_reviews"):
                        con.execute(f"DELETE FROM ticket_reviews WHERE ticket_id IN ({t_ph})", bad_tickets)
                con.execute(
                    f"DELETE FROM tickets WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                    kept_list,
                )

            if _table_exists(con, "evidence"):
                bad_ev = [
                    r[0]
                    for r in con.execute(
                        f"SELECT evidence_id FROM evidence WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                        kept_list,
                    ).fetchall()
                ]
                if _table_exists(con, "evidences_ocr"):
                    if bad_ev:
                        e_ph = ",".join("?" for _ in bad_ev)
                        con.execute(f"DELETE FROM evidences_ocr WHERE evidence_id IN ({e_ph})", bad_ev)
                    con.execute(
                        f"DELETE FROM evidences_ocr WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                        kept_list,
                    )
                con.execute(
                    f"DELETE FROM evidence WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                    kept_list,
                )

            if _table_exists(con, "analyses"):
                bad_an = [
                    r[0]
                    for r in con.execute(
                        f"SELECT analysis_id FROM analyses WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                        kept_list,
                    ).fetchall()
                ]
                if _table_exists(con, "reviews"):
                    if bad_an:
                        a_ph = ",".join("?" for _ in bad_an)
                        con.execute(f"DELETE FROM reviews WHERE analysis_id IN ({a_ph})", bad_an)
                    con.execute(
                        f"DELETE FROM reviews WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                        kept_list,
                    )
                con.execute(
                    f"DELETE FROM analyses WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})",
                    kept_list,
                )

            for child_table in (
                "analysis_results",
                "reviewer_decisions",
                "explanations",
                "case_trips",
                "case_events",
                "trip_event",
            ):
                if _table_exists(con, child_table):
                    con.execute(
                        f'DELETE FROM "{child_table}" WHERE case_id IS NOT NULL AND case_id NOT IN ({kept_ph})',
                        kept_list,
                    )

            con.execute(f"DELETE FROM cases WHERE case_id NOT IN ({kept_ph})", kept_list)

        after = _table_counts(con)
        print(f"\n=== AFTER ({len(after)} tables) ===")
        for t, cnt in after.items():
            prev = before.get(t)
            delta = f" (was {prev})" if prev != cnt else ""
            print(f"  {t:30s}: {cnt}{delta}")

        return kept_case_ids
    finally:
        con.close()


def remove_redundant_schema_files() -> None:
    for table in REDUNDANT_TABLES:
        p = SCHEMAS_TABLES_DIR / f"{table}.schema.json"
        if p.exists():
            p.unlink()
            print(f"[DELETE SCHEMA] {p.relative_to(ROOT)}")


def sync_jsonl_files(kept_case_ids: set[str]) -> None:
    for fn in ("cases.jsonl", "explanations.jsonl", "gold_labels.jsonl"):
        p = TEST_DATA_DIR / fn
        if not p.exists():
            continue
        raw_lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        kept_lines = [l for l in raw_lines if json.loads(l).get("case_id") in kept_case_ids]
        p.write_text("\n".join(kept_lines) + ("\n" if kept_lines else ""), encoding="utf-8")
        print(f"[SYNC JSONL] {fn}: {len(raw_lines)} -> {len(kept_lines)}")


def sync_violation_catalog(db_path: Path) -> None:
    catalog = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    codes = set(catalog.keys())
    if codes != NEW_20_CODES:
        missing = sorted(NEW_20_CODES - codes)
        extra = sorted(codes - NEW_20_CODES)
        raise SystemExit(
            f"backend/violation_catalog.json does not match NEW_20_CODES! missing={missing}, extra={extra}"
        )
    con = sqlite3.connect(str(db_path))
    try:
        with con:
            con.execute("DELETE FROM violation_catalog")
            for vtype, entry in catalog.items():
                con.execute(
                    "INSERT INTO violation_catalog (violation_type, entry_json) VALUES (?, ?)",
                    (vtype, json.dumps(entry, ensure_ascii=False)),
                )
        cnt = con.execute("SELECT COUNT(*) FROM violation_catalog").fetchone()[0]
        print(f"[SYNC CATALOG] violation_catalog table synced with {cnt} codes from {CATALOG_JSON.name}")
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate data/test.db to new_20_case schema & cases.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Path to SQLite DB (default: data/test.db)")
    parser.add_argument("--sync-catalog-only", action="store_true", help="Only sync violation_catalog table from JSON")
    parser.add_argument("--sync-catalog", action="store_true", help="Also sync violation_catalog table from JSON")
    args = parser.parse_args()

    if args.sync_catalog_only:
        sync_violation_catalog(args.db)
        return

    kept_case_ids = migrate_db(args.db)
    remove_redundant_schema_files()
    sync_jsonl_files(kept_case_ids)
    if args.sync_catalog:
        sync_violation_catalog(args.db)


if __name__ == "__main__":
    main()
