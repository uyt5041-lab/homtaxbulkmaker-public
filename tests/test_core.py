import sqlite3
from io import BytesIO
from datetime import date

from pathlib import Path
import tempfile

import openpyxl
import pandas as pd
import run_desktop
import xlrd
from streamlit.testing.v1 import AppTest

import app.db as app_db
import app.exporters.hometax_upload as hometax_upload
import app.io.excel as excel_io
import app.services.import_service as import_service
from app import config as app_config
from app.db import init_db
from app.services.dashboard_service import (
    delete_export_files,
    list_export_files,
    list_favorite_clients,
    list_favorite_clients_by_total_amount,
    list_manual_favorite_clients,
    list_tax_invoice_rows,
)
from app.exporters.hometax_upload import export_issue_requests
from app.exporters.hometax_upload import resolve_export_mode
from app.io.excel import convert_xlsx_bytes_to_xls, ensure_xlsx, read_excel_frame
from app.services.client_service import merge_raw_rows_into_clients
from app.services.client_service import (
    add_client_favorite,
    is_client_favorite,
    remove_client_favorite,
    search_clients,
    upsert_manual_client,
)
from app.services.import_service import import_hometax_file
from app.services.issue_service import create_issue_request, delete_issue_request, list_issue_requests
from app.services.issue_service import clone_issue_requests_from_exports
from app.utils import normalize_biz_no, parse_int_value


def _memory_connection():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    init_db(connection)
    return connection


def _sample_upload_headers():
    return [
        "작성일자",
        "승인번호",
        "발급일자",
        "전송일자",
        "공급자사업자등록번호",
        "종사업장번호",
        "상호",
        "대표자명",
        "주소",
        "공급받는자사업자등록번호",
        "종사업장번호",
        "상호",
        "대표자명",
        "주소",
        "합계금액",
        "공급가액",
        "전자세금계산서 분류",
        "전자세금계산서종류",
        "발급유형",
        "비고",
        "영수/청구 구분",
        "공급자 이메일",
        "공급받는자 이메일1",
        "공급받는자 이메일2",
        "수탁사업자등록번호",
        "상호",
    ]


def _sample_upload_row():
    return [
        "2026-03-01",
        "APPR-001",
        "2026-03-01",
        "2026-03-01",
        "123-45-67890",
        "",
        "공급자상호",
        "공급자대표",
        "서울시 중구 세종대로 1",
        "999-99-99999",
        "",
        "테스트거래처",
        "홍길동",
        "서울시 강남구 테헤란로 100",
        "11,000",
        "10,000",
        "계산서",
        "05",
        "일반",
        "샘플 비고",
        "영수",
        "supplier@example.com",
        "buyer@example.com",
        "",
        "",
        "",
    ]


def _build_sample_upload_bytes(row=None):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "목록조회"
    sheet.append(["(수정) 계산서 목록조회"])
    sheet.append([""])
    sheet.append(_sample_upload_headers())
    sheet.append(row or _sample_upload_row())

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _sample_upload_row_for(
    buyer_biz_no: str,
    buyer_company_name: str,
    supply_amount: str = "10,000",
    total_amount: str = "11,000",
):
    row = _sample_upload_row()
    row[9] = buyer_biz_no
    row[11] = buyer_company_name
    row[14] = total_amount
    row[15] = supply_amount
    row[22] = f"{buyer_company_name}@example.com"
    return row


def _patch_runtime_paths(monkeypatch, base_dir: Path):
    data_dir = base_dir / "data"
    raw_dir = data_dir / "raw_upload"
    generated_dir = data_dir / "generated"
    converted_dir = data_dir / "converted"
    db_path = data_dir / "app.db"

    monkeypatch.setattr(app_db, "RAW_UPLOAD_DIR", raw_dir)
    monkeypatch.setattr(app_db, "GENERATED_DIR", generated_dir)
    monkeypatch.setattr(app_db, "CONVERTED_DIR", converted_dir)
    monkeypatch.setattr(app_db, "DB_PATH", db_path)
    monkeypatch.setattr(import_service, "RAW_UPLOAD_DIR", raw_dir)
    monkeypatch.setattr(hometax_upload, "GENERATED_DIR", generated_dir)
    return db_path


def _click_button_by_label(app_test: AppTest, label: str) -> None:
    for button in app_test.button:
        if button.label == label:
            button.click()
            return
    raise AssertionError(f"Button not found: {label}")


def _set_text_input_by_label(app_test: AppTest, label: str, value: str) -> None:
    for text_input in app_test.text_input:
        if text_input.label == label and not getattr(text_input, "disabled", False):
            text_input.set_value(value)
            return
    raise AssertionError(f"Editable text_input not found: {label}")


def _set_date_input_by_label(app_test: AppTest, label: str, value) -> None:
    for date_input in app_test.date_input:
        if date_input.label == label and not getattr(date_input, "disabled", False):
            date_input.set_value(value)
            return
    raise AssertionError(f"Editable date_input not found: {label}")


def test_normalize_biz_no():
    assert normalize_biz_no("123-45-67890") == "1234567890"
    assert normalize_biz_no("123456789") == ""


def test_parse_int_value():
    assert parse_int_value("1,000") == 1000
    assert parse_int_value("") is None


def test_run_desktop_reuses_existing_instance(monkeypatch, tmp_path):
    state_path = tmp_path / "desktop_runtime.json"
    state_path.write_text('{"pid": 3210, "port": 8567}', encoding="utf-8")
    opened_urls = []

    monkeypatch.setenv("HOMETAX_RUNTIME_STATE_PATH", str(state_path))
    monkeypatch.setattr(run_desktop.os, "getpid", lambda: 9999)
    monkeypatch.setattr(run_desktop, "_is_pid_alive", lambda pid: pid == 3210)
    monkeypatch.setattr(run_desktop, "_process_command", lambda pid: "HometaxBulkMaker.exe")
    monkeypatch.setattr(run_desktop, "_is_port_open", lambda port: port == 8567)
    monkeypatch.setattr(run_desktop, "_is_streamlit_alive", lambda port: False)
    monkeypatch.setattr(run_desktop, "_terminate_pid", lambda pid: (_ for _ in ()).throw(AssertionError("should not terminate")))
    monkeypatch.setattr(run_desktop.webbrowser, "open", lambda url: opened_urls.append(url))

    handled = run_desktop._handle_existing_instance()

    assert handled is True
    assert opened_urls == ["http://localhost:8567"]
    assert state_path.exists()


def test_run_desktop_cleans_stale_managed_instance(monkeypatch, tmp_path):
    state_path = tmp_path / "desktop_runtime.json"
    state_path.write_text('{"pid": 3210, "port": 8567}', encoding="utf-8")
    terminated = []

    monkeypatch.setenv("HOMETAX_RUNTIME_STATE_PATH", str(state_path))
    monkeypatch.setattr(run_desktop.os, "getpid", lambda: 9999)
    monkeypatch.setattr(run_desktop, "_is_pid_alive", lambda pid: pid == 3210)
    monkeypatch.setattr(run_desktop, "_process_command", lambda pid: "HometaxBulkMaker.exe")
    monkeypatch.setattr(run_desktop, "_is_port_open", lambda port: False)
    monkeypatch.setattr(run_desktop, "_is_streamlit_alive", lambda port: False)
    monkeypatch.setattr(run_desktop, "_terminate_pid", lambda pid: terminated.append(pid))
    monkeypatch.setattr(run_desktop.webbrowser, "open", lambda url: (_ for _ in ()).throw(AssertionError("should not open browser")))

    handled = run_desktop._handle_existing_instance()

    assert handled is False
    assert terminated == [3210]
    assert not state_path.exists()


def test_resolve_packaged_app_home_for_windows_uses_localappdata():
    app_home = app_config._resolve_packaged_app_home(  # noqa: SLF001
        env={"LOCALAPPDATA": r"C:\Users\user\AppData\Local"},
        home=Path("/Users/pio"),
        system_name="Windows",
    )
    assert app_home == Path(r"C:\Users\user\AppData\Local") / "HometaxBulkMaker"


def test_resolve_packaged_app_home_for_windows_falls_back_to_appdata():
    app_home = app_config._resolve_packaged_app_home(  # noqa: SLF001
        env={"APPDATA": r"C:\Users\user\AppData\Roaming"},
        home=Path("/Users/pio"),
        system_name="Windows",
    )
    assert app_home == Path(r"C:\Users\user\AppData\Roaming") / "HometaxBulkMaker"


def test_merge_raw_rows_creates_and_updates_client():
    connection = _memory_connection()
    first_row = {
        "id": "raw-1",
        "buyer_biz_no": "1234567890",
        "buyer_branch_no": "",
        "buyer_company_name": "테스트상사",
        "buyer_ceo_name": "홍길동",
        "buyer_address": "서울시 강남구",
        "buyer_email1": "",
        "buyer_email2": "",
        "transmit_date": "2025-01-10",
        "issue_date": "2025-01-10",
        "written_date": "2025-01-10",
    }
    second_row = {
        **first_row,
        "id": "raw-2",
        "buyer_address": "서울시 강남구 테헤란로 100",
        "buyer_email1": "hello@example.com",
        "transmit_date": "2025-02-01",
        "issue_date": "2025-02-01",
        "written_date": "2025-02-01",
    }

    first_summary = merge_raw_rows_into_clients(connection, [first_row])
    second_summary = merge_raw_rows_into_clients(connection, [second_row])

    client = connection.execute("SELECT * FROM client_master").fetchone()
    assert first_summary["new_clients"] == 1
    assert second_summary["updated_clients"] == 1
    assert client["address"] == "서울시 강남구 테헤란로 100"
    assert client["email1"] == "hello@example.com"


def test_resolve_export_mode():
    assert resolve_export_mode(1, "auto") == "standard"
    assert resolve_export_mode(100, "auto") == "standard"
    assert resolve_export_mode(101, "auto") == "bulk"
    assert resolve_export_mode(1, "standard") == "standard"


def test_delete_issue_request():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-1', '9999999999', '', '테스트거래처', '홍길동', '서울시 송파구',
            'buyer@example.com', '', '2026-03-04T00:00:00', '2026-03-04', 'active',
            '2026-03-04T00:00:00', '2026-03-04T00:00:00', NULL
        )
        """
    )
    issue_id = create_issue_request(
        connection=connection,
        client_id="client-1",
        issue_date="2026-03-04",
        invoice_type="05",
        receipt_claim_type="영수",
        supply_amount=10000,
    )
    connection.commit()

    delete_issue_request(connection, issue_id)
    connection.commit()

    deleted = connection.execute("SELECT * FROM issue_request WHERE id = ?", (issue_id,)).fetchone()
    assert deleted is None


def test_upsert_manual_client_creates_and_updates():
    connection = _memory_connection()
    created = upsert_manual_client(
        connection=connection,
        biz_no="123-45-67890",
        branch_no="",
        company_name="수동거래처",
        ceo_name="대표자",
        address="서울시 강남구",
        email1="first@example.com",
        email2="",
    )
    connection.commit()
    assert created["biz_no"] == "1234567890"
    assert created["company_name"] == "수동거래처"

    updated = upsert_manual_client(
        connection=connection,
        biz_no="1234567890",
        branch_no="",
        company_name="수동거래처(수정)",
        ceo_name="대표자2",
        address="서울시 서초구",
        email1="next@example.com",
        email2="alt@example.com",
    )
    connection.commit()

    assert updated["id"] == created["id"]
    assert updated["company_name"] == "수동거래처(수정)"
    assert updated["ceo_name"] == "대표자2"
    assert updated["email1"] == "next@example.com"
    assert updated["email2"] == "alt@example.com"


def test_search_clients_supports_ceo_name_filter():
    connection = _memory_connection()
    upsert_manual_client(
        connection=connection,
        biz_no="321-54-98765",
        branch_no="",
        company_name="대표검색거래처",
        ceo_name="김대표",
        address="서울시 마포구",
        email1="ceo@example.com",
        email2="",
    )
    connection.commit()

    result = search_clients(connection, "김대표")
    assert len(result) == 1
    assert result[0]["company_name"] == "대표검색거래처"
    assert result[0]["ceo_name"] == "김대표"


def test_manual_favorite_register_and_unregister():
    connection = _memory_connection()
    created = upsert_manual_client(
        connection=connection,
        biz_no="123-45-67890",
        branch_no="",
        company_name="수동즐겨찾기거래처",
        ceo_name="대표자",
        address="서울시 중구",
        email1="favorite@example.com",
        email2="",
    )
    connection.commit()

    assert is_client_favorite(connection, created["id"]) is False

    add_client_favorite(connection, created["id"])
    connection.commit()

    assert is_client_favorite(connection, created["id"]) is True
    manual_favorites = list_manual_favorite_clients(connection, limit=10)
    assert len(manual_favorites) == 1
    assert manual_favorites[0]["client_id"] == created["id"]
    assert manual_favorites[0]["biz_no"] == "1234567890"

    remove_client_favorite(connection, created["id"])
    connection.commit()

    assert is_client_favorite(connection, created["id"]) is False
    assert list_manual_favorite_clients(connection, limit=10) == []


def test_ensure_xlsx_keeps_xlsx_as_is():
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = Path(temp_dir) / "sample.xlsx"
        sample.write_bytes(b"test")
        result = ensure_xlsx(sample, Path(temp_dir) / "converted")
        assert result.output_path == sample
        assert result.method == "none"


def test_ensure_xlsx_handles_xls_with_or_without_converter():
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = Path(temp_dir) / "sample.xls"
        sample.write_bytes(b"test")
        result = ensure_xlsx(sample, Path(temp_dir) / "converted")
        if result.method == "libreoffice":
            assert result.output_path.suffix.lower() == ".xlsx"
        else:
            assert result.output_path == sample
        assert result.method in {"xlrd_fallback", "libreoffice"}


def test_convert_xlsx_bytes_to_xls_falls_back_without_libreoffice(monkeypatch):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet["A1"] = "엑셀 업로드 양식(전자계산서-일반)"
    sheet["A7"] = "05"

    buffer = BytesIO()
    workbook.save(buffer)

    monkeypatch.setattr(excel_io, "find_office_converter", lambda: None)
    converted_bytes, warnings, method = convert_xlsx_bytes_to_xls(buffer.getvalue(), "sample_export")

    assert converted_bytes[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    assert method == "xlwt_fallback"
    assert warnings
    assert "LibreOffice" in warnings[0]


def test_preferred_xls_conversion_method_prefers_excel_on_windows(monkeypatch):
    monkeypatch.setattr(excel_io.platform, "system", lambda: "Windows")
    monkeypatch.setattr(excel_io, "_is_excel_com_available", lambda: True)
    monkeypatch.setattr(excel_io, "find_office_converter", lambda: None)
    assert excel_io._preferred_xls_conversion_method() == "excel_com"  # noqa: SLF001


def test_preferred_xls_conversion_method_uses_libreoffice_when_available(monkeypatch):
    monkeypatch.setattr(excel_io.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(excel_io, "_is_excel_com_available", lambda: False)
    monkeypatch.setattr(excel_io, "find_office_converter", lambda: "/Applications/LibreOffice.app/Contents/MacOS/soffice")
    assert excel_io._preferred_xls_conversion_method() == "libreoffice"  # noqa: SLF001


def test_read_excel_frame_returns_dataframe_for_first_sheet():
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = Path(temp_dir) / "sample.xlsx"
        with pd.ExcelWriter(sample, engine="openpyxl") as writer:
            pd.DataFrame([["a", "b"]]).to_excel(writer, sheet_name="Sheet1", index=False, header=False)
            pd.DataFrame([["c", "d"]]).to_excel(writer, sheet_name="Sheet2", index=False, header=False)

        frame, warnings = read_excel_frame(sample)
        assert isinstance(frame, pd.DataFrame)
        assert frame.iloc[0, 0] == "a"
        assert warnings == []


def test_standard_export_writes_template_row():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO source_file (id, original_name, stored_path, file_hash, uploaded_at, uploaded_by, status, row_count, note)
        VALUES ('source-1', 'sample.xlsx', '/tmp/sample.xlsx', 'hash-1', '2026-03-04T00:00:00', 'test', 'parsed', 1, NULL)
        """
    )
    connection.execute(
        """
        INSERT INTO tax_invoice_raw (
            id, source_file_id, written_date, approval_no, issue_date, transmit_date,
            supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name, supplier_address,
            buyer_biz_no, buyer_branch_no, buyer_company_name, buyer_ceo_name, buyer_address,
            total_amount, supply_amount, invoice_category, invoice_type, issue_type, remark,
            receipt_claim_type, supplier_email, buyer_email1, buyer_email2,
            trustee_biz_no, trustee_company_name, created_at
        ) VALUES (
            'raw-1', 'source-1', '2026-03-01', 'appr-1', '2026-03-01', '2026-03-01',
            '1234567890', '', '공급자상호', '공급자대표', '서울시 중구',
            '9999999999', '', '임시거래처', '임시대표', '서울시 강남구',
            11000, 10000, '계산서', '05', '일반', '', '01', 'supplier@example.com',
            'buyer@example.com', '', '', '', '2026-03-01T00:00:00'
        )
        """
    )
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-1', '9999999999', '', '테스트거래처', '홍길동', '서울시 송파구',
            'buyer@example.com', '', '2026-03-04T00:00:00', '2026-03-04', 'active',
            '2026-03-04T00:00:00', '2026-03-04T00:00:00', 'raw-1'
        )
        """
    )
    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (
            'issue-1', 'client-1', '2026-03-04', '05', '영수',
            10000, 0, 10000, '테스트품목', '비고',
            'manual', NULL, NULL, 'draft',
            NULL, NULL, '2026-03-04T00:00:00', '2026-03-04T00:00:00'
        )
        """
    )
    connection.commit()

    with tempfile.TemporaryDirectory() as temp_dir:
        original_generated_dir = hometax_upload.GENERATED_DIR
        try:
            hometax_upload.GENERATED_DIR = Path(temp_dir)
            result = export_issue_requests(connection, ["issue-1"], requested_mode="standard")
            workbook = xlrd.open_workbook(file_contents=result["bytes"])
            sheet = workbook.sheet_by_index(0)
            assert result["row_count"] == 1
            assert result["supply_amount_sum"] == 10000
            assert result["tax_amount_sum"] == 0
            assert result["total_amount_sum"] == 10000
            assert result["file_name"].endswith(".xls")
            assert sheet.cell_value(0, 0) == "엑셀 업로드 양식(전자계산서-일반)"
            assert sheet.cell_value(6, 0) == "05"
            assert sheet.cell_value(6, 2) == "1234567890"
            assert sheet.cell_value(6, 10) == "9999999999"
            assert sheet.cell_value(6, 12) == "테스트거래처"
            assert sheet.cell_value(6, 22) == "테스트품목"
            assert sheet.cell_value(6, 24) == 1.0
            assert sheet.cell_value(6, 25) == 10000.0
            assert sheet.cell_value(6, 26) == 10000.0
            assert sheet.cell_value(6, 53) == "01"
        finally:
            hometax_upload.GENERATED_DIR = original_generated_dir


def test_import_hometax_file_with_sample_upload_creates_raw_and_client(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = _patch_runtime_paths(monkeypatch, Path(temp_dir))
        summary = import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        assert summary["duplicate"] is False
        assert summary["row_count"] == 1
        assert summary["new_clients"] == 1
        assert summary["updated_clients"] == 0
        assert summary["warnings"] == []

        connection = sqlite3.connect(str(db_path))
        connection.row_factory = sqlite3.Row
        try:
            source_file = connection.execute("SELECT * FROM source_file").fetchone()
            raw_row = connection.execute("SELECT * FROM tax_invoice_raw").fetchone()
            client = connection.execute("SELECT * FROM client_master").fetchone()

            assert source_file["status"] == "parsed"
            assert source_file["row_count"] == 1
            assert Path(source_file["stored_path"]).exists()
            assert raw_row["buyer_biz_no"] == "9999999999"
            assert raw_row["supplier_biz_no"] == "1234567890"
            assert client["company_name"] == "테스트거래처"
            assert client["email1"] == "buyer@example.com"
            assert client["last_used_date"] == "2026-03-01"
        finally:
            connection.close()


def test_standard_export_requires_supplier_profile_for_manual_only_data():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-manual', '1234567890', '', '수동거래처', '대표자', '서울시 서초구',
            'buyer@example.com', '', '2026-03-04T00:00:00', '2026-03-04', 'active',
            '2026-03-04T00:00:00', '2026-03-04T00:00:00', NULL
        )
        """
    )
    issue_id = create_issue_request(
        connection=connection,
        client_id="client-manual",
        issue_date="2026-03-04",
        invoice_type="05",
        receipt_claim_type="영수",
        supply_amount=10000,
        item_name="생화",
        remark="",
    )
    connection.commit()

    try:
        export_issue_requests(connection, [issue_id], requested_mode="standard")
        raise AssertionError("Expected export to fail without supplier profile")
    except ValueError as exc:
        assert "공급자 정보가 부족합니다" in str(exc)


def test_clone_issue_requests_from_exports_creates_draft_copies():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO export_file (id, file_name, stored_path, row_count, created_at, created_by, status)
        VALUES ('export-1', 'sample.xls', '/tmp/sample.xls', 1, '2026-03-04T00:00:00', 'test', 'generated')
        """
    )
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-restore', '9999999999', '', '복원거래처', '홍길동', '서울시 송파구',
            'buyer@example.com', '', '2026-03-04T00:00:00', '2026-03-04', 'active',
            '2026-03-04T00:00:00', '2026-03-04T00:00:00', NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (
            'issue-exported', 'client-restore', '2026-03-04', '05', '영수',
            15000, 0, 15000, '장미꽃다발', '수정용',
            'manual', NULL, NULL, 'exported',
            'export-1', NULL, '2026-03-04T00:00:00', '2026-03-04T00:00:00'
        )
        """
    )
    connection.commit()

    restored_count = clone_issue_requests_from_exports(connection, ["export-1"])
    connection.commit()

    restored_rows = connection.execute(
        """
        SELECT status, exported_file_id, supply_amount, item_name, remark
        FROM issue_request
        WHERE client_id = 'client-restore'
        ORDER BY created_at ASC
        """
    ).fetchall()

    assert restored_count == 1
    assert len(restored_rows) == 2
    assert restored_rows[0]["status"] == "exported"
    assert restored_rows[1]["status"] == "draft"
    assert restored_rows[1]["exported_file_id"] is None
    assert restored_rows[1]["supply_amount"] == 15000
    assert restored_rows[1]["item_name"] == "장미꽃다발"
    assert restored_rows[1]["remark"] == "수정용"


def test_import_hometax_file_accumulates_multiple_files(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = _patch_runtime_paths(monkeypatch, Path(temp_dir))
        first_summary = import_hometax_file(
            "sample_upload_1.xlsx",
            _build_sample_upload_bytes(_sample_upload_row_for("999-99-99999", "테스트거래처1")),
            uploaded_by="pytest",
        )
        second_summary = import_hometax_file(
            "sample_upload_2.xlsx",
            _build_sample_upload_bytes(_sample_upload_row_for("888-88-88888", "테스트거래처2")),
            uploaded_by="pytest",
        )

        assert first_summary["duplicate"] is False
        assert second_summary["duplicate"] is False

        connection = sqlite3.connect(str(db_path))
        connection.row_factory = sqlite3.Row
        try:
            source_file_count = connection.execute("SELECT COUNT(*) FROM source_file").fetchone()[0]
            raw_row_count = connection.execute("SELECT COUNT(*) FROM tax_invoice_raw").fetchone()[0]
            client_count = connection.execute("SELECT COUNT(*) FROM client_master").fetchone()[0]

            assert source_file_count == 2
            assert raw_row_count == 2
            assert client_count == 2
        finally:
            connection.close()


def test_favorite_clients_top10_and_raw_filter():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO source_file (id, original_name, stored_path, file_hash, uploaded_at, uploaded_by, status, row_count, note)
        VALUES ('source-1', 'sample.xlsx', '/tmp/sample.xlsx', 'hash-1', '2026-03-04T00:00:00', 'test', 'parsed', 3, NULL)
        """
    )

    for idx, biz_no in enumerate(["1111111111", "2222222222", "3333333333"], start=1):
        connection.execute(
            """
            INSERT INTO client_master (
                id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
                last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
            ) VALUES (?, ?, '', ?, ?, ?, ?, '', ?, '2026-03-01', 'active', ?, ?, NULL)
            """,
            (
                f"client-{idx}",
                biz_no,
                f"거래처{idx}",
                f"대표{idx}",
                f"주소{idx}",
                f"buyer{idx}@example.com",
                "2026-03-04T00:00:00",
                "2026-03-04T00:00:00",
                "2026-03-04T00:00:00",
            ),
        )
        connection.execute(
            """
            INSERT INTO tax_invoice_raw (
                id, source_file_id, written_date, approval_no, issue_date, transmit_date,
                supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name, supplier_address,
                buyer_biz_no, buyer_branch_no, buyer_company_name, buyer_ceo_name, buyer_address,
                total_amount, supply_amount, invoice_category, invoice_type, issue_type, remark,
                receipt_claim_type, supplier_email, buyer_email1, buyer_email2,
                trustee_biz_no, trustee_company_name, created_at
            ) VALUES (?, 'source-1', '2026-03-01', ?, '2026-03-01', '2026-03-01',
                      '1234567890', '', '공급자', '대표', '주소',
                      ?, '', ?, ?, ?, 11000, 10000, '계산서', '05', '일반', '',
                      '01', 'supplier@example.com', ?, '', '', '', '2026-03-01T00:00:00')
            """,
            (
                f"raw-{idx}",
                f"APPROVAL-{idx}",
                biz_no,
                f"거래처{idx}",
                f"대표{idx}",
                f"주소{idx}",
                f"buyer{idx}@example.com",
            ),
        )

    def insert_issue(issue_id: str, client_id: str, created_at: str):
        connection.execute(
            """
            INSERT INTO issue_request (
                id, client_id, issue_date, invoice_type, receipt_claim_type,
                supply_amount, tax_amount, total_amount, item_name, remark,
                source_type, source_file_id, extracted_json, status,
                exported_file_id, error_message, created_at, updated_at
            ) VALUES (?, ?, '2026-03-04', '05', '영수',
                      10000, 0, 10000, '품목', '',
                      'manual', NULL, NULL, 'draft',
                      NULL, NULL, ?, ?)
            """,
            (issue_id, client_id, created_at, created_at),
        )

    insert_issue("issue-1", "client-1", "2026-03-04T10:00:00")
    insert_issue("issue-2", "client-1", "2026-03-04T11:00:00")
    insert_issue("issue-3", "client-1", "2026-03-04T12:00:00")
    insert_issue("issue-4", "client-2", "2026-03-04T10:00:00")
    insert_issue("issue-5", "client-2", "2026-03-04T11:00:00")
    insert_issue("issue-6", "client-3", "2026-03-04T10:00:00")
    connection.commit()

    favorites = list_favorite_clients(connection, limit=2)
    assert len(favorites) == 2
    assert favorites[0]["biz_no"] == "1111111111"
    assert favorites[0]["issue_count"] == 3
    assert favorites[1]["biz_no"] == "2222222222"
    assert favorites[1]["issue_count"] == 2

    filtered_rows = list_tax_invoice_rows(
        connection,
        favorites_only=True,
        favorite_limit=2,
        limit=10,
    )
    filtered_biz_nos = {row["buyer_biz_no"] for row in filtered_rows}
    assert filtered_biz_nos == {"1111111111", "2222222222"}


def test_raw_filter_includes_manual_favorites():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO source_file (id, original_name, stored_path, file_hash, uploaded_at, uploaded_by, status, row_count, note)
        VALUES ('source-manual-1', 'sample.xlsx', '/tmp/sample.xlsx', 'hash-manual-1', '2026-03-04T00:00:00', 'test', 'parsed', 1, NULL)
        """
    )
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-manual-1', '7777777777', '', '수동즐겨찾기', '대표', '주소',
            'manual@example.com', '', '2026-03-04T00:00:00', '2026-03-01', 'active',
            '2026-03-04T00:00:00', '2026-03-04T00:00:00', NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO tax_invoice_raw (
            id, source_file_id, written_date, approval_no, issue_date, transmit_date,
            supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name, supplier_address,
            buyer_biz_no, buyer_branch_no, buyer_company_name, buyer_ceo_name, buyer_address,
            total_amount, supply_amount, invoice_category, invoice_type, issue_type, remark,
            receipt_claim_type, supplier_email, buyer_email1, buyer_email2,
            trustee_biz_no, trustee_company_name, created_at
        ) VALUES (
            'raw-manual-1', 'source-manual-1', '2026-03-01', 'APPR-MANUAL-1', '2026-03-01', '2026-03-01',
            '1234567890', '', '공급자', '대표', '주소',
            '7777777777', '', '수동즐겨찾기', '대표', '주소',
            11000, 10000, '계산서', '05', '일반', '', '01', 'supplier@example.com',
            'manual@example.com', '', '', '', '2026-03-01T00:00:00'
        )
        """
    )
    connection.commit()

    add_client_favorite(connection, "client-manual-1")
    connection.commit()

    filtered_rows = list_tax_invoice_rows(connection, favorites_only=True, limit=10)
    assert len(filtered_rows) == 1
    assert filtered_rows[0]["buyer_biz_no"] == "7777777777"


def test_raw_filter_supports_ceo_name_query():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO source_file (id, original_name, stored_path, file_hash, uploaded_at, uploaded_by, status, row_count, note)
        VALUES ('source-ceo-1', 'ceo_sample.xlsx', '/tmp/ceo_sample.xlsx', 'hash-ceo-1', '2026-03-04T00:00:00', 'test', 'parsed', 1, NULL)
        """
    )
    connection.execute(
        """
        INSERT INTO tax_invoice_raw (
            id, source_file_id, written_date, approval_no, issue_date, transmit_date,
            supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name, supplier_address,
            buyer_biz_no, buyer_branch_no, buyer_company_name, buyer_ceo_name, buyer_address,
            total_amount, supply_amount, invoice_category, invoice_type, issue_type, remark,
            receipt_claim_type, supplier_email, buyer_email1, buyer_email2,
            trustee_biz_no, trustee_company_name, created_at
        ) VALUES (
            'raw-ceo-1', 'source-ceo-1', '2026-03-01', 'APPR-CEO-1', '2026-03-01', '2026-03-01',
            '1234567890', '', '공급자', '공급자대표', '서울시 중구',
            '6666666666', '', '대표자검색거래처', '찾는대표', '서울시 강서구',
            11000, 10000, '계산서', '05', '일반', '', '01', 'supplier@example.com',
            'buyer@example.com', '', '', '', '2026-03-01T00:00:00'
        )
        """
    )
    connection.commit()

    rows = list_tax_invoice_rows(connection, query="찾는대표", limit=10)
    assert len(rows) == 1
    assert rows[0]["buyer_biz_no"] == "6666666666"


def test_favorite_clients_by_total_amount_top10():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO source_file (id, original_name, stored_path, file_hash, uploaded_at, uploaded_by, status, row_count, note)
        VALUES ('source-amount-1', 'amount.xlsx', '/tmp/amount.xlsx', 'hash-amount-1', '2026-03-04T00:00:00', 'test', 'parsed', 4, NULL)
        """
    )

    for idx, biz_no in enumerate(["1111111111", "2222222222", "3333333333"], start=1):
        connection.execute(
            """
            INSERT INTO client_master (
                id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
                last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
            ) VALUES (?, ?, '', ?, ?, ?, ?, '', ?, '2026-03-01', 'active', ?, ?, NULL)
            """,
            (
                f"client-amt-{idx}",
                biz_no,
                f"금액거래처{idx}",
                f"대표{idx}",
                f"주소{idx}",
                f"buyer{idx}@example.com",
                "2026-03-04T00:00:00",
                "2026-03-04T00:00:00",
                "2026-03-04T00:00:00",
            ),
        )

    def insert_raw(raw_id: str, biz_no: str, company_name: str, total_amount: int):
        connection.execute(
            """
            INSERT INTO tax_invoice_raw (
                id, source_file_id, written_date, approval_no, issue_date, transmit_date,
                supplier_biz_no, supplier_branch_no, supplier_company_name, supplier_ceo_name, supplier_address,
                buyer_biz_no, buyer_branch_no, buyer_company_name, buyer_ceo_name, buyer_address,
                total_amount, supply_amount, invoice_category, invoice_type, issue_type, remark,
                receipt_claim_type, supplier_email, buyer_email1, buyer_email2,
                trustee_biz_no, trustee_company_name, created_at
            ) VALUES (
                ?, 'source-amount-1', '2026-03-01', ?, '2026-03-01', '2026-03-01',
                '1234567890', '', '공급자', '대표', '주소',
                ?, '', ?, '대표', '주소',
                ?, 10000, '계산서', '05', '일반', '',
                '01', 'supplier@example.com', 'buyer@example.com', '', '', '', '2026-03-01T00:00:00'
            )
            """,
            (raw_id, f"APPROVAL-{raw_id}", biz_no, company_name, total_amount),
        )

    insert_raw("raw-amt-1", "1111111111", "금액거래처1", 55000)
    insert_raw("raw-amt-2", "2222222222", "금액거래처2", 330000)
    insert_raw("raw-amt-3", "2222222222", "금액거래처2", 110000)
    insert_raw("raw-amt-4", "3333333333", "금액거래처3", 220000)
    connection.commit()

    favorites_by_amount = list_favorite_clients_by_total_amount(connection, limit=3)
    assert len(favorites_by_amount) == 3
    assert favorites_by_amount[0]["biz_no"] == "2222222222"
    assert favorites_by_amount[0]["total_amount_sum"] == 440000
    assert favorites_by_amount[1]["biz_no"] == "3333333333"
    assert favorites_by_amount[1]["total_amount_sum"] == 220000
    assert favorites_by_amount[2]["biz_no"] == "1111111111"
    assert favorites_by_amount[2]["total_amount_sum"] == 55000


def test_list_export_files_with_amount_sums_and_order():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-exp-1', '9090909090', '', '히스토리거래처', '대표', '주소',
            'buyer@example.com', '', '2026-03-05T00:00:00', '2026-03-05', 'active',
            '2026-03-05T00:00:00', '2026-03-05T00:00:00', NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO export_file (id, file_name, stored_path, row_count, created_at, created_by, status)
        VALUES ('export-old', 'hometax_standard_upload_old.xlsx', '/tmp/old.xlsx', 1, '2026-03-05T09:00:00', 'pytest', 'generated')
        """
    )
    connection.execute(
        """
        INSERT INTO export_file (id, file_name, stored_path, row_count, created_at, created_by, status)
        VALUES ('export-new', 'hometax_bulk_upload_new.xlsx', '/tmp/new.xlsx', 2, '2026-03-05T10:00:00', 'pytest', 'generated')
        """
    )
    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (
            'issue-exp-1', 'client-exp-1', '2026-03-05', '05', '영수',
            10000, 0, 10000, '품목1', '',
            'manual', NULL, NULL, 'exported',
            'export-old', NULL, '2026-03-05T09:00:00', '2026-03-05T09:00:00'
        )
        """
    )
    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (
            'issue-exp-2', 'client-exp-1', '2026-03-05', '05', '영수',
            20000, 0, 20000, '품목2', '',
            'manual', NULL, NULL, 'exported',
            'export-new', NULL, '2026-03-05T10:00:00', '2026-03-05T10:00:00'
        )
        """
    )
    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (
            'issue-exp-3', 'client-exp-1', '2026-03-05', '05', '영수',
            30000, 0, 30000, '품목3', '',
            'manual', NULL, NULL, 'exported',
            'export-new', NULL, '2026-03-05T10:01:00', '2026-03-05T10:01:00'
        )
        """
    )
    connection.commit()

    rows = list_export_files(connection, limit=10)
    assert len(rows) == 2
    assert rows[0]["id"] == "export-new"
    assert rows[0]["row_count"] == 2
    assert rows[0]["supply_amount_sum"] == 50000
    assert rows[0]["total_amount_sum"] == 50000
    assert rows[1]["id"] == "export-old"
    assert rows[1]["row_count"] == 1
    assert rows[1]["supply_amount_sum"] == 10000
    assert rows[1]["total_amount_sum"] == 10000


def test_delete_export_files_removes_history_and_clears_issue_link():
    connection = _memory_connection()
    connection.execute(
        """
        INSERT INTO client_master (
            id, biz_no, branch_no, company_name, ceo_name, address, email1, email2,
            last_seen_at, last_used_date, status, created_at, updated_at, source_raw_id
        ) VALUES (
            'client-del-1', '8080808080', '', '삭제테스트거래처', '대표', '주소',
            'buyer@example.com', '', '2026-03-05T00:00:00', '2026-03-05', 'active',
            '2026-03-05T00:00:00', '2026-03-05T00:00:00', NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO export_file (id, file_name, stored_path, row_count, created_at, created_by, status)
        VALUES ('export-del-1', 'hometax_standard_upload_del.xlsx', '/tmp/del.xlsx', 1, '2026-03-05T11:00:00', 'pytest', 'generated')
        """
    )
    connection.execute(
        """
        INSERT INTO issue_request (
            id, client_id, issue_date, invoice_type, receipt_claim_type,
            supply_amount, tax_amount, total_amount, item_name, remark,
            source_type, source_file_id, extracted_json, status,
            exported_file_id, error_message, created_at, updated_at
        ) VALUES (
            'issue-del-1', 'client-del-1', '2026-03-05', '05', '영수',
            10000, 0, 10000, '품목', '',
            'manual', NULL, NULL, 'exported',
            'export-del-1', NULL, '2026-03-05T11:00:00', '2026-03-05T11:00:00'
        )
        """
    )
    connection.commit()

    deleted_count = delete_export_files(connection, ["export-del-1"])
    connection.commit()

    assert deleted_count == 1
    remain_export = connection.execute("SELECT * FROM export_file WHERE id = 'export-del-1'").fetchone()
    assert remain_export is None
    issue_row = connection.execute("SELECT * FROM issue_request WHERE id = 'issue-del-1'").fetchone()
    assert issue_row["exported_file_id"] is None


def test_streamlit_service_smoke_path_import_search_create_export(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = _patch_runtime_paths(monkeypatch, Path(temp_dir))
        import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        connection = sqlite3.connect(str(db_path))
        connection.row_factory = sqlite3.Row
        try:
            clients = search_clients(connection, "테스트거래처")
            assert len(clients) == 1
            client = clients[0]

            issue_id = create_issue_request(
                connection=connection,
                client_id=client["id"],
                issue_date="2026-03-04",
                invoice_type="05",
                receipt_claim_type="영수",
                supply_amount=15000,
                item_name="장미꽃다발",
                remark="스모크 테스트",
            )
            connection.commit()

            draft_requests = list_issue_requests(connection, statuses=("draft", "error"))
            assert len(draft_requests) == 1
            assert draft_requests[0]["id"] == issue_id

            export_result = export_issue_requests(connection, [issue_id], requested_mode="standard")
            exported_issue = connection.execute(
                "SELECT * FROM issue_request WHERE id = ?",
                (issue_id,),
            ).fetchone()
            export_file = connection.execute("SELECT * FROM export_file").fetchone()

            assert export_result["export_mode"] == "standard"
            assert export_result["row_count"] == 1
            assert export_result["supply_amount_sum"] == 15000
            assert export_result["tax_amount_sum"] == 0
            assert export_result["total_amount_sum"] == 15000
            assert isinstance(export_result["warnings"], list)
            assert exported_issue["status"] == "exported"
            assert exported_issue["exported_file_id"] == export_file["id"]
            assert export_file["conversion_method"] == export_result["conversion_method"]
            assert Path(export_result["stored_path"]).exists()

            workbook = xlrd.open_workbook(file_contents=export_result["bytes"])
            sheet = workbook.sheet_by_index(0)
            assert export_result["file_name"].endswith(".xls")
            assert sheet.cell_value(0, 0) == "엑셀 업로드 양식(전자계산서-일반)"
            assert sheet.cell_value(6, 0) == "05"
            assert sheet.cell_value(6, 2) == "1234567890"
            assert sheet.cell_value(6, 10) == "9999999999"
            assert sheet.cell_value(6, 12) == "테스트거래처"
            assert sheet.cell_value(6, 22) == "장미꽃다발"
            assert sheet.cell_value(6, 24) == 1.0
            assert sheet.cell_value(6, 25) == 15000.0
            assert sheet.cell_value(6, 26) == 15000.0
            assert sheet.cell_value(6, 53) == "01"
        finally:
            connection.close()


def test_streamlit_app_smoke_draft_to_export(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        _patch_runtime_paths(monkeypatch, Path(temp_dir))
        import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        app_test = AppTest.from_file("/Users/pio/IdeaProjects/hometaxbulkmaker/streamlit_app.py", default_timeout=10)
        app_test.run()

        assert app_test.metric[0].value == "1"
        assert app_test.metric[1].value == "1"
        assert app_test.metric[2].value == "1"
        assert app_test.selectbox[0].options == ["테스트거래처 - 9999999999 - 홍길동"]
        assert any(
            ti.label in {"거래처명", "거래처(읽기전용)"} and "테스트거래처 - 9999999999 - 홍길동" in ti.value
            for ti in app_test.text_input
        )

        _set_text_input_by_label(app_test, "공급가액*", "15000")
        _set_text_input_by_label(app_test, "대표 품목*", "장미꽃다발")
        app_test.text_area[0].set_value("앱 스모크")
        _click_button_by_label(app_test, "저장")
        app_test.run()

        assert any(message.value == "발행 요청이 draft 상태로 저장되었습니다." for message in app_test.success)
        assert len(app_test.multiselect) == 0
        _click_button_by_label(app_test, "홈텍스 전자계산서(일반) 엑셀파일 생성")
        app_test.run()
        assert any("이대로 생성하시겠습니까?" in message.value for message in app_test.warning)
        _click_button_by_label(app_test, "예")
        app_test.run()

        success_messages = [message.value for message in app_test.success]
        info_messages = [message.value for message in app_test.info]
        caption_messages = [caption.value for caption in app_test.caption]

        assert "일반 형식 엑셀 생성이 완료되었습니다." in success_messages
        assert any("적용 템플릿: 일반" in message for message in info_messages)
        assert any("다운로드를 자동으로 시작" in text for text in caption_messages)


def test_manual_add_form_keeps_values_after_validation_error(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        _patch_runtime_paths(monkeypatch, Path(temp_dir))
        import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        app_test = AppTest.from_file("/Users/pio/IdeaProjects/hometaxbulkmaker/streamlit_app.py", default_timeout=10)
        app_test.run()

        _click_button_by_label(app_test, "신규거래처 추가")
        app_test.run()

        _set_text_input_by_label(app_test, "사업자번호*", "1234567890")
        _set_text_input_by_label(app_test, "상호*", "신규거래처")
        _set_text_input_by_label(app_test, "대표자명*", "새대표")
        _set_text_input_by_label(app_test, "주소", "서울시 서초구")
        _click_button_by_label(app_test, "저장")
        app_test.run()

        assert any("필수 입력값을 확인해 주세요" in message.value for message in app_test.error)
        assert any(ti.label == "사업자번호*" and ti.value == "1234567890" for ti in app_test.text_input)
        assert any(ti.label == "상호*" and ti.value == "신규거래처" for ti in app_test.text_input)
        assert any(ti.label == "대표자명*" and ti.value == "새대표" for ti in app_test.text_input)
        assert any(ti.label == "주소" and ti.value == "서울시 서초구" for ti in app_test.text_input)


def test_pending_section_batch_date_update(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = _patch_runtime_paths(monkeypatch, Path(temp_dir))
        import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        app_test = AppTest.from_file("/Users/pio/IdeaProjects/hometaxbulkmaker/streamlit_app.py", default_timeout=10)
        app_test.run()

        _set_text_input_by_label(app_test, "공급가액*", "15000")
        _set_text_input_by_label(app_test, "대표 품목*", "장미꽃다발")
        app_test.text_area[0].set_value("일괄 날짜 변경 테스트")
        _click_button_by_label(app_test, "저장")
        app_test.run()

        _set_date_input_by_label(app_test, "작성일자/일자1 일괄 변경", date(2026, 3, 15))
        _click_button_by_label(app_test, "일괄 날짜 적용")
        app_test.run()

        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        try:
            issue_row = connection.execute("SELECT issue_date FROM issue_request").fetchone()
            assert issue_row is not None
            assert issue_row["issue_date"] == "2026-03-15"
        finally:
            connection.close()


def test_pending_section_blocks_export_while_editing(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        _patch_runtime_paths(monkeypatch, Path(temp_dir))
        import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        app_test = AppTest.from_file("/Users/pio/IdeaProjects/hometaxbulkmaker/streamlit_app.py", default_timeout=10)
        app_test.run()

        _set_text_input_by_label(app_test, "공급가액*", "15000")
        _set_text_input_by_label(app_test, "대표 품목*", "장미꽃다발")
        app_test.text_area[0].set_value("수정중 생성 차단 테스트")
        _click_button_by_label(app_test, "저장")
        app_test.run()

        _click_button_by_label(app_test, "✏")
        app_test.run()
        _click_button_by_label(app_test, "홈텍스 전자계산서(일반) 엑셀파일 생성")
        app_test.run()

        assert any("수정중입니다. 수정 완료 후 진행하세요." == message.value for message in app_test.error)
        assert not any("이대로 생성하시겠습니까?" in message.value for message in app_test.warning)


def test_manual_add_form_allows_blank_address(monkeypatch):
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = _patch_runtime_paths(monkeypatch, Path(temp_dir))
        import_hometax_file("sample_upload.xlsx", _build_sample_upload_bytes(), uploaded_by="pytest")

        app_test = AppTest.from_file("/Users/pio/IdeaProjects/hometaxbulkmaker/streamlit_app.py", default_timeout=10)
        app_test.run()

        _click_button_by_label(app_test, "신규거래처 추가")
        app_test.run()

        _set_text_input_by_label(app_test, "사업자번호*", "1234567890")
        _set_text_input_by_label(app_test, "상호*", "주소없음거래처")
        _set_text_input_by_label(app_test, "대표자명*", "새대표")
        _set_text_input_by_label(app_test, "공급가액*", "10000")
        _set_text_input_by_label(app_test, "대표 품목*", "생화")
        _click_button_by_label(app_test, "저장")
        app_test.run()

        assert any(message.value == "신규 거래처 추가와 발행 요청 저장이 완료되었습니다." for message in app_test.success)

        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        try:
            client = connection.execute(
                "SELECT biz_no, company_name, ceo_name, address FROM client_master WHERE biz_no = ?",
                ("1234567890",),
            ).fetchone()
            assert client is not None
            assert client["company_name"] == "주소없음거래처"
            assert client["ceo_name"] == "새대표"
            assert client["address"] == ""
        finally:
            connection.close()
