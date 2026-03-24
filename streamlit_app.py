from datetime import date
import base64
from io import BytesIO
from pathlib import Path
import zipfile

import streamlit as st
import streamlit.components.v1 as components

from app.config import EXPORT_TEMPLATES
from app.db import get_connection, init_db
from app.services.client_service import (
    add_client_favorite,
    is_client_favorite,
    remove_client_favorite,
    search_clients,
    upsert_manual_client,
)
from app.services.dashboard_service import (
    delete_export_files,
    get_dashboard_counts,
    list_export_files,
    list_favorite_clients,
    list_favorite_clients_by_total_amount,
    list_manual_favorite_clients,
    list_source_files,
    list_tax_invoice_rows,
)
from app.services.issue_service import (
    clone_issue_requests_from_exports,
    create_issue_request,
    delete_issue_request,
    list_issue_requests,
    update_issue_request,
)
from app.utils import normalize_biz_no, parse_int_value


st.set_page_config(page_title="Hometax Bulk Maker", layout="wide")
init_db()


def _pd():
    import pandas as pd

    return pd


def _export_issue_requests(*args, **kwargs):
    from app.exporters.hometax_upload import export_issue_requests

    return export_issue_requests(*args, **kwargs)


def _import_hometax_file(*args, **kwargs):
    from app.services.import_service import import_hometax_file

    return import_hometax_file(*args, **kwargs)


def _hometax_parse_error():
    from app.parsers.hometax import HometaxParseError

    return HometaxParseError


def _client_label(client) -> str:
    company_name = client["company_name"] or "(상호없음)"
    biz_no = client["biz_no"] or ""
    ceo_name = client["ceo_name"] or "(대표자없음)"
    return f"{company_name} - {biz_no} - {ceo_name}"


def _source_file_status_label(status: str) -> str:
    return {
        "parsed": "등록완료",
        "uploaded": "업로드됨",
        "failed": "실패",
    }.get(status, status or "")


def _trigger_auto_download(file_name: str, file_bytes: bytes, mime: str) -> None:
    payload = base64.b64encode(file_bytes).decode("ascii")
    safe_name = file_name.replace('"', "").replace("\n", "").replace("\r", "")
    components.html(
        f"""
        <script>
        (function () {{
            const rootWindow = window.parent || window;
            const doc = rootWindow.document;

            function decodeBase64ToUint8Array(b64) {{
                const binary = rootWindow.atob(b64);
                const bytes = new Uint8Array(binary.length);
                for (let i = 0; i < binary.length; i += 1) {{
                    bytes[i] = binary.charCodeAt(i);
                }}
                return bytes;
            }}

            function triggerDownload() {{
                try {{
                    const bytes = decodeBase64ToUint8Array("{payload}");
                    const blob = new Blob([bytes], {{ type: "{mime}" }});
                    const blobUrl = rootWindow.URL.createObjectURL(blob);
                    const link = doc.createElement("a");
                    link.href = blobUrl;
                    link.download = "{safe_name}";
                    link.style.display = "none";
                    doc.body.appendChild(link);
                    link.click();
                    rootWindow.setTimeout(function () {{
                        link.remove();
                        rootWindow.URL.revokeObjectURL(blobUrl);
                    }}, 1500);
                    return true;
                }} catch (error) {{
                    return false;
                }}
            }}

            const done = triggerDownload();
            if (!done) {{
                const fallback = doc.createElement("a");
                fallback.href = "data:{mime};base64,{payload}";
                fallback.download = "{safe_name}";
                fallback.style.display = "none";
                doc.body.appendChild(fallback);
                fallback.click();
                fallback.remove();
            }}
        }})();
        </script>
        """,
        height=0,
    )


def _export_status_label(status: str) -> str:
    return {
        "generated": "생성완료",
    }.get(status, status or "")


def _safe_session_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _amount_input_text(label: str, key: str) -> tuple[str, int]:
    raw_value = st.text_input(label, key=key, placeholder="예: 400000")
    parsed_value = parse_int_value(raw_value)
    return raw_value, parsed_value or 0


def _manual_issue_form_defaults() -> dict[str, object]:
    return {
        "manual_biz_no": "",
        "manual_company_name": "",
        "manual_ceo_name": "",
        "manual_address": "",
        "manual_email1": "",
        "manual_email2": "",
        "manual_issue_date": date.today(),
        "manual_supply_amount_input": "",
        "manual_receipt_claim_type": "영수",
        "manual_invoice_type": "05",
        "manual_item_name": "생화",
        "manual_remark": "",
    }


def _prime_manual_issue_form_defaults(force: bool = False) -> None:
    for key, value in _manual_issue_form_defaults().items():
        if force or key not in st.session_state:
            st.session_state[key] = value


def _request_manual_issue_form_reset() -> None:
    st.session_state.manual_form_reset_pending = True


def _set_section3_notice(level: str, message: str) -> None:
    st.session_state.section3_notice = {"level": level, "message": message}


def _render_section3_notice() -> None:
    notice = st.session_state.get("section3_notice")
    if not notice:
        return
    message = notice.get("message", "")
    level = notice.get("level", "info")
    if level == "error":
        st.error(message)
    elif level == "success":
        st.success(message)
    else:
        st.info(message)


def _format_confirm_date_label(rows) -> str:
    issue_dates = sorted({row["issue_date"] for row in rows if row["issue_date"]})
    if len(issue_dates) == 1:
        return date.fromisoformat(issue_dates[0]).strftime("%y년 %m월 %d일")
    return "여러 날짜(혼합)"


def _build_generate_confirm_message(rows) -> str:
    if not rows:
        return "생성할 발행 요청이 없습니다."

    first_company = rows[0]["company_name"] or "(상호없음)"
    if len(rows) == 1:
        client_summary = first_company
    else:
        client_summary = f"{first_company} 외 {len(rows) - 1}건"
    return (
        f"{client_summary}. 날짜 {_format_confirm_date_label(rows)}. "
        f"이대로 생성하시겠습니까?"
    )


def _template_label_from_file_name(file_name: str) -> str:
    normalized = (file_name or "").lower()
    if "_bulk_" in normalized:
        return "일반(대량)"
    if "_standard_" in normalized:
        return "일반"
    return "알 수 없음"


def _conversion_method_label(method: str) -> str:
    return {
        "excel_com": "Windows Excel 97-2003",
        "libreoffice": "LibreOffice",
        "xlwt_fallback": "단순 변환(xlwt)",
        "": "알 수 없음",
        None: "알 수 없음",
    }.get(method, method)


def _render_export_history_section(connection) -> None:
    section6_box = st.container(border=True)
    with section6_box:
        st.markdown('<div id="section-6"></div>', unsafe_allow_html=True)
        st.subheader("생성 히스토리 보기")
        export_rows = list_export_files(connection, limit=100)
        if export_rows:
            export_df = _pd().DataFrame(
                [
                    {
                        "선택": False,
                        "생성시각": row["created_at"],
                        "파일명": row["file_name"],
                        "형식": _template_label_from_file_name(row["file_name"]),
                        "변환": _conversion_method_label(row["conversion_method"]),
                        "건수": row["row_count"],
                        "공급가액합계": row["supply_amount_sum"],
                        "합계금액": row["total_amount_sum"],
                        "상태": _export_status_label(row["status"]),
                        "export_id": row["id"],
                        "stored_path": row["stored_path"],
                    }
                    for row in export_rows
                ]
            )
            edited_export_df = st.data_editor(
                export_df,
                hide_index=True,
                use_container_width=True,
                key="export_history_editor",
                column_config={
                    "export_id": None,
                    "stored_path": None,
                },
                disabled=[
                    "생성시각",
                    "파일명",
                    "형식",
                    "변환",
                    "건수",
                    "공급가액합계",
                    "합계금액",
                    "상태",
                    "export_id",
                    "stored_path",
                ],
            )
            selected_exports = edited_export_df[edited_export_df["선택"] == True].to_dict("records")

            action_col1, action_col2, action_col3 = st.columns(3)
            if action_col1.button("선택 파일 다운로드", key="download_selected_export_file", width="stretch"):
                if not selected_exports:
                    st.error("다운로드할 생성 파일을 테이블에서 선택해 주세요.")
                elif len(selected_exports) == 1:
                    selected_export = selected_exports[0]
                    file_path = Path(selected_export["stored_path"])
                    if not file_path.exists():
                        st.error(f"파일이 존재하지 않습니다: {selected_export['파일명']}")
                    else:
                        _trigger_auto_download(
                            file_name=selected_export["파일명"],
                            file_bytes=file_path.read_bytes(),
                            mime="application/vnd.ms-excel",
                        )
                        st.success("선택한 생성 파일의 다운로드를 시작했습니다.")
                else:
                    zip_buffer = BytesIO()
                    existing_count = 0
                    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                        for selected_export in selected_exports:
                            file_path = Path(selected_export["stored_path"])
                            if not file_path.exists():
                                continue
                            zip_file.writestr(selected_export["파일명"], file_path.read_bytes())
                            existing_count += 1
                    if existing_count == 0:
                        st.error("선택한 파일이 모두 존재하지 않아 다운로드할 수 없습니다.")
                    else:
                        _trigger_auto_download(
                            file_name="hometax_export_history_selected.zip",
                            file_bytes=zip_buffer.getvalue(),
                            mime="application/zip",
                        )
                        st.success(f"{existing_count}개 파일을 ZIP으로 다운로드했습니다.")

            if action_col2.button("선택 히스토리 삭제", key="delete_selected_export_file", width="stretch"):
                if not selected_exports:
                    st.error("삭제할 생성 히스토리를 테이블에서 선택해 주세요.")
                else:
                    selected_export_ids = [row["export_id"] for row in selected_exports]
                    for selected_export in selected_exports:
                        file_path = Path(selected_export["stored_path"])
                        if file_path.exists():
                            file_path.unlink()
                    deleted_count = delete_export_files(connection, selected_export_ids)
                    connection.commit()
                    st.success(f"{deleted_count}건 생성 히스토리를 삭제했습니다.")
                    st.rerun()

            if action_col3.button("선택 히스토리 불러오기", key="restore_selected_export_file", width="stretch"):
                if not selected_exports:
                    st.error("불러올 생성 히스토리를 테이블에서 선택해 주세요.")
                else:
                    restored_count = clone_issue_requests_from_exports(
                        connection,
                        [row["export_id"] for row in selected_exports],
                    )
                    connection.commit()
                    st.session_state.pending_generate_confirm = False
                    if restored_count == 0:
                        st.warning("선택한 생성 히스토리에서 불러올 발행 요청이 없습니다.")
                    else:
                        st.success(f"{restored_count}건을 생성 대기로 불러왔습니다.")
                        st.rerun()
        else:
            st.info("아직 생성된 엑셀 히스토리가 없습니다.")


def _on_client_selected() -> None:
    if st.session_state.get("manual_add_mode"):
        st.session_state.manual_add_mode = False


def _start_issue_edit(issue_id: str, issue_date: str, supply_amount: int) -> None:
    edit_mode_key = f"issue_edit_mode_{issue_id}"
    edit_date_key = f"issue_edit_date_{issue_id}"
    edit_amount_key = f"issue_edit_amount_{issue_id}"
    st.session_state[edit_mode_key] = True
    st.session_state[edit_date_key] = date.fromisoformat(issue_date) if issue_date else date.today()
    st.session_state[edit_amount_key] = int(supply_amount or 0)


def _cancel_issue_edit(issue_id: str, issue_date: str, supply_amount: int) -> None:
    edit_mode_key = f"issue_edit_mode_{issue_id}"
    edit_date_key = f"issue_edit_date_{issue_id}"
    edit_amount_key = f"issue_edit_amount_{issue_id}"
    st.session_state[edit_mode_key] = False
    st.session_state[edit_date_key] = date.fromisoformat(issue_date) if issue_date else date.today()
    st.session_state[edit_amount_key] = int(supply_amount or 0)


def _enable_window_drop_overlay() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stFileUploaderDropzone"] {
            border: 2px dashed #9ca3af !important;
            border-radius: 12px !important;
        }

        body.hometax-drag-active [data-testid="stFileUploaderDropzone"] {
            position: fixed !important;
            inset: 12px !important;
            z-index: 9999 !important;
            background: rgba(15, 23, 42, 0.96) !important;
            border: 3px dashed #93c5fd !important;
            border-radius: 18px !important;
        }

        body.hometax-drag-active [data-testid="stFileUploaderDropzone"]::after {
            content: "이 창 전체에 파일을 드래그 앤 드롭하세요";
            position: absolute;
            inset: 0;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #f8fafc;
            font-size: 28px;
            font-weight: 700;
            letter-spacing: 0.01em;
            text-align: center;
            padding: 24px;
            pointer-events: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    components.html(
        """
        <script>
        (function () {
            if (window.parent.__hometaxDragOverlayInitialized) return;
            window.parent.__hometaxDragOverlayInitialized = true;
            const rootWindow = window.parent;
            const doc = rootWindow.document;
            let counter = 0;

            function hasFiles(event) {
                if (!event.dataTransfer) return false;
                return Array.from(event.dataTransfer.types || []).includes("Files");
            }

            function getDropzone() {
                return doc.querySelector('[data-testid="stFileUploaderDropzone"]');
            }

            function isInsideDropzone(target, dropzone) {
                if (!target || !dropzone) return false;
                return target === dropzone || dropzone.contains(target);
            }

            function tryForwardDrop(event, dropzone) {
                if (!dropzone || !event.dataTransfer) return false;
                try {
                    const forwardedEvent = new DragEvent("drop", {
                        bubbles: true,
                        cancelable: true,
                        dataTransfer: event.dataTransfer,
                    });
                    return dropzone.dispatchEvent(forwardedEvent);
                } catch (error) {
                    try {
                        const input = dropzone.querySelector('input[type="file"]');
                        if (!input || typeof DataTransfer === "undefined") return false;
                        const dataTransfer = new DataTransfer();
                        for (const file of event.dataTransfer.files) {
                            dataTransfer.items.add(file);
                        }
                        input.files = dataTransfer.files;
                        input.dispatchEvent(new Event("change", { bubbles: true }));
                        return true;
                    } catch (fallbackError) {
                        return false;
                    }
                }
            }

            rootWindow.addEventListener("dragover", function (event) {
                if (!hasFiles(event)) return;
                // Keep browser from navigating to dropped file.
                event.preventDefault();
            });

            rootWindow.addEventListener("dragenter", function (event) {
                if (!hasFiles(event)) return;
                counter += 1;
                doc.body.classList.add("hometax-drag-active");
            });

            rootWindow.addEventListener("dragleave", function (event) {
                if (!hasFiles(event)) return;
                counter = Math.max(0, counter - 1);
                if (counter === 0) {
                    doc.body.classList.remove("hometax-drag-active");
                }
            });

            rootWindow.addEventListener("drop", function (event) {
                if (hasFiles(event)) {
                    const dropzone = getDropzone();
                    const droppedOnUploader = isInsideDropzone(event.target, dropzone);
                    if (!droppedOnUploader) {
                        event.preventDefault();
                        event.stopPropagation();
                        tryForwardDrop(event, dropzone);
                    }
                }
                counter = 0;
                doc.body.classList.remove("hometax-drag-active");
            }, true);
        })();
        </script>
        """,
        height=0,
    )


def _apply_section_border_colors() -> None:
    components.html(
        """
        <script>
        (function () {
            if (window.parent.__hometaxSectionBorderInitialized) return;
            window.parent.__hometaxSectionBorderInitialized = true;
            const doc = window.parent.document;
            const sectionColors = [
                { id: "section-1", titlePrefix: "1. 홈텍스 엑셀파일 업로드", color: "#3b82f6" },
                { id: "section-2", titlePrefix: "등록 현황 보기", color: "#10b981" },
                { id: "section-3", titlePrefix: "2. 거래처 검색 또는 추가하기", color: "#8b5cf6" },
                { id: "section-4", titlePrefix: "즐겨찾기 거래처", color: "#f59e0b" },
                { id: "section-5", titlePrefix: "원본 계산서 보기", color: "#ef4444" },
                { id: "section-6", titlePrefix: "생성 히스토리 보기", color: "#06b6d4" },
            ];

            function normalizeText(value) {
                return (value || "").replace(/\\s+/g, " ").trim();
            }

            function findBoxFromMarker(id) {
                const marker = doc.getElementById(id);
                if (!marker) return null;
                return (
                    marker.closest('div[data-testid="stVerticalBlockBorderWrapper"]') ||
                    marker.closest('div[data-testid="stVerticalBlock"]') ||
                    marker.closest('div[data-testid="stElementContainer"]')
                );
            }

            function findBoxFromTitle(prefix) {
                const headers = doc.querySelectorAll("h1,h2,h3,h4,[data-testid='stMarkdownContainer']");
                for (const node of headers) {
                    const text = normalizeText(node.textContent);
                    if (!text || !text.startsWith(prefix)) continue;
                    const box = (
                        node.closest('div[data-testid="stVerticalBlockBorderWrapper"]') ||
                        node.closest('div[data-testid="stVerticalBlock"]') ||
                        node.closest('div[data-testid="stElementContainer"]')
                    );
                    if (box) return box;
                }
                return null;
            }

            function applyBorder(box, color) {
                if (!box) return;
                box.style.borderColor = color;
                box.style.borderStyle = "solid";
                box.style.borderWidth = "2px";
                box.style.borderRadius = "12px";
                box.style.boxShadow = "0 0 0 1px " + color + "22";
                box.style.outline = "1px solid " + color + "33";
            }

            function paintBorders() {
                for (const item of sectionColors) {
                    const box = findBoxFromMarker(item.id) || findBoxFromTitle(item.titlePrefix);
                    applyBorder(box, item.color);
                }
            }

            paintBorders();
            setTimeout(paintBorders, 200);
            setTimeout(paintBorders, 800);
            setTimeout(paintBorders, 1500);

            const observer = new MutationObserver(function () {
                paintBorders();
            });
            observer.observe(doc.body, { childList: true, subtree: true });
        })();
        </script>
        """,
        height=0,
    )


def _apply_button_styles() -> None:
    st.markdown(
        """
        <style>
        div.stButton > button {
            background: #2563eb !important;
            color: #ffffff !important;
            border: 1px solid #1d4ed8 !important;
            border-radius: 10px !important;
            font-weight: 700 !important;
            box-shadow: 0 1px 2px rgba(37, 99, 235, 0.25);
        }

        div.stButton > button:hover {
            background: #1d4ed8 !important;
            border-color: #1e40af !important;
        }

        div.stButton > button:focus-visible {
            outline: 2px solid #93c5fd !important;
            outline-offset: 2px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    components.html(
        """
        <script>
        (function () {
            if (window.parent.__hometaxButtonColorInitialized) return;
            window.parent.__hometaxButtonColorInitialized = true;
            const doc = window.parent.document;

            function paintDeleteButtons() {
                const buttons = doc.querySelectorAll("div.stButton > button");
                buttons.forEach((button) => {
                    const label = (button.innerText || "").trim();
                    if (label === "삭제") {
                        button.style.background = "#ef4444";
                        button.style.borderColor = "#dc2626";
                        button.style.color = "#ffffff";
                    }
                });
            }

            paintDeleteButtons();
            setTimeout(paintDeleteButtons, 200);
            setTimeout(paintDeleteButtons, 800);

            const observer = new MutationObserver(function () {
                paintDeleteButtons();
            });
            observer.observe(doc.body, { childList: true, subtree: true });
        })();
        </script>
        """,
        height=0,
    )


st.title("Hometax Bulk Maker MVP")
st.caption("업로드, 거래처 검색, 발행 요청, 벌크 정규 엑셀 다운로드를 한 화면에서 처리합니다.")

st.markdown(
    """
    <style>
    /* Add colored borders to specific containers using :has() */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-1) {
        border-color: #3b82f6 !important; /* Blue */
        border-width: 2px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-2) {
        border-color: #10b981 !important; /* Emerald */
        border-width: 2px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-3) {
        border-color: #8b5cf6 !important; /* Violet */
        border-width: 2px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-4) {
        border-color: #f59e0b !important; /* Amber */
        border-width: 2px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-5) {
        border-color: #ef4444 !important; /* Red */
        border-width: 2px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-6) {
        border-color: #06b6d4 !important; /* Cyan */
        border-width: 2px !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
_apply_section_border_colors()
_apply_button_styles()

if "upload_summaries" not in st.session_state:
    st.session_state.upload_summaries = []
if "latest_export" not in st.session_state:
    st.session_state.latest_export = None
if "manual_add_mode" not in st.session_state:
    st.session_state.manual_add_mode = False
if "selected_client_index" not in st.session_state:
    st.session_state.selected_client_index = 0
else:
    st.session_state.selected_client_index = _safe_session_int(st.session_state.selected_client_index, 0)
if "selected_client_id" not in st.session_state:
    st.session_state.selected_client_id = None
if "section3_notice" not in st.session_state:
    st.session_state.section3_notice = None
if "pending_generate_confirm" not in st.session_state:
    st.session_state.pending_generate_confirm = False
if "batch_issue_date" not in st.session_state:
    st.session_state.batch_issue_date = date.today()
if st.session_state.pop("manual_form_reset_pending", False):
    _prime_manual_issue_form_defaults(force=True)
else:
    _prime_manual_issue_form_defaults()

upload_box = st.container(border=True)
with upload_box:
    st.markdown('<div id="section-1"></div>', unsafe_allow_html=True)
    st.subheader("1. 홈텍스 엑셀파일 업로드 - 거래처/거래기록 등록하기")
    _enable_window_drop_overlay()
    uploaded_files = st.file_uploader(
        "이 창에 파일을 드래그 앤 드롭하거나 클릭해서 선택하세요",
        type=["xlsx", "xls"],
        accept_multiple_files=True,
    )
    if st.button("거래처/거래기록 등록하기", width="stretch"):
        if not uploaded_files:
            st.error("등록할 엑셀 파일을 하나 이상 선택해 주세요.")
        else:
            batch_summaries = []
            has_error = False
            for uploaded_file in uploaded_files:
                try:
                    summary = _import_hometax_file(uploaded_file.name, uploaded_file.getvalue())
                    batch_summaries.append(
                        {
                            "file_name": uploaded_file.name,
                            **summary,
                        }
                    )
                except _hometax_parse_error() as exc:
                    has_error = True
                    st.error(f"{uploaded_file.name}: {exc}")

            if batch_summaries:
                st.session_state.upload_summaries = batch_summaries
                duplicate_count = sum(1 for summary in batch_summaries if summary["duplicate"])
                imported_count = len(batch_summaries) - duplicate_count
                if imported_count:
                    st.success(f"{imported_count}개 파일 등록과 거래처 반영이 완료되었습니다.")
                if duplicate_count:
                    st.warning(f"{duplicate_count}개 파일은 이미 등록된 파일이라 기존 이력을 재사용했습니다.")
            elif has_error:
                st.session_state.upload_summaries = []

    if st.session_state.upload_summaries:
        st.markdown("**이번 등록 결과**")
        summary_df = _pd().DataFrame(
            [
                {
                    "파일명": summary["file_name"],
                    "중복": "예" if summary.get("duplicate") else "아니오",
                    "원본 행 수": summary.get("row_count", 0),
                    "신규 거래처": summary.get("new_clients", 0),
                    "업데이트 거래처": summary.get("updated_clients", 0),
                    "변경 의심": summary.get("changed_clients", 0),
                    "상태": summary.get("status", "parsed"),
                }
                for summary in st.session_state.upload_summaries
            ]
        )
        st.dataframe(summary_df, width="stretch", hide_index=True)
        for summary in st.session_state.upload_summaries:
            if summary.get("warnings"):
                st.success(f"{summary['file_name']}: 성공했습니다.")

    with get_connection() as dashboard_connection:
        
        # --- Section 2: 누적 등록 현황 ---
        section2_box = st.container(border=True)
        with section2_box:
            st.markdown('<div id="section-2"></div>', unsafe_allow_html=True)
            st.subheader("등록 현황 보기")
            counts = get_dashboard_counts(dashboard_connection)
            metrics = st.columns(4)
            metrics[0].metric("등록 파일", counts["source_files"])
            metrics[1].metric("원본 계산서 행", counts["raw_rows"])
            metrics[2].metric("거래처 DB", counts["clients"])
            metrics[3].metric("발행 대기", counts["draft_issues"])

            source_files = list_source_files(dashboard_connection)
            if source_files:
                source_df = _pd().DataFrame(
                    [
                        {
                            "업로드시각": row["uploaded_at"],
                            "파일명": row["original_name"],
                            "상태": _source_file_status_label(row["status"]),
                            "행수": row["row_count"],
                            "비고": row["note"] or "",
                        }
                        for row in source_files
                    ]
                )
                st.dataframe(source_df, width="stretch", hide_index=True)
            else:
                st.info("아직 등록된 파일이 없습니다.")

        # --- Section 3: 거래처 & 발행 생성 ---
        section3_box = st.container(border=True)
        with section3_box:
            st.markdown('<div id="section-3"></div>', unsafe_allow_html=True)
            _render_section3_notice()
            st.session_state.section3_notice = None
            left_col, middle_col, right_col = st.columns([1.2, 1, 1.2], gap="large")
            with left_col:
                st.subheader("2. 거래처 검색 또는 추가하기")
                if st.button("신규거래처 추가", width="stretch"):
                    st.session_state.manual_add_mode = True

                search_query = st.text_input("상호명, 사업자번호 또는 대표자명")
                clients = search_clients(dashboard_connection, search_query)
                if clients:
                    st.session_state.selected_client_index = _safe_session_int(
                        st.session_state.selected_client_index,
                        0,
                    )
                    if st.session_state.selected_client_index >= len(clients):
                        st.session_state.selected_client_index = 0
                    selected_index = st.selectbox(
                        "거래처 선택",
                        range(len(clients)),
                        format_func=lambda index: _client_label(clients[index]),
                        key="selected_client_index",
                        on_change=_on_client_selected,
                    )
                    selected_client = clients[selected_index]
                    if (
                        st.session_state.manual_add_mode
                        and st.session_state.selected_client_id is not None
                        and st.session_state.selected_client_id != selected_client["id"]
                    ):
                        st.session_state.manual_add_mode = False
                    st.session_state.selected_client_id = selected_client["id"]
                    st.write("선택 거래처")
                    st.dataframe(
                        _pd().DataFrame(
                            [
                                {
                                    "상호": selected_client["company_name"],
                                    "사업자번호": selected_client["biz_no"],
                                    "대표자명": selected_client["ceo_name"],
                                    "주소": selected_client["address"],
                                    "이메일1": selected_client["email1"],
                                    "이메일2": selected_client["email2"],
                                    "최근거래일": selected_client["last_used_date"],
                                }
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )
                    favorite_registered = is_client_favorite(dashboard_connection, selected_client["id"])
                    favorite_button_label = "★ 즐겨찾기 해제" if favorite_registered else "☆ 즐겨찾기 등록"
                    favorite_button_spacer, favorite_button_col = st.columns([5, 2])
                    if favorite_button_col.button(
                        favorite_button_label,
                        key=f"favorite_toggle_{selected_client['id']}",
                    ):
                        if favorite_registered:
                            remove_client_favorite(dashboard_connection, selected_client["id"])
                            dashboard_connection.commit()
                            st.success("즐겨찾기를 해제했습니다.")
                        else:
                            add_client_favorite(dashboard_connection, selected_client["id"])
                            dashboard_connection.commit()
                            st.success("즐겨찾기에 등록했습니다.")
                        st.rerun()
                else:
                    selected_client = None
                    st.session_state.selected_client_index = 0
                    st.session_state.selected_client_id = None
                    st.info("검색 결과가 없습니다.")

                if st.session_state.manual_add_mode:
                    st.info("발행요청 작성에서 거래처 필수정보를 입력하면 신규 거래처를 추가할 수 있습니다.")

            with middle_col:
                st.subheader("3. 발행 요청 작성하기")
                if st.session_state.manual_add_mode:
                    st.text_input("거래처명", value="신규 거래처 정보 입력란", disabled=True)
                elif selected_client:
                    st.text_input(
                        "거래처명",
                        value=_client_label(selected_client),
                        disabled=True,
                    )

                if st.session_state.manual_add_mode:
                    with st.form("manual_issue_request_form", clear_on_submit=False):
                        st.markdown("**거래처 필수 입력(익스포트 기준)**")
                        biz_no = st.text_input("사업자번호*", placeholder="숫자 10자리", key="manual_biz_no")
                        company_name = st.text_input("상호*", key="manual_company_name")
                        ceo_name = st.text_input("대표자명*", key="manual_ceo_name")
                        address = st.text_input("주소", key="manual_address")
                        email1 = st.text_input("이메일1", key="manual_email1")
                        email2 = st.text_input("이메일2", key="manual_email2")

                        st.markdown("**발행 정보**")
                        issue_date = st.date_input("발행일자", value=date.today(), key="manual_issue_date")
                        _, supply_amount = _amount_input_text(
                            "공급가액*",
                            key="manual_supply_amount_input",
                        )
                        total_amount = int(supply_amount)
                        st.write(f"합계금액(면세): `{total_amount:,}`")
                        receipt_claim_type = st.selectbox(
                            "영수/청구 구분",
                            ["영수", "청구"],
                            key="manual_receipt_claim_type",
                        )
                        invoice_type = st.selectbox("계산서 종류", ["05"], key="manual_invoice_type")
                        item_name = st.text_input("대표 품목*", value="생화", key="manual_item_name")
                        remark = st.text_area("비고", key="manual_remark")
                        submitted = st.form_submit_button("저장", width="stretch")
                        if submitted:
                            normalized_biz_no = normalize_biz_no(biz_no)
                            missing_fields = []
                            if not normalized_biz_no:
                                missing_fields.append("사업자번호(10자리)")
                            if not company_name.strip():
                                missing_fields.append("상호")
                            if not ceo_name.strip():
                                missing_fields.append("대표자명")
                            if supply_amount <= 0:
                                missing_fields.append("공급가액(0 초과)")
                            if not item_name.strip():
                                missing_fields.append("대표 품목")

                            if missing_fields:
                                _set_section3_notice(
                                    "error",
                                    "필수 입력값을 확인해 주세요: " + ", ".join(missing_fields),
                                )
                                st.rerun()
                            else:
                                try:
                                    client = upsert_manual_client(
                                        connection=dashboard_connection,
                                        biz_no=biz_no,
                                        branch_no="",
                                        company_name=company_name,
                                        ceo_name=ceo_name,
                                        address=address,
                                        email1=email1,
                                        email2=email2,
                                    )
                                    create_issue_request(
                                        connection=dashboard_connection,
                                        client_id=client["id"],
                                        issue_date=issue_date.isoformat(),
                                        invoice_type=invoice_type,
                                        receipt_claim_type=receipt_claim_type,
                                        supply_amount=int(supply_amount),
                                        item_name=item_name,
                                        remark=remark,
                                    )
                                    dashboard_connection.commit()
                                    st.session_state.pending_generate_confirm = False
                                    _request_manual_issue_form_reset()
                                    st.session_state.manual_add_mode = False
                                    _set_section3_notice("success", "신규 거래처 추가와 발행 요청 저장이 완료되었습니다.")
                                    st.rerun()
                                except ValueError as exc:
                                    _set_section3_notice("error", str(exc))
                                    st.rerun()
                elif selected_client:
                    with st.form("issue_request_form", clear_on_submit=True):
                        issue_date = st.date_input("발행일자", value=date.today())
                        _, supply_amount = _amount_input_text(
                            "공급가액*",
                            key="existing_supply_amount_input",
                        )
                        total_amount = int(supply_amount)
                        st.write(f"합계금액(면세): `{total_amount:,}`")
                        receipt_claim_type = st.selectbox("영수/청구 구분", ["영수", "청구"])
                        invoice_type = st.selectbox("계산서 종류", ["05"])
                        item_name = st.text_input("대표 품목*", value="생화")
                        remark = st.text_area("비고")
                        submitted = st.form_submit_button("저장", width="stretch")
                        if submitted:
                            if supply_amount <= 0 or not item_name.strip():
                                missing_fields = []
                                if supply_amount <= 0:
                                    missing_fields.append("공급가액(0 초과)")
                                if not item_name.strip():
                                    missing_fields.append("대표 품목")
                                _set_section3_notice(
                                    "error",
                                    "필수 입력값을 확인해 주세요: " + ", ".join(missing_fields),
                                )
                                st.rerun()
                            else:
                                create_issue_request(
                                    connection=dashboard_connection,
                                    client_id=selected_client["id"],
                                    issue_date=issue_date.isoformat(),
                                    invoice_type=invoice_type,
                                    receipt_claim_type=receipt_claim_type,
                                    supply_amount=int(supply_amount),
                                    item_name=item_name,
                                    remark=remark,
                                )
                                dashboard_connection.commit()
                                st.session_state.pending_generate_confirm = False
                                _set_section3_notice("success", "발행 요청이 draft 상태로 저장되었습니다.")
                                st.rerun()
                else:
                    st.info("왼쪽에서 거래처를 선택해 주세요.")

            with right_col:
                st.subheader("4. 생성 대기 및 다운로드")
                draft_requests = list_issue_requests(dashboard_connection, statuses=("draft", "error"))
                if draft_requests:
                    auto_selected_requests = sorted(draft_requests, key=lambda row: row["created_at"])
                    any_edit_in_progress = any(
                        st.session_state.get(f"issue_edit_mode_{row['id']}", False)
                        for row in auto_selected_requests
                    )
                    pending_supply_sum = sum(int(row["supply_amount"] or 0) for row in auto_selected_requests)
                    pending_total_sum = sum(int(row["total_amount"] or 0) for row in auto_selected_requests)
                    st.caption(f"대기 목록 {len(auto_selected_requests)}건이 등록 순서대로 자동 선택됩니다.")
                    with st.container(border=True):
                        st.markdown("**발행 예정 합계**")
                        sum_cols = st.columns(2)
                        sum_cols[0].metric("공급가액 합계", f"{pending_supply_sum:,}")
                        sum_cols[1].metric("합계금액", f"{pending_total_sum:,}")
                    export_mode = st.selectbox(
                        "익스포트 형식",
                        options=["auto", "standard", "bulk"],
                        format_func=lambda mode: {
                            "auto": "자동 선택",
                            "standard": (
                                f"{EXPORT_TEMPLATES['standard']['label']} "
                                f"({EXPORT_TEMPLATES['standard']['min_rows']}-{EXPORT_TEMPLATES['standard']['max_rows']}건, 권장 {EXPORT_TEMPLATES['standard']['recommended_rows']}건)"
                            ),
                            "bulk": (
                                f"{EXPORT_TEMPLATES['bulk']['label']} "
                                f"({EXPORT_TEMPLATES['bulk']['min_rows']}-{EXPORT_TEMPLATES['bulk']['max_rows']}건)"
                            ),
                        }[mode],
                    )
                    standard_range_text = (
                        f"{EXPORT_TEMPLATES['standard']['min_rows']}-{EXPORT_TEMPLATES['standard']['max_rows']}건"
                    )
                    bulk_range_text = (
                        f"{EXPORT_TEMPLATES['bulk']['min_rows']}-{EXPORT_TEMPLATES['bulk']['max_rows']}건"
                    )
                    st.caption(
                        f"자동 선택 기준: "
                        f"{standard_range_text}은 {EXPORT_TEMPLATES['standard']['label']}, "
                        f"{bulk_range_text}은 {EXPORT_TEMPLATES['bulk']['label']}입니다. "
                        f"{EXPORT_TEMPLATES['standard']['label']}은 한 번에 "
                        f"{EXPORT_TEMPLATES['standard']['recommended_rows']}건 처리 기준입니다."
                    )
                    batch_date_col, batch_action_col = st.columns([2, 1], gap="small")
                    batch_date_col.date_input(
                        "작성일자/일자1 일괄 변경",
                        key="batch_issue_date",
                    )
                    if batch_action_col.button("일괄 날짜 적용", key="apply_batch_issue_date", width="stretch"):
                        applied_date = st.session_state.batch_issue_date
                        for row in auto_selected_requests:
                            update_issue_request(
                                dashboard_connection,
                                row["id"],
                                applied_date.isoformat(),
                                int(row["supply_amount"] or 0),
                            )
                        dashboard_connection.commit()
                        st.session_state.pending_generate_confirm = False
                        st.success(
                            f"{len(auto_selected_requests)}건의 발행일자를 "
                            f"{applied_date.strftime('%Y/%m/%d')}로 변경했습니다."
                        )
                        st.rerun()

                    for idx, row in enumerate(auto_selected_requests, 1):
                        with st.container(border=True):
                            header_col, delete_col = st.columns([6, 1])
                            ceo_name = row["ceo_name"] or "(대표자없음)"
                            header_col.markdown(
                                f"**{idx}번 거래처** "
                                f"(상호: {row['company_name']} | 사업자번호: {row['biz_no']} | 대표자명: {ceo_name})"
                            )
                            if delete_col.button("삭제", key=f"delete_issue_{row['id']}", help="발행 요청 삭제"):
                                delete_issue_request(dashboard_connection, row["id"])
                                dashboard_connection.commit()
                                st.session_state.pending_generate_confirm = False
                                st.success("발행 요청을 삭제했습니다.")
                                st.rerun()

                            current_date = date.fromisoformat(row["issue_date"]) if row["issue_date"] else date.today()
                            current_amount = int(row["supply_amount"])
                            edit_mode_key = f"issue_edit_mode_{row['id']}"
                            edit_date_key = f"issue_edit_date_{row['id']}"
                            edit_amount_key = f"issue_edit_amount_{row['id']}"

                            if edit_mode_key not in st.session_state:
                                st.session_state[edit_mode_key] = False
                            if edit_date_key not in st.session_state:
                                st.session_state[edit_date_key] = current_date
                            if edit_amount_key not in st.session_state:
                                st.session_state[edit_amount_key] = current_amount

                            if not st.session_state[edit_mode_key]:
                                st.session_state[edit_date_key] = current_date
                                st.session_state[edit_amount_key] = current_amount
                                date_col, amount_col, action_col = st.columns([2, 2, 1], gap="large")
                                date_col.caption("발행일자")
                                date_col.markdown(f"**{current_date.strftime('%Y/%m/%d')}**")
                                amount_col.caption("공급가액")
                                amount_col.markdown(f"**{current_amount:,}**")
                                action_col.button(
                                    "✏",
                                    key=f"edit_start_{row['id']}",
                                    help="수정",
                                    on_click=_start_issue_edit,
                                    args=(row["id"], row["issue_date"], current_amount),
                                )
                            else:
                                input_col1, input_col2 = st.columns([1, 1], gap="large")
                                input_col1.date_input(
                                    "발행일자",
                                    value=st.session_state[edit_date_key],
                                    key=edit_date_key,
                                )
                                input_col2.number_input(
                                    "공급가액",
                                    min_value=0,
                                    step=100000,
                                    value=int(st.session_state[edit_amount_key]),
                                    key=edit_amount_key,
                                )
                                confirm_col, cancel_col, _ = st.columns([1, 1, 5], gap="small")
                                if confirm_col.button("✔", key=f"edit_confirm_{row['id']}", help="수정 확인"):
                                    new_date = st.session_state[edit_date_key]
                                    new_amount = int(st.session_state[edit_amount_key])
                                    if new_amount <= 0:
                                        st.error("공급가액은 0보다 커야 합니다.")
                                    else:
                                        update_issue_request(
                                            dashboard_connection,
                                            row["id"],
                                            new_date.isoformat(),
                                            new_amount,
                                        )
                                        dashboard_connection.commit()
                                        st.session_state.pending_generate_confirm = False
                                        st.session_state[edit_mode_key] = False
                                        st.success("발행 요청을 수정했습니다.")
                                        st.rerun()
                                cancel_col.button(
                                    "✕",
                                    key=f"edit_cancel_{row['id']}",
                                    help="수정 취소",
                                    on_click=_cancel_issue_edit,
                                    args=(row["id"], row["issue_date"], current_amount),
                                )

                            status_text = row["status"]
                            if row["error_message"]:
                                status_text = f"{status_text} / {row['error_message']}"
                            st.caption(f"상태: {status_text}")

                    if st.button("홈텍스 전자계산서(일반) 엑셀파일 생성", width="stretch"):
                        if any_edit_in_progress:
                            st.session_state.pending_generate_confirm = False
                            st.error("수정중입니다. 수정 완료 후 진행하세요.")
                        else:
                            st.session_state.pending_generate_confirm = True
                            st.rerun()

                    if st.session_state.pending_generate_confirm:
                        with st.container(border=True):
                            st.warning(_build_generate_confirm_message(auto_selected_requests))
                            confirm_col, cancel_col = st.columns(2, gap="small")
                            if confirm_col.button("예", key="confirm_generate_export", width="stretch"):
                                try:
                                    selected_issue_ids = [row["id"] for row in auto_selected_requests]
                                    export_result = _export_issue_requests(
                                        dashboard_connection,
                                        selected_issue_ids,
                                        requested_mode=export_mode,
                                    )
                                    st.session_state.pending_generate_confirm = False
                                    st.session_state.latest_export = export_result
                                    st.success(
                                        f"{export_result['template_label']} 형식 엑셀 생성이 완료되었습니다."
                                    )
                                    for warning in export_result["warnings"]:
                                        st.warning(warning)
                                    st.info(
                                        f"적용 템플릿: {export_result['template_label']} / "
                                        f"변환 엔진: {_conversion_method_label(export_result['conversion_method'])} / "
                                        f"제한: 최대 {export_result['max_rows']}건 / "
                                        f"권장 처리: {export_result['recommended_rows']}건"
                                    )
                                    _trigger_auto_download(
                                        file_name=export_result["file_name"],
                                        file_bytes=export_result["bytes"],
                                        mime="application/vnd.ms-excel",
                                    )
                                    st.caption("엑셀 파일 다운로드를 자동으로 시작했습니다.")
                                except ValueError as exc:
                                    st.session_state.pending_generate_confirm = False
                                    st.error(str(exc))
                            if cancel_col.button("아니오(수정하기)", key="cancel_generate_export", width="stretch"):
                                st.session_state.pending_generate_confirm = False
                                st.rerun()

                    if st.session_state.latest_export:
                        export_result = st.session_state.latest_export
                        st.caption(
                            f"최신 생성 파일: {export_result['file_name']} / "
                            f"변환 엔진: {_conversion_method_label(export_result['conversion_method'])} "
                            f"(자동 다운로드 처리됨)"
                        )
                else:
                    st.session_state.pending_generate_confirm = False
                    st.info("대기 중인 발행 요청이 없습니다.")

        _render_export_history_section(dashboard_connection)


        # --- Section 4: 즐겨찾기 거래처 ---
        section4_box = st.container(border=True)
        with section4_box:
            st.markdown('<div id="section-4"></div>', unsafe_allow_html=True)
            st.subheader("즐겨찾기 거래처 관리")

            favorite_search_query = st.text_input(
                "거래처 검색 후 즐겨찾기 등록",
                key="favorite_search_query",
                placeholder="거래처명, 사업자번호, 대표자명으로 검색",
            )
            favorite_search_clients = search_clients(dashboard_connection, favorite_search_query, limit=100)
            current_manual_favorites = list_manual_favorite_clients(dashboard_connection, limit=1000)
            current_favorite_client_ids = {row["client_id"] for row in current_manual_favorites}
            if favorite_search_clients:
                favorite_search_df = _pd().DataFrame(
                    [
                        {
                            "즐겨찾기": row["id"] in current_favorite_client_ids,
                            "상호": row["company_name"],
                            "사업자번호": row["biz_no"],
                            "대표자명": row["ceo_name"],
                            "최근거래일": row["last_used_date"],
                            "client_id": row["id"],
                        }
                        for row in favorite_search_clients
                    ]
                )
                edited_favorite_search_df = st.data_editor(
                    favorite_search_df,
                    hide_index=True,
                    use_container_width=True,
                    key="favorite_search_register_editor",
                    column_config={"client_id": None},
                    disabled=["상호", "사업자번호", "대표자명", "최근거래일", "client_id"],
                )
                changed_rows = edited_favorite_search_df[
                    edited_favorite_search_df["즐겨찾기"] != favorite_search_df["즐겨찾기"]
                ]
                if not changed_rows.empty:
                    added_count = 0
                    removed_count = 0
                    for _, changed_row in changed_rows.iterrows():
                        client_id = changed_row["client_id"]
                        if bool(changed_row["즐겨찾기"]):
                            add_client_favorite(dashboard_connection, client_id)
                            added_count += 1
                        else:
                            remove_client_favorite(dashboard_connection, client_id)
                            removed_count += 1
                    dashboard_connection.commit()
                    messages = []
                    if added_count:
                        messages.append(f"등록 {added_count}건")
                    if removed_count:
                        messages.append(f"해제 {removed_count}건")
                    st.success("즐겨찾기 반영: " + ", ".join(messages))
                    st.rerun()
            else:
                st.info("즐겨찾기에 등록할 검색 결과가 없습니다.")

            st.markdown("**수동 즐겨찾기 목록 (체크 해제 시 즉시 반영)**")
            if current_manual_favorites:
                manual_favorite_df = _pd().DataFrame(
                    [
                        {
                            "즐겨찾기": True,
                            "상호": row["company_name"],
                            "사업자번호": row["biz_no"],
                            "등록시각": row["favorite_created_at"],
                            "client_id": row["client_id"],
                        }
                        for row in current_manual_favorites
                    ]
                )
                edited_manual_favorite_df = st.data_editor(
                    manual_favorite_df,
                    hide_index=True,
                    use_container_width=True,
                    key="manual_favorite_remove_editor",
                    column_config={"client_id": None},
                    disabled=["상호", "사업자번호", "등록시각", "client_id"],
                )
                deselected_client_ids = edited_manual_favorite_df.loc[
                    edited_manual_favorite_df["즐겨찾기"] == False, "client_id"
                ].tolist()
                if deselected_client_ids:
                    for client_id in deselected_client_ids:
                        remove_client_favorite(dashboard_connection, client_id)
                    dashboard_connection.commit()
                    st.success(f"즐겨찾기 해제 {len(deselected_client_ids)}건")
                    st.rerun()
            else:
                st.info("수동으로 등록된 즐겨찾기 거래처가 없습니다.")

            favorite_clients = list_favorite_clients(dashboard_connection, limit=10)
            st.subheader("즐겨찾기 거래처 (발행요청 상위 10)")
            if favorite_clients:
                favorite_df = _pd().DataFrame(
                    [
                        {
                            "상호": row["company_name"],
                            "사업자번호": row["biz_no"],
                            "발행요청 건수": row["issue_count"],
                        }
                        for row in favorite_clients
                    ]
                )
                st.dataframe(favorite_df, width="stretch", hide_index=True)
            else:
                st.info("발행요청 이력이 없어 즐겨찾기 거래처가 없습니다.")

            favorite_clients_by_amount = list_favorite_clients_by_total_amount(dashboard_connection, limit=10)
            st.subheader("즐겨찾기 거래처 (원본 금액합계 상위 10)")
            if favorite_clients_by_amount:
                favorite_amount_df = _pd().DataFrame(
                    [
                        {
                            "상호": row["company_name"],
                            "사업자번호": row["biz_no"],
                            "원본 건수": row["issue_count"],
                            "금액합계": row["total_amount_sum"],
                        }
                        for row in favorite_clients_by_amount
                    ]
                )
                st.dataframe(favorite_amount_df, width="stretch", hide_index=True)
            else:
                st.info("원본 계산서 이력이 없어 금액합계 즐겨찾기 거래처가 없습니다.")

        # --- Section 5: 누적 원본 조회 ---
        section5_box = st.container(border=True)
        with section5_box:
            st.markdown('<div id="section-5"></div>', unsafe_allow_html=True)
            st.subheader("원본 계산서 보기")
            raw_query = st.text_input("검색어 입력으로 조회", placeholder="거래처명, 사업자번호, 대표자명, 파일명으로 조회")
            favorites_only = st.toggle("즐겨찾기만 보기", value=False)
            raw_rows = list_tax_invoice_rows(
                dashboard_connection,
                raw_query,
                favorites_only=favorites_only,
                favorite_limit=10,
            )
            if raw_rows:
                raw_df = _pd().DataFrame(
                    [
                        {
                            "발급일자": row["issue_date"],
                            "전송일자": row["transmit_date"],
                            "공급자": row["supplier_company_name"],
                            "공급받는자": row["buyer_company_name"],
                            "사업자번호": row["buyer_biz_no"],
                            "대표자명": row["buyer_ceo_name"],
                            "공급가액": row["supply_amount"],
                            "합계금액": row["total_amount"],
                            "영수/청구": row["receipt_claim_type"],
                            "원본파일": row["original_name"],
                        }
                        for row in raw_rows
                    ]
                )
                st.dataframe(raw_df, width="stretch", hide_index=True)
            else:
                if favorites_only:
                    st.info("즐겨찾기 기준으로 조회된 원본 계산서가 없습니다.")
                else:
                    st.info("조회된 원본 계산서가 없습니다.")
