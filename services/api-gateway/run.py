import errno
import logging
from pathlib import Path
import subprocess

from app.config import load_settings
from app.store import RelationalStore
from app.server import create_server


def existing_local_gateway(settings):
    """Only reuse a listener from this checkout with the same open SQLite file."""
    if settings.host != "127.0.0.1" or settings.rel_db_driver != "sqlite":
        return None
    def inspect(*args):
        return subprocess.run(["lsof", "-nP", "-a", *args], capture_output=True,
                              text=True, timeout=3).stdout.splitlines()
    try:
        for entry in inspect(f"-iTCP@127.0.0.1:{settings.port}", "-sTCP:LISTEN", "-Fp"):
            if not entry.startswith("p"):
                continue
            pid = entry[1:]
            files = inspect("-p", pid, "-Fn")
            if (f"n{Path(__file__).resolve().parent}" in files
                    and f"n{Path(settings.sqlite_path).resolve()}" in files):
                return pid
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()

    pid = existing_local_gateway(settings)
    if pid:
        logging.info("本项目后端已在 %s:%s 运行（PID %s），无需重复启动。", settings.host, settings.port, pid)
        return

    logging.info("api-gateway starting with REL_DB_DRIVER=%s", settings.rel_db_driver)

    store = RelationalStore(
        driver=settings.rel_db_driver,
        mysql_dsn=settings.mysql_dsn,
        sqlite_path=settings.sqlite_path,
    )
    store.connect()

    try:
        server = create_server(settings, store)
    except OSError as exc:
        store.close()
        if exc.errno == errno.EADDRINUSE:
            raise SystemExit(f"{settings.host}:{settings.port} 已被占用，请检查端口对应的进程。") from None
        raise
    logging.info("api-gateway listening on %s:%s", settings.host, settings.port)
    try:
        server.serve_forever()
    finally:
        store.close()


if __name__ == "__main__":
    main()
