import sqlite3
import uuid
from typing import Dict, Iterable, List

from app.utils import (
    clean_text,
    normalize_biz_no,
    normalize_branch_no,
    normalize_email,
    now_iso,
    parse_date_value,
    value_rank_for_merge,
)


TRACKED_FIELDS = ("company_name", "ceo_name", "address", "email1", "email2")


def _candidate_from_raw(raw_row: Dict[str, object]) -> Dict[str, str]:
    return {
        "biz_no": raw_row["buyer_biz_no"] or "",
        "branch_no": raw_row["buyer_branch_no"] or "",
        "company_name": raw_row["buyer_company_name"] or "",
        "ceo_name": raw_row["buyer_ceo_name"] or "",
        "address": raw_row["buyer_address"] or "",
        "email1": raw_row["buyer_email1"] or "",
        "email2": raw_row["buyer_email2"] or "",
        "last_used_date": raw_row["transmit_date"] or raw_row["issue_date"] or raw_row["written_date"] or "",
        "source_raw_id": raw_row["id"],
    }


def _field_is_better(field_name: str, current_value: str, new_value: str) -> bool:
    if not new_value:
        return False
    if not current_value:
        return True
    if field_name == "address":
        return value_rank_for_merge(new_value) > value_rank_for_merge(current_value)
    if field_name.startswith("email"):
        return bool(new_value) and not bool(current_value)
    return False


def merge_raw_rows_into_clients(connection: sqlite3.Connection, raw_rows: Iterable[Dict[str, object]]) -> Dict[str, int]:
    summary = {
        "new_clients": 0,
        "updated_clients": 0,
        "changed_clients": 0,
        "skipped_invalid_clients": 0,
    }

    for raw_row in raw_rows:
        candidate = _candidate_from_raw(raw_row)
        biz_no = candidate["biz_no"]
        branch_no = candidate["branch_no"]
        if not biz_no:
            summary["skipped_invalid_clients"] += 1
            continue

        existing = connection.execute(
            """
            SELECT *
            FROM client_master
            WHERE biz_no = ? AND branch_no = ?
            """,
            (biz_no, branch_no),
        ).fetchone()

        if not existing:
            timestamp = now_iso()
            connection.execute(
                """
                INSERT INTO client_master (
                    id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
                    last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    biz_no,
                    branch_no,
                    candidate["company_name"],
                    candidate["ceo_name"],
                    candidate["address"],
                    candidate["email1"],
                    candidate["email2"],
                    timestamp,
                    candidate["last_used_date"],
                    timestamp,
                    timestamp,
                    candidate["source_raw_id"],
                ),
            )
            summary["new_clients"] += 1
            continue

        updates: Dict[str, str] = {}
        candidate_date = parse_date_value(candidate["last_used_date"])
        existing_date = parse_date_value(existing["last_used_date"])
        any_difference = False

        for field_name in TRACKED_FIELDS:
            current_value = existing[field_name] or ""
            new_value = candidate[field_name] or ""
            if new_value and current_value and new_value != current_value:
                any_difference = True

            if candidate_date and (not existing_date or candidate_date > existing_date):
                if new_value and new_value != current_value:
                    updates[field_name] = new_value
            elif _field_is_better(field_name, current_value, new_value):
                updates[field_name] = new_value

        if any_difference:
            summary["changed_clients"] += 1

        max_last_used_date = existing_date
        if candidate_date and (not existing_date or candidate_date > existing_date):
            max_last_used_date = candidate_date

        updates["last_seen_at"] = now_iso()
        if max_last_used_date:
            updates["last_used_date"] = max_last_used_date
        updates["updated_at"] = now_iso()

        if updates:
            set_clause = ", ".join(f"{column} = ?" for column in updates.keys())
            params: List[str] = list(updates.values()) + [existing["id"]]
            connection.execute(
                f"UPDATE client_master SET {set_clause}, source_raw_id = ? WHERE id = ?",
                list(updates.values()) + [candidate["source_raw_id"], existing["id"]],
            )
            summary["updated_clients"] += 1

    return summary


def search_clients(connection: sqlite3.Connection, query: str = "", limit: int = 50):
    keyword = f"%{query.strip()}%"
    if query.strip():
        return connection.execute(
            """
            SELECT *
            FROM client_master
            WHERE company_name LIKE ? OR biz_no LIKE ? OR ceo_name LIKE ?
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (keyword, keyword, keyword, limit),
        ).fetchall()
    return connection.execute(
        """
        SELECT *
        FROM client_master
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def upsert_manual_client(
    connection: sqlite3.Connection,
    biz_no: str,
    branch_no: str,
    company_name: str,
    ceo_name: str,
    address: str,
    email1: str = "",
    email2: str = "",
):
    normalized_biz_no = normalize_biz_no(biz_no)
    normalized_branch_no = normalize_branch_no(branch_no)
    if not normalized_biz_no:
        raise ValueError("사업자번호는 10자리 숫자로 입력해 주세요.")

    timestamp = now_iso()
    cleaned_company_name = clean_text(company_name)
    cleaned_ceo_name = clean_text(ceo_name)
    cleaned_address = clean_text(address)
    cleaned_email1 = normalize_email(email1)
    cleaned_email2 = normalize_email(email2)

    existing = connection.execute(
        """
        SELECT *
        FROM client_master
        WHERE biz_no = ? AND branch_no = ?
        """,
        (normalized_biz_no, normalized_branch_no),
    ).fetchone()

    if existing:
        connection.execute(
            """
            UPDATE client_master
            SET company_name = ?, ceo_name = ?, address = ?, email1 = ?, email2 = ?,
                status = 'active', last_seen_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                cleaned_company_name or existing["company_name"],
                cleaned_ceo_name or existing["ceo_name"],
                cleaned_address or existing["address"],
                cleaned_email1,
                cleaned_email2,
                timestamp,
                timestamp,
                existing["id"],
            ),
        )
        return connection.execute(
            "SELECT * FROM client_master WHERE id = ?",
            (existing["id"],),
        ).fetchone()

    client_id = str(uuid.uuid4())
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, NULL)
        """,
        (
            client_id,
            normalized_biz_no,
            normalized_branch_no,
            cleaned_company_name,
            cleaned_ceo_name,
            cleaned_address,
            cleaned_email1,
            cleaned_email2,
            timestamp,
            "",
            timestamp,
            timestamp,
        ),
    )
    return connection.execute(
        "SELECT * FROM client_master WHERE id = ?",
        (client_id,),
    ).fetchone()


def add_client_favorite(connection: sqlite3.Connection, client_id: str) -> None:
    if not client_id:
        return
    connection.execute(
        """
        INSERT INTO client_favorite (client_id, created_at)
        VALUES (?, ?)
        ON CONFLICT(client_id) DO UPDATE SET
            created_at = excluded.created_at
        """,
        (client_id, now_iso()),
    )


def remove_client_favorite(connection: sqlite3.Connection, client_id: str) -> None:
    if not client_id:
        return
    connection.execute(
        "DELETE FROM client_favorite WHERE client_id = ?",
        (client_id,),
    )


def is_client_favorite(connection: sqlite3.Connection, client_id: str) -> bool:
    if not client_id:
        return False
    row = connection.execute(
        "SELECT 1 FROM client_favorite WHERE client_id = ? LIMIT 1",
        (client_id,),
    ).fetchone()
    return row is not None
