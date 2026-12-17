from __future__ import annotations

import unittest

from test_support import REPO_ROOT  # noqa: F401
from retrieval_service.milvus_client import MilvusClient
from retrieval_service.milvus_repository import MilvusRepository
from retrieval_service.pipeline import RetrievalPipeline
from retrieval_service.types import RetrievalRequest


class _StubEmbeddingProvider:
    def embed(self, request):  # noqa: ANN001
        del request
        return [[0.5, 0.6, 0.7]]


class _FakeMilvusAdapter:
    def connect(self, config):  # noqa: ANN001
        self.config = config

    def has_collection(self, collection_name):  # noqa: ANN001
        return True

    def create_collection(self, collection_name, vector_dim):  # noqa: ANN001
        del collection_name, vector_dim

    def upsert(self, collection_name, rows):  # noqa: ANN001
        del collection_name, rows

    def search(self, collection_name, vector, top_k, expr, output_fields):  # noqa: ANN001
        del collection_name, vector, top_k, expr, output_fields
        return [
            {
                "doc_id": "doc-001",
                "chunk_id": "chunk-001",
                "score": 0.92,
                "tenant_id": "tenant-a",
                "permission_tags": '["vip", "order"]',
            },
            {
                "doc_id": "doc-002",
                "chunk_id": "chunk-002",
                "score": 0.72,
                "tenant_id": "tenant-a",
                "permission_tags": '["public"]',
            },
        ]


class RetrievalSuccessTest(unittest.TestCase):
    def test_returns_doc_chunk_score_shape_with_acl_filter(self) -> None:
        adapter = _FakeMilvusAdapter()
        client = MilvusClient(
            config=type("MilvusCfg", (), {"collection_name": "rag", "vector_dim": 3})(),
            adapter=adapter,
        )
        repo = MilvusRepository(client=client)
        pipeline = RetrievalPipeline(embedding_provider=_StubEmbeddingProvider(), milvus_repository=repo)

        response = pipeline.retrieve(
            RetrievalRequest(
                query_text="refund policy",
                tenant_id="tenant-a",
                permission_tags=["vip"],
                top_k=5,
                trace_id="trace-success",
            )
        )

        self.assertFalse(response.degraded)
        self.assertIsNone(response.error)
        self.assertEqual(len(response.results), 1)
        item = response.results[0]
        self.assertEqual(item.doc_id, "doc-001")
        self.assertEqual(item.chunk_id, "chunk-001")
        self.assertIsInstance(item.score, float)


if __name__ == "__main__":
    unittest.main()
