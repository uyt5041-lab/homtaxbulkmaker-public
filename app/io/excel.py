from __future__ import annotations

import os
import platform
import shutil
import subprocess
import tempfile
from io import BytesIO
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

import pandas as pd
import openpyxl
import xlwt

from app.config import CONVERTED_DIR


class ExcelReadError(RuntimeError):
    pass


@dataclass
class ConvertResult:
    input_path: Path
    output_path: Path
    converted: bool
    method: str
    note: str = ""


def ensure_xlsx(input_path: str | Path, out_dir: str | Path = CONVERTED_DIR) -> ConvertResult:
    input_path = Path(input_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    suffix = input_path.suffix.lower()
    if suffix == ".xlsx":
        return ConvertResult(
            input_path=input_path,
            output_path=input_path,
            converted=False,
            method="none",
        )

    if suffix != ".xls":
        raise ValueError(f"Unsupported file type: {input_path.suffix}. Only .xls/.xlsx supported.")

    libreoffice = find_office_converter()
    if libreoffice:
        out_path = out_dir / f"{input_path.stem}.xlsx"
        ok, note = _convert_with_libreoffice(libreoffice, input_path, out_dir)
        if ok and out_path.exists() and out_path.stat().st_size > 0:
            return ConvertResult(
                input_path=input_path,
                output_path=out_path,
                converted=True,
                method="libreoffice",
                note=note,
            )

    return ConvertResult(
        input_path=input_path,
        output_path=input_path,
        converted=False,
        method="xlrd_fallback",
        note="LibreOffice를 찾지 못해 .xls 직접 읽기를 시도합니다.",
    )


def read_excel_frame(path: str | Path, sheet_name=0, header=None) -> Tuple[pd.DataFrame, List[str]]:
    result = ensure_xlsx(path)
    warnings: List[str] = []
    if result.note:
        warnings.append(result.note)

    try:
        if result.output_path.suffix.lower() == ".xlsx":
            return (
                pd.read_excel(result.output_path, sheet_name=sheet_name, engine="openpyxl", header=header, dtype=object),
                warnings,
            )

        return (
            pd.read_excel(result.output_path, sheet_name=sheet_name, engine="xlrd", header=header, dtype=object),
            warnings,
        )
    except Exception as exc:
        raise ExcelReadError(
            f"엑셀 읽기에 실패했습니다. method={result.method}, file={result.output_path.name}, note={result.note}, error={exc}"
        ) from exc


def _convert_with_libreoffice(lo_cmd: str, input_path: Path, out_dir: Path) -> Tuple[bool, str]:
    try:
        command = [
            lo_cmd,
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--convert-to",
            "xlsx",
            "--outdir",
            str(out_dir),
            str(input_path),
        ]
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            return False, completed.stderr.strip()[:500]
        return True, completed.stdout.strip()[:500] or "LibreOffice 변환 성공"
    except Exception as exc:
        return False, str(exc)


def convert_xlsx_bytes_to_xls(
    xlsx_bytes: bytes,
    file_stem: str,
    out_dir: str | Path = CONVERTED_DIR,
) -> Tuple[bytes, List[str], str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    office_method = _preferred_xls_conversion_method()
    if office_method:
        with tempfile.TemporaryDirectory(dir=out_dir) as temp_dir:
            temp_path = Path(temp_dir)
            input_path = temp_path / f"{file_stem}.xlsx"
            output_path = temp_path / f"{file_stem}.xls"
            input_path.write_bytes(xlsx_bytes)

            ok, note = _convert_xlsx_to_xls_with_office_method(office_method, input_path, temp_path)
            if ok and output_path.exists() and output_path.stat().st_size > 0:
                return output_path.read_bytes(), [], office_method

            fallback_bytes = _convert_xlsx_bytes_to_xls_fallback(xlsx_bytes)
            warnings = [f".xls 변환기 사용에 실패해 서식이 단순화된 파일로 저장했습니다. {note}".strip()]
            return fallback_bytes, warnings, "xlwt_fallback"

    fallback_bytes = _convert_xlsx_bytes_to_xls_fallback(xlsx_bytes)
    warnings = ["Windows Excel 또는 LibreOffice를 찾지 못해 서식이 단순화된 .xls 파일로 저장했습니다."]
    return fallback_bytes, warnings, "xlwt_fallback"


def find_office_converter() -> str | None:
    candidates = [
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def _preferred_xls_conversion_method() -> str | None:
    if platform.system() == "Windows" and _is_excel_com_available():
        return "excel_com"
    if find_office_converter():
        return "libreoffice"
    return None


def _is_excel_com_available() -> bool:
    try:
        import pythoncom  # noqa: F401
        import win32com.client  # noqa: F401

        return True
    except Exception:
        return False


def _convert_xlsx_to_xls_with_office_method(method: str, input_path: Path, out_dir: Path) -> Tuple[bool, str]:
    if method == "excel_com":
        return _convert_xlsx_to_xls_with_excel_com(input_path, out_dir)
    if method == "libreoffice":
        converter = find_office_converter()
        if converter:
            return _convert_xlsx_to_xls_with_office(converter, input_path, out_dir)
    return False, "지원하지 않는 .xls 변환 방식입니다."


def _convert_xlsx_to_xls_with_office(lo_cmd: str, input_path: Path, out_dir: Path) -> Tuple[bool, str]:
    try:
        command = [
            lo_cmd,
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--convert-to",
            "xls:MS Excel 97",
            "--outdir",
            str(out_dir),
            str(input_path),
        ]
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            return False, completed.stderr.strip()[:500]
        return True, completed.stdout.strip()[:500] or "LibreOffice 변환 성공"
    except Exception as exc:
        return False, str(exc)


def _convert_xlsx_to_xls_with_excel_com(input_path: Path, out_dir: Path) -> Tuple[bool, str]:
    workbook = None
    excel = None
    try:
        import pythoncom
        from win32com.client import DispatchEx

        pythoncom.CoInitialize()
        excel = DispatchEx("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False

        workbook = excel.Workbooks.Open(str(input_path.resolve()))
        output_path = out_dir / f"{input_path.stem}.xls"
        workbook.SaveAs(str(output_path.resolve()), FileFormat=56)
        workbook.Close(SaveChanges=False)
        excel.Quit()
        pythoncom.CoUninitialize()
        return True, "Excel COM 변환 성공"
    except Exception as exc:
        try:
            if workbook is not None:
                workbook.Close(SaveChanges=False)
        except Exception:
            pass
        try:
            if excel is not None:
                excel.Quit()
        except Exception:
            pass
        try:
            import pythoncom

            pythoncom.CoUninitialize()
        except Exception:
            pass
        return False, str(exc)


def _convert_xlsx_bytes_to_xls_fallback(xlsx_bytes: bytes) -> bytes:
    workbook = openpyxl.load_workbook(filename=BytesIO(xlsx_bytes), data_only=False)
    sheet = workbook[workbook.sheetnames[0]]

    xls_workbook = xlwt.Workbook()
    xls_sheet = xls_workbook.add_sheet(sheet.title[:31] or "Sheet1")

    for row_index, row in enumerate(sheet.iter_rows(values_only=True)):
        for column_index, value in enumerate(row):
            if value is None:
                continue
            xls_sheet.write(row_index, column_index, value)

    buffer = BytesIO()
    xls_workbook.save(buffer)
    return buffer.getvalue()
