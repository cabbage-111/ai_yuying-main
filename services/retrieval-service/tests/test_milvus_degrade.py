from __future__ import annotations

import unittest

from test_support import REPO_ROOT  # noqa: F401
from retrieval_service.milvus_client import MilvusUnavailableError
from retrieval_service.pipeline import RetrievalPipeline
from retrieval_service.types import RetrievalRequest


class _StubEmbeddingProvider:
    def embed(self, request):  # noqa: ANN001
        del request
        return [[0.1, 0.2, 0.3]]


class _StubRepositoryUnavailable:
    def search(self, vector, tenant_id, permission_tags, top_k):  # noqa: ANN001
        del vector, tenant_id, permission_tags, top_k
        raise MilvusUnavailableError("connection refused")


class MilvusDegradeTest(unittest.TestCase):
    def test_returns_retrieval_error_when_milvus_unavailable(self) -> None:
        pipeline = RetrievalPipeline(
            embedding_provider=_StubEmbeddingProvider(),
            milvus_repository=_StubRepositoryUnavailable(),
        )
        response = pipeline.retrieve(
            RetrievalRequest(
                query_text="where is my order",
                tenant_id="tenant-a",
                permission_tags=["vip"],
                top_k=3,
                trace_id="trace-milvus-down",
            )
        )

        self.assertTrue(response.degraded)
        self.assertIsNotNone(response.error)
        assert response.error is not None
        self.assertEqual(response.error["code"], "RETRIEVAL_ERROR")
        self.assertEqual(response.error["trace_id"], "trace-milvus-down")
        self.assertEqual(response.results, [])


if __name__ == "__main__":
    unittest.main()
