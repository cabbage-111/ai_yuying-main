import json
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .errors import BackendUnavailableError, ConflictError, NotFoundError


@dataclass(frozen=True)
class CallRecord:
    call_id: str
    trace_id: str
    app_id: str
    channel: str
    mode: str
    user_id: str | None
    device_id: str
    locale: str
    created_at: str


@dataclass(frozen=True)
class FeedbackPayload:
    score: int
    solved: bool | None
    tags: list[str] | None
    comment: str | None


@dataclass(frozen=True)
class MySQLConfig:
    host: str
    port: int
    user: str
    password: str
    database: str
    params: dict[str, str]


def _quote(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    text = str(value).replace("\\", "\\\\").replace("'", "''")
    return f"'{text}'"


def _parse_mysql_dsn(dsn: str) -> MySQLConfig:
    parsed = urlparse(dsn)
    if parsed.scheme != "mysql":
        raise ValueError("MYSQL_DSN must use mysql:// URI format")
    if not parsed.hostname or not parsed.username:
        raise ValueError("MYSQL_DSN must include host and username")
    database = parsed.path.lstrip("/")
    if not database:
        raise ValueError("MYSQL_DSN must include database name in path")

    raw_params = parse_qs(parsed.query, keep_blank_values=True)
    params = {k: values[-1] for k, values in raw_params.items() if values}

    return MySQLConfig(
        host=parsed.hostname,
        port=parsed.port or 3306,
        user=unquote(parsed.username),
        password=unquote(parsed.password or ""),
        database=database,
        params=params,
    )


class RelationalStore:
    def __init__(self, driver: str, mysql_dsn: str, sqlite_path: str):
        self._driver = driver
        self._mysql_dsn = mysql_dsn
        self._sqlite_path = sqlite_path
        self._sqlite_conn: sqlite3.Connection | None = None
        self._mysql_conf: MySQLConfig | None = None

    def connect(self) -> None:
        if self._driver == "sqlite":
            path = Path(self._sqlite_path)
            if str(path) != ":memory:":
                path.parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = sqlite3.connect(str(path), check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
            self._sqlite_conn.execute("PRAGMA foreign_keys = ON;")
            self._sqlite_conn.execute("SELECT 1;")
            self._init_schema()
            return

        if self._driver == "mysql":
            self._mysql_conf = _parse_mysql_dsn(self._mysql_dsn)
            self._mysql_exec("SELECT 1;")
            self._init_schema()
            return

        raise ValueError(f"unsupported driver: {self._driver}")

    def close(self) -> None:
        if self._sqlite_conn is not None:
            self._sqlite_conn.close()
            self._sqlite_conn = None

    def _mysql_base_cmd(self) -> list[str]:
        if self._mysql_conf is None:
            raise BackendUnavailableError("mysql config not initialized")

        cmd = [
            "mysql",
            "--protocol=TCP",
            "-N",
            "-B",
            "-h",
            self._mysql_conf.host,
            "-P",
            str(self._mysql_conf.port),
            "-u",
            self._mysql_conf.user,
            "-D",
            self._mysql_conf.database,
        ]
        if self._mysql_conf.password:
            cmd.append(f"-p{self._mysql_conf.password}")
        return cmd

    def _mysql_exec(self, sql: str) -> None:
        cmd = self._mysql_base_cmd() + ["-e", sql]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            raise BackendUnavailableError(exc.stderr.strip() or "mysql command failed") from exc

    def _mysql_query(self, sql: str, columns: list[str]) -> list[dict[str, str | None]]:
        cmd = self._mysql_base_cmd() + ["-e", sql]
        try:
            result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            raise BackendUnavailableError(exc.stderr.strip() or "mysql query failed") from exc

        rows: list[dict[str, str | None]] = []
        for line in result.stdout.splitlines():
            if not line:
                continue
            values = line.split("\t")
            row: dict[str, str | None] = {}
            for idx, key in enumerate(columns):
                row[key] = values[idx] if idx < len(values) and values[idx] != "NULL" else None
            rows.append(row)
        return rows

    def _init_schema(self) -> None:
        sqlite_schema = """
        CREATE TABLE IF NOT EXISTS calls (
            call_id TEXT PRIMARY KEY,
            trace_id TEXT NOT NULL,
            app_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            mode TEXT NOT NULL,
            user_id TEXT,
            device_id TEXT NOT NULL,
            locale TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            reason TEXT,
            created_at TEXT NOT NULL,
            ended_at TEXT,
            feedback_score INTEGER,
            feedback_solved INTEGER,
            feedback_tags TEXT,
            feedback_comment TEXT
        );
        """

        mysql_schema = """
        CREATE TABLE IF NOT EXISTS calls (
            call_id VARCHAR(64) PRIMARY KEY,
            trace_id VARCHAR(128) NOT NULL,
            app_id VARCHAR(128) NOT NULL,
            channel VARCHAR(32) NOT NULL,
            mode VARCHAR(32) NOT NULL,
            user_id VARCHAR(128) NULL,
            device_id VARCHAR(128) NOT NULL,
            locale VARCHAR(32) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'active',
            reason VARCHAR(32) NULL,
            created_at VARCHAR(64) NOT NULL,
            ended_at VARCHAR(64) NULL,
            feedback_score INT NULL,
            feedback_solved TINYINT(1) NULL,
            feedback_tags TEXT NULL,
            feedback_comment VARCHAR(500) NULL
        );
        """

        if self._driver == "sqlite":
            if self._sqlite_conn is None:
                raise BackendUnavailableError("sqlite connection not initialized")
            self._sqlite_conn.execute(sqlite_schema)
            self._sqlite_conn.commit()
            return

        self._mysql_exec(mysql_schema)

    def create_call(self, call: CallRecord) -> None:
        if self._driver == "sqlite":
            if self._sqlite_conn is None:
                raise BackendUnavailableError("sqlite connection not initialized")
            try:
                self._sqlite_conn.execute(
                    """
                    INSERT INTO calls (
                        call_id, trace_id, app_id, channel, mode, user_id, device_id, locale,
                        status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
                    """,
                    (
                        call.call_id,
                        call.trace_id,
                        call.app_id,
                        call.channel,
                        call.mode,
                        call.user_id,
                        call.device_id,
                        call.locale,
                        call.created_at,
                    ),
                )
                self._sqlite_conn.commit()
            except sqlite3.IntegrityError as exc:
                raise ConflictError("call already exists") from exc
            except sqlite3.DatabaseError as exc:
                raise BackendUnavailableError(str(exc)) from exc
            return

        sql = (
            "INSERT INTO calls "
            "(call_id, trace_id, app_id, channel, mode, user_id, device_id, locale, status, created_at) "
            f"VALUES ({_quote(call.call_id)}, {_quote(call.trace_id)}, {_quote(call.app_id)}, "
            f"{_quote(call.channel)}, {_quote(call.mode)}, {_quote(call.user_id)}, "
            f"{_quote(call.device_id)}, {_quote(call.locale)}, 'active', {_quote(call.created_at)});"
        )
        try:
            self._mysql_exec(sql)
        except BackendUnavailableError as exc:
            if "Duplicate entry" in str(exc):
                raise ConflictError("call already exists") from exc
            raise

    def get_call(self, call_id: str) -> dict[str, Any]:
        if self._driver == "sqlite":
            if self._sqlite_conn is None:
                raise BackendUnavailableError("sqlite connection not initialized")
            row = self._sqlite_conn.execute(
                "SELECT call_id, status, ended_at FROM calls WHERE call_id = ?", (call_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("call not found")
            return {
                "call_id": row["call_id"],
                "status": row["status"],
                "ended_at": row["ended_at"],
            }

        rows = self._mysql_query(
            "SELECT call_id, status, ended_at FROM calls "
            f"WHERE call_id = {_quote(call_id)} LIMIT 1;",
            ["call_id", "status", "ended_at"],
        )
        if not rows:
            raise NotFoundError("call not found")
        return rows[0]

    def end_call(self, call_id: str, reason: str | None, ended_at: str) -> dict[str, Any]:
        call = self.get_call(call_id)
        if call["status"] != "ended":
            if self._driver == "sqlite":
                if self._sqlite_conn is None:
                    raise BackendUnavailableError("sqlite connection not initialized")
                self._sqlite_conn.execute(
                    """
                    UPDATE calls
                    SET status = 'ended', reason = ?, ended_at = ?
                    WHERE call_id = ? AND status <> 'ended'
                    """,
                    (reason, ended_at, call_id),
                )
                self._sqlite_conn.commit()
            else:
                self._mysql_exec(
                    "UPDATE calls "
                    f"SET status='ended', reason={_quote(reason)}, ended_at={_quote(ended_at)} "
                    f"WHERE call_id={_quote(call_id)} AND status<>'ended';"
                )

        latest = self.get_call(call_id)
        latest["ended_at"] = latest.get("ended_at") or ended_at
        return latest

    def submit_feedback(self, call_id: str, feedback: FeedbackPayload) -> None:
        call = self.get_call(call_id)
        if call["status"] != "ended":
            raise ConflictError("feedback requires an ended call")

        tags_json = json.dumps(feedback.tags or [], ensure_ascii=True)
        solved_value = None if feedback.solved is None else int(feedback.solved)

        if self._driver == "sqlite":
            if self._sqlite_conn is None:
                raise BackendUnavailableError("sqlite connection not initialized")
            self._sqlite_conn.execute(
                """
                UPDATE calls
                SET feedback_score = ?,
                    feedback_solved = ?,
                    feedback_tags = ?,
                    feedback_comment = ?
                WHERE call_id = ?
                """,
                (
                    feedback.score,
                    solved_value,
                    tags_json,
                    feedback.comment,
                    call_id,
                ),
            )
            self._sqlite_conn.commit()
            return

        self._mysql_exec(
            "UPDATE calls SET "
            f"feedback_score={_quote(feedback.score)}, "
            f"feedback_solved={_quote(solved_value)}, "
            f"feedback_tags={_quote(tags_json)}, "
            f"feedback_comment={_quote(feedback.comment)} "
            f"WHERE call_id={_quote(call_id)};"
        )
