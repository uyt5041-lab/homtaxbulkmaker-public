import os
import platform
import sys
from pathlib import Path
from typing import Mapping, Optional


_MODULE_ROOT = Path(__file__).resolve().parent.parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", _MODULE_ROOT))


def _resolve_packaged_app_home(
    *,
    env: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
    system_name: Optional[str] = None,
) -> Path:
    env = env or os.environ
    home = home or Path.home()
    system_name = system_name or platform.system()

    if system_name == "Windows":
        base_dir = env.get("LOCALAPPDATA") or env.get("APPDATA")
        if base_dir:
            return Path(base_dir) / "HometaxBulkMaker"
        return home / "AppData" / "Local" / "HometaxBulkMaker"

    if system_name == "Darwin":
        return home / "Library" / "Application Support" / "HometaxBulkMaker"

    xdg_data_home = env.get("XDG_DATA_HOME")
    if xdg_data_home:
        return Path(xdg_data_home) / "HometaxBulkMaker"
    return home / ".local" / "share" / "HometaxBulkMaker"


def _resolve_app_home(module_root: Path, *, frozen: bool) -> Path:
    if frozen:
        return _resolve_packaged_app_home()
    return module_root


APP_HOME = _resolve_app_home(_MODULE_ROOT, frozen=getattr(sys, "frozen", False))

ROOT_DIR = APP_HOME
DATA_DIR = APP_HOME / "data"
RAW_UPLOAD_DIR = DATA_DIR / "raw_upload"
GENERATED_DIR = DATA_DIR / "generated"
CONVERTED_DIR = DATA_DIR / "converted"
DB_PATH = DATA_DIR / "app.db"
RESOURCE_DIR = BUNDLE_DIR / "resources"
TEMPLATE_DIR = RESOURCE_DIR / "templates"

EXPECTED_DOWNLOAD_COLUMNS = [
    "written_date",
    "approval_no",
    "issue_date",
    "transmit_date",
    "supplier_biz_no",
    "supplier_branch_no",
    "supplier_company_name",
    "supplier_ceo_name",
    "supplier_address",
    "buyer_biz_no",
    "buyer_branch_no",
    "buyer_company_name",
    "buyer_ceo_name",
    "buyer_address",
    "total_amount",
    "supply_amount",
    "invoice_category",
    "invoice_type",
    "issue_type",
    "remark",
    "receipt_claim_type",
    "supplier_email",
    "buyer_email1",
    "buyer_email2",
    "trustee_biz_no",
    "trustee_company_name",
]

EXPORT_COLUMNS = [
    "작성일자",
    "발급일자",
    "공급받는자사업자등록번호",
    "공급받는자 종사업장번호",
    "상호",
    "대표자명",
    "주소",
    "공급받는자 이메일1",
    "공급받는자 이메일2",
    "전자세금계산서종류",
    "영수/청구 구분",
    "공급가액",
    "세액",
    "합계금액",
    "대표 품목",
    "비고",
]

EXPORT_TEMPLATES = {
    "standard": {
        "label": "일반",
        "min_rows": 1,
        "max_rows": 100,
        "recommended_rows": 50,
        "path": TEMPLATE_DIR / "hometax_invoice_upload_template_standard.xlsx",
    },
    "bulk": {
        "label": "일반(대량)",
        "min_rows": 101,
        "max_rows": 1000,
        "recommended_rows": 1000,
        "path": TEMPLATE_DIR / "hometax_invoice_upload_template_bulk.xlsx",
    },
}
