import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app.interviews import build_plan, handle
from app.store import RelationalStore


class InterviewTests(unittest.TestCase):
    def test_outline_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = tmp + "/test.sqlite3"
            store = RelationalStore("sqlite", "", path)
            store.connect()
            store.close()
            handler = Mock(headers={"Authorization": "Bearer " + "a"*64})
            handler.server.settings = SimpleNamespace(
                sqlite_path=path, rel_db_driver="sqlite", widget_app_id="test", widget_locale="zh-CN")
            handler._require_trace_id.return_value = "test"
            handler._raise_api_error.side_effect = AssertionError
            handler._require_string.side_effect = lambda data, key, trace: data[key]

            def call(**data):
                handler.command = "POST" if data else "GET"
                handler._read_json.return_value = data
                handle(handler, "ve-bo")
                return handler._send_json.call_args.args[1]

            outline = [dict(question=f"主问{i}", follow=[f"依据{i}", f"结果{i}"]) for i in range(11)]
            first = call(action="start", outline=outline)
            self.assertEqual(first["main_count"], 11)
            for i, text in enumerate([q for item in outline for q in [item["question"], *item["follow"]]]):
                current = call()
                self.assertEqual(current["questions"][len(current["answers"])], text)
                call(action="answer", index=i, text=f"回答{i}")
            self.assertEqual(len(call(action="finish")["answers"]), 33)
            self.assertTrue(call()["ended_at"])

    def test_invalid_groups(self):
        for follow in ([], ["a"], ["a", "a"], ["a", "b", "c"]):
            with self.assertRaises(ValueError):
                build_plan([{"question": "q", "follow": follow}])
