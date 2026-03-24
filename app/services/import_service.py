import hashlib
import uuid
from pathlib import Path
from typing import Dict

from app.config import RAW_UPLOAD_DIR
from app.db import get_connection, init_db
from app.parsers.hometax import HometaxParseError, parse_hometax_excel
from app.services.client_service import merge_raw_rows_into_clients
from app.utils import now_iso


def import_hometax_file(file_name: str, file_bytes: bytes, uploaded_by: str = "streamlit") -> Dict[str, object]:
    init_db()
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    with get_connection() as connection:
        existing = connection.execute(
            "SELECT * FROM source_file WHERE file_hash = ?",
            (file_hash,),
        ).fetchone()
        if existing:
            return {
                "duplicate": True,
                "source_file_id": existing["id"],
                "row_count": existing["row_count"],
                "status": existing["status"],
                "warnings": ["이미 업로드한 파일입니다. 기존 이력을 재사용합니다."],
            }

        source_file_id = str(uuid.uuid4())
        stored_name = f"{now_iso().replace(':', '-')}_{Path(file_name).name}"
        stored_path = RAW_UPLOAD_DIR / stored_name
        stored_path.write_bytes(file_bytes)

        connection.execute(
            """
            INSERT INTO source_file (
                id, original_name, stored_path, file_hash, uploaded_at, uploaded_by, status, row_count, note
            ) VALUES (?, ?, ?, ?, ?, ?, 'uploaded', 0, NULL)
            """,
            (
                source_file_id,
                file_name,
                str(stored_path),
                file_hash,
                now_iso(),
                uploaded_by,
            ),
        )

        try:
            raw_rows, warnings = parse_hometax_excel(stored_path)
            stored_rows = []
            for raw_row in raw_rows:
                row_id = str(uuid.uuid4())
                raw_row_with_id = {
                    **raw_row,
                    "id": row_id,
                    "source_file_id": source_file_id,
                    "created_at": now_iso(),
                }
                stored_rows.append(raw_row_with_id)

            connection.executemany(
                """
                INSERT INTO tax_invoice_raw (
                    id, source_file_id, written_date, approval_no, issue_date, transmit_date,
                    supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name, supplier_address,
                    buyer_biz_no, buyer_branch_no, buyer_company_name, buyer_ceo_name, buyer_address,
                    total_amount, supply_amount, invoice_category, invoice_type, issue_type, remark,
                    receipt_claim_type, supplier_email, buyer_email1, buyer_email2,
                    trustee_biz_no, trustee_company_name, created_at
                ) VALUES (
                    :id, :source_file_id, :written_date, :approval_no, :issue_date, :transmit_date,
                    :supplier_biz_no, :supplier_branch_no, :supplier_company_name, :supplier_ceo_name, :supplier_address,
                    :buyer_biz_no, :buyer_branch_no, :buyer_company_name, :buyer_ceo_name, :buyer_address,
                    :total_amount, :supply_amount, :invoice_category, :invoice_type, :issue_type, :remark,
                    :receipt_claim_type, :supplier_email, :buyer_email1, :buyer_email2,
                    :trustee_biz_no, :trustee_company_name, :created_at
                )
                """,
                stored_rows,
            )

            merge_summary = merge_raw_rows_into_clients(connection, stored_rows)
            connection.execute(
                """
                UPDATE source_file
                SET status = 'parsed', row_count = ?, note = NULL
                WHERE id = ?
                """,
                (len(stored_rows), source_file_id),
            )
            connection.commit()
            return {
                "duplicate": False,
                "source_file_id": source_file_id,
                "row_count": len(stored_rows),
                "warnings": warnings,
                **merge_summary,
            }
        except HometaxParseError as exc:
            connection.execute(
                """
                UPDATE source_file
                SET status = 'failed', note = ?
                WHERE id = ?
                """,
                (str(exc), source_file_id),
            )
            connection.commit()
            raise
