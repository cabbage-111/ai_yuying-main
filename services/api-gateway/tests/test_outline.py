import io
import json
import unittest
from email.message import Message
from unittest.mock import Mock, patch

from app.outline import handle


class OutlineTests(unittest.TestCase):
    def setUp(self):
        self.handler = Mock(headers=Message())
        self.handler.headers["Content-Type"] = "application/json"
        self.handler.headers["Content-Length"] = "50"

    @patch("app.outline.urlopen")
    def test_prompt_and_sources(self, model):
        self.handler._read_json.return_value = {"quotes": ["第一句", "第二句"]}
        model.return_value = io.BytesIO(b'{"message":{"content":"{}"},"done_reason":"stop"}')
        handle(self.handler)
        payload = json.loads(model.call_args.args[0].data)
        system, material = payload["messages"]
        self.assertIn("专家情境访谈", system["content"])
        self.assertEqual(material, {"role": "user", "content": "[1] 第一句\n[2] 第二句"})
        self.handler._send_json.assert_called_once_with(
            200, {"message": {"content": "{}"}, "done_reason": "stop"})

    @patch("app.outline.urlopen")
    def test_invalid_material(self, model):
        for quotes, status in [([], 400), ([" "], 400), (["字" * 12001], 413)]:
            self.handler._read_json.return_value = {"quotes": quotes}
            handle(self.handler)
            self.assertEqual(self.handler._raise_api_error.call_args.args[0], status)
        model.assert_not_called()
