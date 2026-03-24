import sqlite3
from pathlib import Path
from typing import Optional

from app.config import CONVERTED_DIR, DB_PATH, GENERATED_DIR, RAW_UPLOAD_DIR


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS source_file (
    id TEXT PRIMARY KEY,
    original_name TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    file_hash TEXT NOT NULL UNIQUE,
    uploaded_at TEXT NOT NULL,
    uploaded_by TEXT NOT NULL,
    status TEXT NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    note TEXT
);

CREATE TABLE IF NOT EXISTS tax_invoice_raw (
    id TEXT PRIMARY KEY,
    source_file_id TEXT NOT NULL,
    written_date TEXT,
    approval_no TEXT,
    issue_date TEXT,
    transmit_date TEXT,
    supplier_biz_no TEXT,
    supplier_branch_no TEXT,
    supplier_company_name TEXT,
    supplier_ceo_name TEXT,
    supplier_address TEXT,
    buyer_biz_no TEXT,
    buyer_branch_no TEXT,
    buyer_company_name TEXT,
    buyer_ceo_name TEXT,
    buyer_address TEXT,
    total_amount INTEGER,
    supply_amount INTEGER,
    invoice_category TEXT,
    invoice_type TEXT,
    issue_type TEXT,
    remark TEXT,
    receipt_claim_type TEXT,
    supplier_email TEXT,
    buyer_email1 TEXT,
    buyer_email2 TEXT,
    trustee_biz_no TEXT,
    trustee_company_name TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_file_id) REFERENCES source_file(id)
);

CREATE TABLE IF NOT EXISTS client_master (
    id TEXT PRIMARY KEY,
    biz_no TEXT NOT NULL,
    branch_no TEXT NOT NULL DEFAULT '',
    company_name TEXT,
    ceo_name TEXT,
    address TEXT,
    email1 TEXT,
    email2 TEXT,
    last_seen_at TEXT,
    last_used_date TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source_raw_id TEXT,
    UNIQUE (biz_no, branch_no),
    FOREIGN KEY (source_raw_id) REFERENCES tax_invoice_raw(id)
);

CREATE TABLE IF NOT EXISTS client_favorite (
    client_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    FOREIGN KEY (client_id) REFERENCES client_master(id)
);

CREATE TABLE IF NOT EXISTS issue_request (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    issue_date TEXT NOT NULL,
    invoice_type TEXT NOT NULL,
    receipt_claim_type TEXT NOT NULL,
    supply_amount INTEGER NOT NULL,
    tax_amount INTEGER NOT NULL,
    total_amount INTEGER NOT NULL,
    item_name TEXT,
    remark TEXT,
    source_type TEXT NOT NULL DEFAULT 'manual',
    source_file_id TEXT,
    extracted_json TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    exported_file_id TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (client_id) REFERENCES client_master(id),
    FOREIGN KEY (source_file_id) REFERENCES source_file(id)
);

CREATE TABLE IF NOT EXISTS export_file (
    id TEXT PRIMARY KEY,
    file_name TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    conversion_method TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tax_invoice_raw_source_file_id
    ON tax_invoice_raw (source_file_id);

CREATE INDEX IF NOT EXISTS idx_tax_invoice_raw_buyer_biz_no_branch
    ON tax_invoice_raw (buyer_biz_no, buyer_branch_no);

CREATE INDEX IF NOT EXISTS idx_client_master_search_name
    ON client_master (company_name);

CREATE INDEX IF NOT EXISTS idx_client_master_search_biz
    ON client_master (biz_no);

CREATE INDEX IF NOT EXISTS idx_client_favorite_created_at
    ON client_favorite (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_issue_request_status
    ON issue_request (status);
"""


def ensure_storage_dirs() -> None:
    RAW_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    CONVERTED_DIR.mkdir(parents=True, exist_ok=True)
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    ensure_storage_dirs()
    connection = sqlite3.connect(str(db_path or DB_PATH))
    connection.row_factory = sqlite3.Row
    return connection


def init_db(connection: Optional[sqlite3.Connection] = None) -> None:
    owns_connection = connection is None
    connection = connection or get_connection()
    try:
        connection.executescript(SCHEMA_SQL)
        export_file_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(export_file)").fetchall()
        }
        if "conversion_method" not in export_file_columns:
            connection.execute(
                "ALTER TABLE export_file ADD COLUMN conversion_method TEXT NOT NULL DEFAULT ''"
            )
        connection.execute(
            """
            UPDATE issue_request
            SET tax_amount = 0,
                total_amount = supply_amount,
                updated_at = datetime('now')
            WHERE tax_amount != 0
               OR total_amount != supply_amount
            """
        )
        connection.commit()
    finally:
        if owns_connection:
            connection.close()
