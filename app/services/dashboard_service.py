import sqlite3
from typing import Dict, Iterable, List


def get_dashboard_counts(connection: sqlite3.Connection) -> Dict[str, int]:
    today_exported = connection.execute(
        """
        SELECT
            COUNT(*) AS exported_count,
            COALESCE(SUM(total_amount), 0) AS exported_total_amount
        FROM issue_request
        WHERE status = 'exported'
          AND date(updated_at) = date('now', 'localtime')
        """
    ).fetchone()
    return {
        "source_files": connection.execute("SELECT COUNT(*) FROM source_file").fetchone()[0],
        "raw_rows": connection.execute("SELECT COUNT(*) FROM tax_invoice_raw").fetchone()[0],
        "clients": connection.execute("SELECT COUNT(*) FROM client_master").fetchone()[0],
        "draft_issues": connection.execute(
            "SELECT COUNT(*) FROM issue_request WHERE status IN ('draft', 'error')"
        ).fetchone()[0],
        "today_exported_count": int(today_exported["exported_count"] or 0),
        "today_exported_total_amount": int(today_exported["exported_total_amount"] or 0),
    }


def list_source_files(connection: sqlite3.Connection, limit: int = 20) -> List[sqlite3.Row]:
    return connection.execute(
        """
        SELECT id, original_name, uploaded_at, uploaded_by, status, row_count, note
        FROM source_file
        ORDER BY uploaded_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def list_export_files(connection: sqlite3.Connection, limit: int = 50) -> List[sqlite3.Row]:
    return connection.execute(
        """
        SELECT
            ef.id,
            ef.file_name,
            ef.stored_path,
            ef.row_count,
            ef.conversion_method,
            ef.created_at,
            ef.created_by,
            ef.status,
            COALESCE(SUM(ir.supply_amount), 0) AS supply_amount_sum,
            COALESCE(SUM(ir.total_amount), 0) AS total_amount_sum
        FROM export_file ef
        LEFT JOIN issue_request ir
            ON ir.exported_file_id = ef.id
        GROUP BY
            ef.id, ef.file_name, ef.stored_path, ef.row_count, ef.conversion_method,
            ef.created_at, ef.created_by, ef.status
        ORDER BY ef.created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def delete_export_files(connection: sqlite3.Connection, export_file_ids: Iterable[str]) -> int:
    export_file_ids = [file_id for file_id in export_file_ids if file_id]
    if not export_file_ids:
        return 0

    placeholders = ",".join("?" for _ in export_file_ids)
    connection.execute(
        f"""
        UPDATE issue_request
        SET exported_file_id = NULL
        WHERE exported_file_id IN ({placeholders})
        """,
        tuple(export_file_ids),
    )
    deleted_cursor = connection.execute(
        f"DELETE FROM export_file WHERE id IN ({placeholders})",
        tuple(export_file_ids),
    )
    return int(deleted_cursor.rowcount or 0)


def list_favorite_clients(connection: sqlite3.Connection, limit: int = 10) -> List[sqlite3.Row]:
    return connection.execute(
        """
        SELECT
            cm.id AS client_id,
            cm.company_name,
            cm.biz_no,
            cm.branch_no,
            COUNT(ir.id) AS issue_count,
            MAX(ir.created_at) AS latest_issue_created_at
        FROM issue_request ir
        JOIN client_master cm
            ON cm.id = ir.client_id
        GROUP BY cm.id, cm.company_name, cm.biz_no, cm.branch_no
        ORDER BY issue_count DESC, latest_issue_created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def list_favorite_clients_by_total_amount(connection: sqlite3.Connection, limit: int = 10) -> List[sqlite3.Row]:
    return connection.execute(
        """
        SELECT
            cm.id AS client_id,
            COALESCE(cm.company_name, raw.buyer_company_name) AS company_name,
            raw.buyer_biz_no AS biz_no,
            COALESCE(raw.buyer_branch_no, '') AS branch_no,
            COUNT(raw.id) AS issue_count,
            SUM(COALESCE(raw.total_amount, 0)) AS total_amount_sum
        FROM tax_invoice_raw raw
        LEFT JOIN client_master cm
            ON cm.biz_no = raw.buyer_biz_no
           AND COALESCE(cm.branch_no, '') = COALESCE(raw.buyer_branch_no, '')
        GROUP BY
            cm.id,
            COALESCE(cm.company_name, raw.buyer_company_name),
            raw.buyer_biz_no,
            COALESCE(raw.buyer_branch_no, '')
        ORDER BY total_amount_sum DESC, issue_count DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def list_manual_favorite_clients(connection: sqlite3.Connection, limit: int = 50) -> List[sqlite3.Row]:
    return connection.execute(
        """
        SELECT
            cm.id AS client_id,
            cm.company_name,
            cm.biz_no,
            cm.branch_no,
            cf.created_at AS favorite_created_at
        FROM client_favorite cf
        JOIN client_master cm
            ON cm.id = cf.client_id
        ORDER BY cf.created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def list_tax_invoice_rows(
    connection: sqlite3.Connection,
    query: str = "",
    limit: int = 50,
    favorites_only: bool = False,
    favorite_limit: int = 10,
) -> List[sqlite3.Row]:
    favorite_join_sql = ""
    favorite_cte_sql = ""
    params = []

    if favorites_only:
        favorite_cte_sql = """
        WITH auto_favorite_clients AS (
            SELECT
                cm.biz_no,
                cm.branch_no
            FROM issue_request ir
            JOIN client_master cm
                ON cm.id = ir.client_id
            GROUP BY cm.biz_no, cm.branch_no
            ORDER BY COUNT(ir.id) DESC, MAX(ir.created_at) DESC
            LIMIT ?
        ),
        manual_favorite_clients AS (
            SELECT
                cm.biz_no,
                cm.branch_no
            FROM client_favorite cf
            JOIN client_master cm
                ON cm.id = cf.client_id
        ),
        favorite_clients AS (
            SELECT biz_no, branch_no FROM auto_favorite_clients
            UNION
            SELECT biz_no, branch_no FROM manual_favorite_clients
        )
        """
        favorite_join_sql = """
        JOIN favorite_clients favorite
            ON favorite.biz_no = raw.buyer_biz_no
           AND COALESCE(favorite.branch_no, '') = COALESCE(raw.buyer_branch_no, '')
        """
        params.append(favorite_limit)

    if query.strip():
        keyword = f"%{query.strip()}%"
        params.extend((keyword, keyword, keyword, keyword, keyword, limit))
        return connection.execute(
            f"""
            {favorite_cte_sql}
            SELECT
                raw.issue_date,
                raw.transmit_date,
                raw.supplier_company_name,
                raw.buyer_company_name,
                raw.buyer_biz_no,
                raw.buyer_ceo_name,
                raw.supply_amount,
                raw.total_amount,
                raw.receipt_claim_type,
                source.original_name
            FROM tax_invoice_raw raw
            JOIN source_file source
                ON source.id = raw.source_file_id
            {favorite_join_sql}
            WHERE raw.buyer_company_name LIKE ?
               OR raw.buyer_biz_no LIKE ?
               OR raw.buyer_ceo_name LIKE ?
               OR raw.supplier_ceo_name LIKE ?
               OR source.original_name LIKE ?
            ORDER BY COALESCE(raw.transmit_date, raw.issue_date, raw.written_date) DESC, raw.created_at DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()

    params.append(limit)
    return connection.execute(
        f"""
        {favorite_cte_sql}
        SELECT
            raw.issue_date,
            raw.transmit_date,
            raw.supplier_company_name,
            raw.buyer_company_name,
            raw.buyer_biz_no,
            raw.buyer_ceo_name,
            raw.supply_amount,
            raw.total_amount,
            raw.receipt_claim_type,
            source.original_name
        FROM tax_invoice_raw raw
        JOIN source_file source
            ON source.id = raw.source_file_id
        {favorite_join_sql}
        ORDER BY COALESCE(raw.transmit_date, raw.issue_date, raw.written_date) DESC, raw.created_at DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()
