import json
import sqlite3
import uuid
from typing import Dict, Iterable, List

from app.utils import is_valid_email, now_iso


def create_issue_request(
    connection: sqlite3.Connection,
    client_id: str,
    issue_date: str,
    invoice_type: str,
    receipt_claim_type: str,
    supply_amount: int,
    item_name: str = "",
    remark: str = "",
    source_type: str = "manual",
    source_file_id: str = "",
    extracted_json: Dict[str, object] = None,
) -> str:
    tax_amount = 0
    total_amount = supply_amount
    issue_id = str(uuid.uuid4())
    timestamp = now_iso()

    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', NULL, NULL, ?, ?)
        """,
        (
            issue_id,
            client_id,
            issue_date,
            invoice_type,
            receipt_claim_type,
            supply_amount,
            tax_amount,
            total_amount,
            item_name,
            remark,
            source_type,
            source_file_id or None,
            json.dumps(extracted_json or {}, ensure_ascii=False) if extracted_json else None,
            timestamp,
            timestamp,
        ),
    )
    return issue_id


def list_issue_requests(connection: sqlite3.Connection, statuses: Iterable[str] = ("draft",)):
    placeholders = ",".join("?" for _ in statuses)
    return connection.execute(
        f"""
        SELECT ir.*, cm.company_name, cm.biz_no, cm.branch_no, cm.email1, cm.email2, cm.address, cm.ceo_name
        FROM issue_request ir
        JOIN client_master cm ON cm.id = ir.client_id
        WHERE ir.status IN ({placeholders})
        ORDER BY ir.created_at DESC
        """,
        tuple(statuses),
    ).fetchall()


def validate_issue_rows(rows: Iterable[sqlite3.Row]) -> Dict[str, List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    for row in rows:
        label = f"{row['company_name']}({row['biz_no']})"
        if not row["biz_no"]:
            errors.append(f"{label}: 사업자번호가 없습니다.")
        if not row["issue_date"]:
            errors.append(f"{label}: 발행일자가 없습니다.")
        if row["supply_amount"] is None or row["supply_amount"] < 0:
            errors.append(f"{label}: 공급가액이 올바르지 않습니다.")
        if not row["receipt_claim_type"]:
            errors.append(f"{label}: 영수/청구 구분이 없습니다.")
        if not row["invoice_type"]:
            errors.append(f"{label}: 계산서 종류가 없습니다.")
        if not row["email1"] and not row["email2"]:
            warnings.append(f"{label}: 이메일이 없습니다.")
        for email_field in ("email1", "email2"):
            if row[email_field] and not is_valid_email(row[email_field]):
                warnings.append(f"{label}: {email_field} 형식이 올바르지 않습니다.")
    return {"errors": errors, "warnings": warnings}


def mark_issue_requests_error(connection: sqlite3.Connection, issue_ids: Iterable[str], message: str) -> None:
    timestamp = now_iso()
    connection.executemany(
        """
        UPDATE issue_request
        SET status = 'error', error_message = ?, updated_at = ?
        WHERE id = ?
        """,
        [(message, timestamp, issue_id) for issue_id in issue_ids],
    )


def update_issue_request(
    connection: sqlite3.Connection,
    issue_id: str,
    issue_date: str,
    supply_amount: int,
) -> None:
    tax_amount = 0
    total_amount = supply_amount
    timestamp = now_iso()

    connection.execute(
        """
        UPDATE issue_request
        SET issue_date = ?, supply_amount = ?, tax_amount = ?, total_amount = ?, updated_at = ?
        WHERE id = ?
        """,
        (issue_date, supply_amount, tax_amount, total_amount, timestamp, issue_id),
    )


def clone_issue_requests_from_exports(connection: sqlite3.Connection, export_file_ids: Iterable[str]) -> int:
    export_file_ids = [file_id for file_id in export_file_ids if file_id]
    if not export_file_ids:
        return 0

    placeholders = ",".join("?" for _ in export_file_ids)
    source_rows = connection.execute(
        f"""
        SELECT
            client_id,
            issue_date,
            invoice_type,
            receipt_claim_type,
            supply_amount,
            item_name,
            remark,
            source_type,
            source_file_id,
            extracted_json
        FROM issue_request
        WHERE exported_file_id IN ({placeholders})
        ORDER BY created_at ASC
        """,
        tuple(export_file_ids),
    ).fetchall()

    if not source_rows:
        return 0

    timestamp = now_iso()
    payload = []
    for row in source_rows:
        payload.append(
            (
                str(uuid.uuid4()),
                row["client_id"],
                row["issue_date"],
                row["invoice_type"],
                row["receipt_claim_type"],
                int(row["supply_amount"] or 0),
                0,
                int(row["supply_amount"] or 0),
                row["item_name"] or "",
                row["remark"] or "",
                row["source_type"] or "manual",
                row["source_file_id"],
                row["extracted_json"],
                timestamp,
                timestamp,
            )
        )

    connection.executemany(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', NULL, NULL, ?, ?)
        """,
        payload,
    )
    return len(payload)


def delete_issue_request(connection: sqlite3.Connection, issue_id: str) -> None:
    connection.execute(
        """
        DELETE FROM issue_request
        WHERE id = ?
        """,
        (issue_id,),
    )
