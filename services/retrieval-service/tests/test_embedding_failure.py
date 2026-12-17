from __future__ import annotations

import unittest

from test_support import REPO_ROOT  # noqa: F401
from embedding_provider import EmbeddingConfig, EmbeddingError, EmbeddingRequest, OnlineEmbeddingProvider


class EmbeddingFailureTest(unittest.TestCase):
    def test_online_embedding_timeout_retries_and_raises(self) -> None:
        calls = {"count": 0}

        def fail_timeout(url, payload, headers, timeout_s):
            del url, payload, headers, timeout_s
            calls["count"] += 1
            raise TimeoutError("network timeout")

        provider = OnlineEmbeddingProvider(
            EmbeddingConfig(
                api_base_url="https://api.embedding.test/v1",
                api_key="test-key",
                model="embed-mvp",
                timeout_ms=300,
                max_retries=2,
                retry_backoff_ms=1,
            ),
            http_post=fail_timeout,
        )

        with self.assertRaises(EmbeddingError) as ctx:
            provider.embed(EmbeddingRequest(texts=["hello"] , trace_id="trace-1"))

        self.assertEqual(ctx.exception.reason, "timeout")
        self.assertTrue(ctx.exception.retryable)
        self.assertEqual(calls["count"], 3)


if __name__ == "__main__":
    unittest.main()
