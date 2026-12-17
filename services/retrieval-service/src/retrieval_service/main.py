from __future__ import annotations

from .app import RetrievalServiceApp


def main() -> None:
    app = RetrievalServiceApp.from_env()
    app.initialize()


if __name__ == "__main__":
    main()
