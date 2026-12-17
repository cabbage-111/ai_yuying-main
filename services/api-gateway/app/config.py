import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    rel_db_driver: str
    mysql_dsn: str
    sqlite_path: str
    widget_app_id: str
    widget_locale: str
    handoff_enabled: bool
    privacy_notice: str
    ws_url: str
    ws_protocol: str


def _parse_bool(raw: str, default: bool) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    rel_db_driver = os.getenv("REL_DB_DRIVER", "sqlite").strip().lower()
    mysql_dsn = os.getenv("MYSQL_DSN", "").strip()
    sqlite_path = os.getenv("SQLITE_PATH", "./data/aics.sqlite3").strip()

    if rel_db_driver not in {"mysql", "sqlite"}:
        raise ValueError("REL_DB_DRIVER must be either 'mysql' or 'sqlite'")
    if rel_db_driver == "mysql" and not mysql_dsn:
        raise ValueError("MYSQL_DSN is required when REL_DB_DRIVER=mysql")
    if rel_db_driver == "sqlite" and not sqlite_path:
        raise ValueError("SQLITE_PATH is required when REL_DB_DRIVER=sqlite")

    port = int(os.getenv("API_PORT", "8080"))
    return Settings(
        host=os.getenv("API_HOST", "0.0.0.0").strip(),
        port=port,
        rel_db_driver=rel_db_driver,
        mysql_dsn=mysql_dsn,
        sqlite_path=sqlite_path,
        widget_app_id=os.getenv("WIDGET_APP_ID", "demo-app").strip(),
        widget_locale=os.getenv("WIDGET_LOCALE", "zh-CN").strip(),
        handoff_enabled=_parse_bool(os.getenv("WIDGET_HANDOFF_ENABLED"), True),
        privacy_notice=os.getenv(
            "WIDGET_PRIVACY_NOTICE", "Calls may be analyzed for quality assurance."
        ).strip(),
        ws_url=os.getenv("WS_BASE_URL", "ws://localhost:8080/ws").strip(),
        ws_protocol=os.getenv("WS_PROTOCOL", "json.realtime.v1").strip(),
    )
