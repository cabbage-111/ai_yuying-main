from __future__ import annotations

import os

from embedding_provider import OnlineEmbeddingProvider

from .config import RetrievalConfig
from .logging_utils import configure_logging, get_logger
from .milvus_client import MilvusClient, PymilvusAdapter
from .milvus_repository import MilvusRepository
from .pipeline import RetrievalPipeline
from .types import RetrievalRequest, RetrievalResponse


class RetrievalServiceApp:
    def __init__(self, config: RetrievalConfig):
        configure_logging(config.log_level)
        self._logger = get_logger(__name__)
        self._config = config

        embedding_provider = OnlineEmbeddingProvider(config.embedding)
        milvus_client = MilvusClient(config=config.milvus, adapter=PymilvusAdapter())
        self._repository = MilvusRepository(client=milvus_client)
        self._pipeline = RetrievalPipeline(
            embedding_provider=embedding_provider,
            milvus_repository=self._repository,
        )

    @classmethod
    def from_env(cls) -> "RetrievalServiceApp":
        config = RetrievalConfig.from_env(os.environ)
        return cls(config)

    @property
    def config(self) -> RetrievalConfig:
        return self._config

    def initialize(self) -> None:
        self._logger.info(
            "initializing retrieval service",
            extra={
                "trace_id": "-",
                "reason": f"milvus={self._config.milvus.host}:{self._config.milvus.port}/{self._config.milvus.db_name}",
            },
        )
        self._repository.ensure_collection()

    def retrieve(self, request: RetrievalRequest) -> RetrievalResponse:
        return self._pipeline.retrieve(request)
