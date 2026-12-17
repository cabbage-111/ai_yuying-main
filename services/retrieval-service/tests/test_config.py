from __future__ import annotations

import unittest

from test_support import REPO_ROOT  # noqa: F401
from retrieval_service.config import RetrievalConfig


class RetrievalConfigTest(unittest.TestCase):
    def test_loads_milvus_and_embedding_settings(self) -> None:
        env = {
            "LOG_LEVEL": "DEBUG",
            "VECTOR_DB_PROVIDER": "milvus",
            "MILVUS_HOST": "127.0.0.1",
            "MILVUS_PORT": "19531",
            "MILVUS_DB_NAME": "tenant_db",
            "MILVUS_COLLECTION_NAME": "chunks_v1",
            "EMBEDDING_VECTOR_DIM": "1024",
            "EMBEDDING_API_BASE_URL": "https://api.embedding.test/v1",
            "EMBEDDING_API_KEY": "test-key",
            "EMBEDDING_MODEL": "embed-mvp",
            "EMBEDDING_TIMEOUT_MS": "2500",
            "EMBEDDING_MAX_RETRIES": "3",
            "EMBEDDING_RETRY_BACKOFF_MS": "80",
        }

        config = RetrievalConfig.from_env(env)

        self.assertEqual(config.vector_db_provider, "milvus")
        self.assertEqual(config.milvus.host, "127.0.0.1")
        self.assertEqual(config.milvus.port, 19531)
        self.assertEqual(config.milvus.db_name, "tenant_db")
        self.assertEqual(config.milvus.collection_name, "chunks_v1")
        self.assertEqual(config.milvus.vector_dim, 1024)
        self.assertEqual(config.embedding.api_base_url, "https://api.embedding.test/v1")
        self.assertEqual(config.embedding.timeout_ms, 2500)

    def test_rejects_non_milvus_vector_provider(self) -> None:
        env = {
            "VECTOR_DB_PROVIDER": "pgvector",
            "MILVUS_HOST": "localhost",
            "MILVUS_PORT": "19530",
            "MILVUS_DB_NAME": "default",
            "EMBEDDING_API_BASE_URL": "https://api.embedding.test/v1",
            "EMBEDDING_API_KEY": "test-key",
            "EMBEDDING_MODEL": "embed-mvp",
        }

        with self.assertRaises(ValueError):
            RetrievalConfig.from_env(env)


if __name__ == "__main__":
    unittest.main()
