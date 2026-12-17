import tempfile
import unittest
from datetime import UTC, datetime

from app.store import CallRecord, FeedbackPayload, RelationalStore
from app.errors import ConflictError


class TestRelationalStoreSQLite(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/aics.sqlite3"
        self.store = RelationalStore("sqlite", "", self.db_path)
        self.store.connect()

    def tearDown(self) -> None:
        self.store.close()
        self.temp_dir.cleanup()

    def _new_call(self) -> CallRecord:
        return CallRecord(
            call_id="call-test-1",
            trace_id="trace-1",
            app_id="demo",
            channel="web",
            mode="voice",
            user_id="user-1",
            device_id="device-1",
            locale="zh-CN",
            created_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        )

    def test_end_call_is_idempotent(self) -> None:
        self.store.create_call(self._new_call())

        first = self.store.end_call("call-test-1", "user_hangup", "2026-02-15T10:00:00.000Z")
        second = self.store.end_call("call-test-1", "user_hangup", "2026-02-15T10:00:01.000Z")

        self.assertEqual(first["status"], "ended")
        self.assertEqual(second["status"], "ended")
        self.assertEqual(first["ended_at"], second["ended_at"])

    def test_feedback_requires_ended_call(self) -> None:
        self.store.create_call(self._new_call())

        with self.assertRaises(ConflictError):
            self.store.submit_feedback(
                "call-test-1",
                FeedbackPayload(score=5, solved=True, tags=["fast"], comment="ok"),
            )


if __name__ == "__main__":
    unittest.main()
