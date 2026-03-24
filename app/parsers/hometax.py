from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from app.config import EXPECTED_DOWNLOAD_COLUMNS
from app.io.excel import ExcelReadError, read_excel_frame
from app.utils import (
    clean_text,
    normalize_biz_no,
    normalize_branch_no,
    normalize_email,
    parse_date_value,
    parse_int_value,
)


class HometaxParseError(Exception):
    pass


def _find_header_row(raw_df: pd.DataFrame) -> int:
    for index in range(min(15, len(raw_df))):
        row_values = [clean_text(value) for value in raw_df.iloc[index].tolist()]
        row_set = set(filter(None, row_values))
        if {
            "작성일자",
            "승인번호",
            "공급받는자사업자등록번호",
        }.issubset(row_set):
            return index
    raise HometaxParseError("헤더 행을 찾지 못했습니다. 홈택스 다운로드 엑셀인지 확인해 주세요.")


def _normalize_row(values: List[object]) -> Dict[str, object]:
    row = dict(zip(EXPECTED_DOWNLOAD_COLUMNS, values[: len(EXPECTED_DOWNLOAD_COLUMNS)]))
    row["written_date"] = parse_date_value(row["written_date"])
    row["issue_date"] = parse_date_value(row["issue_date"])
    row["transmit_date"] = parse_date_value(row["transmit_date"])
    row["supplier_biz_no"] = normalize_biz_no(row["supplier_biz_no"])
    row["supplier_branch_no"] = normalize_branch_no(row["supplier_branch_no"])
    row["supplier_company_name"] = clean_text(row["supplier_company_name"])
    row["supplier_ceo_name"] = clean_text(row["supplier_ceo_name"])
    row["supplier_address"] = clean_text(row["supplier_address"])
    row["buyer_biz_no"] = normalize_biz_no(row["buyer_biz_no"])
    row["buyer_branch_no"] = normalize_branch_no(row["buyer_branch_no"])
    row["buyer_company_name"] = clean_text(row["buyer_company_name"])
    row["buyer_ceo_name"] = clean_text(row["buyer_ceo_name"])
    row["buyer_address"] = clean_text(row["buyer_address"])
    row["total_amount"] = parse_int_value(row["total_amount"])
    row["supply_amount"] = parse_int_value(row["supply_amount"])
    row["invoice_category"] = clean_text(row["invoice_category"])
    row["invoice_type"] = clean_text(row["invoice_type"])
    row["issue_type"] = clean_text(row["issue_type"])
    row["remark"] = clean_text(row["remark"])
    row["receipt_claim_type"] = clean_text(row["receipt_claim_type"])
    row["supplier_email"] = normalize_email(row["supplier_email"])
    row["buyer_email1"] = normalize_email(row["buyer_email1"])
    row["buyer_email2"] = normalize_email(row["buyer_email2"])
    row["trustee_biz_no"] = normalize_biz_no(row["trustee_biz_no"])
    row["trustee_company_name"] = clean_text(row["trustee_company_name"])
    return row


def parse_hometax_excel(file_path: str | Path) -> Tuple[List[Dict[str, object]], List[str]]:
    try:
        raw_df, warnings = read_excel_frame(file_path, header=None)
    except ExcelReadError as exc:
        raise HometaxParseError(str(exc)) from exc

    header_row = _find_header_row(raw_df)
    data_df = raw_df.iloc[header_row + 1 :].reset_index(drop=True)

    if data_df.shape[1] < len(EXPECTED_DOWNLOAD_COLUMNS):
        raise HometaxParseError("필수 컬럼 수가 부족합니다. 홈택스 다운로드 파일 형식을 확인해 주세요.")

    rows: List[Dict[str, object]] = []

    for row_index in range(len(data_df)):
        values = data_df.iloc[row_index].tolist()
        if all(not clean_text(value) for value in values[: len(EXPECTED_DOWNLOAD_COLUMNS)]):
            continue

        first_value = clean_text(values[0])
        if first_value.startswith("="):
            continue

        normalized = _normalize_row(values)
        rows.append(normalized)

    if not rows:
        raise HometaxParseError("읽을 수 있는 데이터 행이 없습니다.")

    if data_df.shape[1] > len(EXPECTED_DOWNLOAD_COLUMNS):
        warnings.append("추가 컬럼이 감지되었지만 MVP 기준 필수 컬럼만 사용했습니다.")

    return rows, warnings
