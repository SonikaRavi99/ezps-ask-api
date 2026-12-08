import pyodbc

from app.settings import Settings


def connection_string(settings: Settings) -> str:
    return (
        f"DRIVER={{{settings.mssql_odbc_driver}}};"
        f"SERVER={settings.mssql_server};"
        f"DATABASE={settings.mssql_database};"
        f"UID={settings.mssql_user};"
        f"PWD={settings.mssql_password};"
        f"Encrypt={settings.mssql_encrypt};"
        f"TrustServerCertificate={settings.mssql_trust_server_certificate};"
    )


def run_query_with_params(
    settings: Settings,
    sql: str,
    params: list | tuple,
    *,
    max_rows: int,
) -> tuple[list[str], list[tuple]]:
    """Run a parameterized SELECT (or other statement with a rowset); fetch up to max_rows."""
    conn = pyodbc.connect(connection_string(settings), timeout=30)
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        if cursor.description is None:
            return [], []
        columns = [c[0] for c in cursor.description]
        rows: list[tuple] = []
        while len(rows) < max_rows:
            batch = cursor.fetchmany(max_rows - len(rows))
            if not batch:
                break
            rows.extend(tuple(r) for r in batch)
        return columns, rows
    finally:
        conn.close()


def run_query(settings: Settings, sql: str, *, max_rows: int) -> tuple[list[str], list[tuple]]:
    conn = pyodbc.connect(connection_string(settings), timeout=30)
    try:
        cursor = conn.cursor()
        cursor.execute(sql)
        if cursor.description is None:
            conn.commit()
            return [], []
        columns = [c[0] for c in cursor.description]
        rows: list[tuple] = []
        while len(rows) < max_rows:
            batch = cursor.fetchmany(max_rows - len(rows))
            if not batch:
                break
            rows.extend(tuple(r) for r in batch)
        return columns, rows
    finally:
        conn.close()
