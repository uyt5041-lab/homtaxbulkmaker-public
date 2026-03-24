from io import BytesIO
import sqlite3
import uuid
from pathlib import Path
from typing import Dict, Iterable, List

import openpyxl

from app.config import EXPORT_TEMPLATES, GENERATED_DIR
from app.io.excel import convert_xlsx_bytes_to_xls
from app.services.issue_service import mark_issue_requests_error, validate_issue_rows
from app.utils import clean_text, now_iso


DATA_START_ROW = 7
STANDARD_ITEM_START_INDEX = 21
BULK_ITEM_START_INDEX = 14
ITEM_BLOCK_SIZE = 7
ITEM_BLOCK_COUNT = 4


def resolve_export_mode(issue_count: int, requested_mode: str = "auto") -> str:
    if requested_mode == "auto":
        return "standard" if issue_count < EXPORT_TEMPLATES["bulk"]["min_rows"] else "bulk"
    if requested_mode not in EXPORT_TEMPLATES:
        raise ValueError("지원하지 않는 익스포트 형식입니다.")
    return requested_mode


def export_issue_requests(
    connection: sqlite3.Connection,
    issue_ids: Iterable[str],
    created_by: str = "streamlit",
    requested_mode: str = "auto",
) -> Dict[str, object]:
    issue_ids = list(issue_ids)
    if not issue_ids:
        raise ValueError("내보낼 발행 요청을 하나 이상 선택해 주세요.")

    export_mode = resolve_export_mode(len(issue_ids), requested_mode)
    template_meta = EXPORT_TEMPLATES[export_mode]
    if len(issue_ids) < template_meta["min_rows"]:
        raise ValueError(
            f"{template_meta['label']} 형식은 최소 {template_meta['min_rows']}건부터 사용할 수 있습니다."
        )
    if len(issue_ids) > template_meta["max_rows"]:
        raise ValueError(
            f"{template_meta['label']} 형식은 최대 {template_meta['max_rows']}건까지 내보낼 수 있습니다."
        )

    placeholders = ",".join("?" for _ in issue_ids)
    rows = connection.execute(
        f"""
        SELECT ir.*, cm.company_name, cm.biz_no, cm.branch_no, cm.email1, cm.email2, cm.address, cm.ceo_name
        FROM issue_request ir
        JOIN client_master cm ON cm.id = ir.client_id
        WHERE ir.id IN ({placeholders})
        ORDER BY ir.created_at ASC
        """,
        issue_ids,
    ).fetchall()

    supply_amount_sum = sum(int(row["supply_amount"] or 0) for row in rows)
    tax_amount_sum = sum(int(row["tax_amount"] or 0) for row in rows)
    total_amount_sum = sum(int(row["total_amount"] or 0) for row in rows)

    validation = validate_issue_rows(rows)
    if validation["errors"]:
        message = " | ".join(validation["errors"])
        mark_issue_requests_error(connection, issue_ids, message)
        connection.commit()
        raise ValueError(message)

    warnings = list(validation["warnings"])
    recommended_rows = template_meta.get("recommended_rows", template_meta["max_rows"])
    if len(issue_ids) > recommended_rows:
        warnings.append(
            f"{template_meta['label']} 형식은 최대 {template_meta['max_rows']}건까지 작성할 수 있지만 "
            f"한 번에 {recommended_rows}건 처리 기준이 있으니 분할 업로드를 권장합니다."
        )

    supplier_profile = _load_supplier_profile(connection)
    if export_mode == "standard":
        supplier_profile_errors = _supplier_profile_errors(supplier_profile)
        if supplier_profile_errors:
            message = "공급자 정보가 부족합니다: " + ", ".join(supplier_profile_errors)
            mark_issue_requests_error(connection, issue_ids, message)
            connection.commit()
            raise ValueError(message)
        warnings.extend(_supplier_profile_warnings(supplier_profile))

    template_rows = []
    for row in rows:
        if export_mode == "standard":
            template_rows.append(_build_standard_template_row(row, supplier_profile))
        else:
            template_rows.append(_build_bulk_template_row(row))
    export_timestamp = now_iso().replace(":", "-")
    xlsx_bytes = _render_xlsx_bytes(template_meta["path"], template_rows)
    file_bytes, conversion_warnings, conversion_method = convert_xlsx_bytes_to_xls(
        xlsx_bytes=xlsx_bytes,
        file_stem=f"hometax_{export_mode}_upload_{export_timestamp}",
    )
    warnings.extend(conversion_warnings)

    export_file_id = str(uuid.uuid4())
    file_name = f"hometax_{export_mode}_upload_{export_timestamp}.xls"
    stored_path = GENERATED_DIR / file_name
    Path(stored_path).write_bytes(file_bytes)

    connection.execute(
        """
        INSERT INTO export_file (id, file_name, stored_path, row_count, conversion_method, created_at, created_by, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'generated')
        """,
        (export_file_id, file_name, str(stored_path), len(rows), conversion_method, now_iso(), created_by),
    )
    connection.executemany(
        """
        UPDATE issue_request
        SET status = 'exported', exported_file_id = ?, error_message = NULL, updated_at = ?
        WHERE id = ?
        """,
        [(export_file_id, now_iso(), issue_id) for issue_id in issue_ids],
    )
    connection.commit()

    return {
        "file_id": export_file_id,
        "file_name": file_name,
        "stored_path": str(stored_path),
        "bytes": file_bytes,
        "row_count": len(rows),
        "supply_amount_sum": supply_amount_sum,
        "tax_amount_sum": tax_amount_sum,
        "total_amount_sum": total_amount_sum,
        "warnings": warnings,
        "export_mode": export_mode,
        "template_label": template_meta["label"],
        "template_path": str(template_meta["path"]),
        "max_rows": template_meta["max_rows"],
        "recommended_rows": recommended_rows,
        "conversion_method": conversion_method,
    }


def _render_xlsx_bytes(template_path: Path, rows: List[List[object]]) -> bytes:
    workbook = openpyxl.load_workbook(template_path)
    worksheet = workbook[workbook.sheetnames[0]]
    _write_template_rows_xlsx(worksheet, rows)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _write_template_rows_xlsx(worksheet, rows: List[List[object]]) -> None:
    for row_index, values in enumerate(rows, start=DATA_START_ROW):
        for column_index, value in enumerate(values, start=1):
            worksheet.cell(row=row_index, column=column_index, value=value)


def _load_supplier_profile(connection: sqlite3.Connection) -> Dict[str, str]:
    raw_row = connection.execute(
        """
        SELECT supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name,
               supplier_address, supplier_email
        FROM tax_invoice_raw
        WHERE supplier_biz_no IS NOT NULL AND supplier_biz_no != ''
        ORDER BY COALESCE(transmit_date, issue_date, written_date) DESC, created_at DESC
        LIMIT 1
        """
    ).fetchone()
    if not raw_row:
        return {
            "biz_no": "",
            "branch_no": "",
            "company_name": "",
            "ceo_name": "",
            "address": "",
            "business_type": "",
            "item_type": "",
            "email": "",
        }

    return {
        "biz_no": raw_row["supplier_biz_no"] or "",
        "branch_no": raw_row["supplier_branch_no"] or "",
        "company_name": raw_row["supplier_company_name"] or "",
        "ceo_name": raw_row["supplier_ceo_name"] or "",
        "address": raw_row["supplier_address"] or "",
        "business_type": "",
        "item_type": "",
        "email": raw_row["supplier_email"] or "",
    }


def _supplier_profile_warnings(profile: Dict[str, str]) -> List[str]:
    warnings = []
    if not profile["biz_no"]:
        warnings.append("일반 양식의 공급자 정보가 raw 이력에서 확인되지 않아 공급자 항목이 비어 있을 수 있습니다.")
    return warnings


def _supplier_profile_errors(profile: Dict[str, str]) -> List[str]:
    required_mapping = {
        "biz_no": "공급자 사업자번호",
        "company_name": "공급자 상호",
        "ceo_name": "공급자 대표자명",
        "address": "공급자 주소",
    }
    return [label for key, label in required_mapping.items() if not clean_text(profile.get(key, ""))]


def _resolve_invoice_type_code(value: str) -> str:
    normalized = clean_text(value)
    if normalized in {"", "계산서", "일반", "05", "05:일반", "05::일반"}:
        return "05"
    return normalized


def _issue_day(issue_date: str) -> str:
    cleaned = clean_text(issue_date)
    if len(cleaned) >= 10 and "-" in cleaned:
        return cleaned[-2:]
    return cleaned[-2:] if len(cleaned) >= 2 else ""


def _issue_date_compact(issue_date: str) -> str:
    return clean_text(issue_date).replace("-", "")


def _item_values(row: sqlite3.Row) -> List[object]:
    item_name = clean_text(row["item_name"]) or "계산서"
    return [
        _issue_day(row["issue_date"]),
        item_name,
        "",
        1,
        row["supply_amount"],
        row["supply_amount"],
        "",
    ]


def _build_standard_template_row(row: sqlite3.Row, supplier_profile: Dict[str, str]) -> List[object]:
    values: List[object] = [
        _resolve_invoice_type_code(row["invoice_type"]),
        _issue_date_compact(row["issue_date"]),
        supplier_profile["biz_no"],
        supplier_profile["branch_no"],
        supplier_profile["company_name"],
        supplier_profile["ceo_name"],
        supplier_profile["address"],
        supplier_profile["business_type"],
        supplier_profile["item_type"],
        supplier_profile["email"],
        row["biz_no"],
        row["branch_no"],
        row["company_name"],
        row["ceo_name"],
        row["address"],
        "",
        "",
        row["email1"],
        row["email2"],
        row["supply_amount"],
        row["remark"],
    ]

    values.extend(_item_values(row))
    for _ in range(ITEM_BLOCK_COUNT - 1):
        values.extend(["", "", "", "", "", "", ""])

    values.extend(["", "", "", "", _receipt_claim_code(row["receipt_claim_type"])])
    return values


def _build_bulk_template_row(row: sqlite3.Row) -> List[object]:
    values: List[object] = [
        _resolve_invoice_type_code(row["invoice_type"]),
        _issue_date_compact(row["issue_date"]),
        row["biz_no"],
        row["branch_no"],
        row["company_name"],
        row["ceo_name"],
        row["address"],
        "",
        "",
        row["email1"],
        row["email2"],
        row["supply_amount"],
        row["remark"],
    ]

    values.extend(_item_values(row))
    for _ in range(ITEM_BLOCK_COUNT - 1):
        values.extend(["", "", "", "", "", "", ""])

    values.extend(["", "", "", "", _receipt_claim_code(row["receipt_claim_type"])])
    return values


def _receipt_claim_code(value: str) -> str:
    normalized = clean_text(value)
    if normalized in {"01", "영수"}:
        return "01"
    if normalized in {"02", "청구"}:
        return "02"
    return normalized
