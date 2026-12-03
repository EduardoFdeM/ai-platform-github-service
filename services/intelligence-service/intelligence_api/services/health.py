from django.db import connection


def _result(status: str, detail: str | None = None) -> dict:
    value = {"status": status}
    if detail:
        value["detail"] = detail
    return value


def database_check() -> dict:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return _result("down", "database query failed")
    return _result("up")


def schema_check() -> dict:
    try:
        table = "intelligence_api_analysissnapshot"
        if table not in connection.introspection.table_names():
            return _result("down", "intelligence schema migration is pending")
    except Exception:
        return _result("down", "database schema inspection failed")
    return _result("up")


def readiness_report() -> dict:
    checks = {"database": database_check(), "schema": schema_check()}
    ready = all(check["status"] == "up" for check in checks.values())
    return {"status": "ready" if ready else "not_ready", "checks": checks}
