import json
import io
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.interviews import build_plan, handle, follow_up
from app.store import RelationalStore


class InterviewTests(unittest.TestCase):
    @patch("app.interviews.follow_up")
    def test_outline_roundtrip(self, model):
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

            outline = [{"question": f"主问{i}", "location": f"第{i + 1}段",
                        "section": "案例", "quote": f"原文{i}"} for i in range(11)]
            first = call(action="start", outline=outline)
            self.assertEqual(first["main_count"], 11)
            self.assertEqual(first["questions"][:3], ["主问0", None, None])
            model.assert_not_called()
            model.side_effect = TimeoutError
            with self.assertRaises(AssertionError):
                call(action="answer", index=0, text="回答0")
            self.assertEqual(call()["answers"], [])
            model.reset_mock()
            model.side_effect = lambda history: history[-1]["answer"] + "的依据？"
            for i in range(33):
                current = call()
                self.assertEqual(current["sources"][i // 3]["quote"], f"原文{i // 3}")
                expected = f"主问{i//3}" if i % 3 == 0 else f"回答{i-1}的依据？"
                self.assertEqual(current["questions"][len(current["answers"])], expected)
                call(action="answer", index=i, text=f"回答{i}")
                if i % 3 != 2:
                    history = model.call_args.args[0]
                    self.assertEqual(len(history), i % 3 + 1)
                    self.assertEqual(history[0]["question"], f"主问{i//3}")
                    self.assertEqual(history[-1]["answer"], f"回答{i}")
            self.assertEqual(model.call_count, 22)
            self.assertEqual(len(call(action="finish")["answers"]), 33)
            self.assertTrue(call()["ended_at"])

    @patch("app.interviews.urlopen")
    def test_model_context(self, send):
        history = [{"question":"决定是什么？", "answer":"先做试点"},
                   {"question":"为什么先试点？", "answer":"预算不足"}]
        send.return_value = io.BytesIO(json.dumps({"message":{"content":json.dumps(
            {"question":"预算不足时，你优先保留了什么？"})}}).encode())
        self.assertEqual(follow_up(history), "预算不足时，你优先保留了什么？")
        body = json.loads(send.call_args.args[0].data)
        self.assertEqual(json.loads(body["messages"][-1]["content"]), history)

    def test_invalid_groups(self):
        for outline in ([], [{}], [{"question":" "}]):
            with self.assertRaises(ValueError):
                build_plan(outline)
