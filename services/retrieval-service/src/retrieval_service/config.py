from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from embedding_provider import EmbeddingConfig


@dataclass(frozen=True)
class MilvusConfig:
    host: str
    port: int
    db_name: str
    collection_name: str = "rag_chunks"
    vector_dim: int = 1536

    @property
    def uri(self) -> str:
        return f"http://{self.host}:{self.port}"


@dataclass(frozen=True)
class RetrievalConfig:
    log_level: str
    vector_db_provider: str
    milvus: MilvusConfig
    embedding: EmbeddingConfig

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "RetrievalConfig":
        vector_db_provider = env.get("VECTOR_DB_PROVIDER", "milvus").lower()
        if vector_db_provider != "milvus":
            raise ValueError("VECTOR_DB_PROVIDER must be 'milvus' for this service")

        milvus_host = env.get("MILVUS_HOST")
        milvus_port = env.get("MILVUS_PORT")
        milvus_db_name = env.get("MILVUS_DB_NAME")
        if not milvus_host or not milvus_port or not milvus_db_name:
            raise ValueError("MILVUS_HOST, MILVUS_PORT and MILVUS_DB_NAME are required")

        milvus = MilvusConfig(
            host=milvus_host,
            port=int(milvus_port),
            db_name=milvus_db_name,
            collection_name=env.get("MILVUS_COLLECTION_NAME", "rag_chunks"),
            vector_dim=int(env.get("EMBEDDING_VECTOR_DIM", "1536")),
        )

        embedding = EmbeddingConfig.from_env(env)

        return cls(
            log_level=env.get("LOG_LEVEL", "INFO"),
            vector_db_provider=vector_db_provider,
            milvus=milvus,
            embedding=embedding,
        )
