from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .config import MilvusConfig


class MilvusUnavailableError(Exception):
    pass


class MilvusAdapter(Protocol):
    def connect(self, config: MilvusConfig) -> None: ...

    def has_collection(self, collection_name: str) -> bool: ...

    def create_collection(self, collection_name: str, vector_dim: int) -> None: ...

    def upsert(self, collection_name: str, rows: list[dict[str, Any]]) -> None: ...

    def search(
        self,
        collection_name: str,
        vector: list[float],
        top_k: int,
        expr: str,
        output_fields: list[str],
    ) -> list[dict[str, Any]]: ...


class PymilvusAdapter:
    def __init__(self):
        self._connected = False
        self._alias = "default"

    def connect(self, config: MilvusConfig) -> None:
        try:
            from pymilvus import connections
        except Exception as exc:  # pragma: no cover - depends on runtime env
            raise MilvusUnavailableError(f"pymilvus unavailable: {exc}") from exc

        try:
            connections.connect(
                alias=self._alias,
                host=config.host,
                port=str(config.port),
                db_name=config.db_name,
            )
            self._connected = True
        except Exception as exc:
            raise MilvusUnavailableError(f"milvus connect failed: {exc}") from exc

    def has_collection(self, collection_name: str) -> bool:
        if not self._connected:
            raise MilvusUnavailableError("milvus client not connected")
        try:
            from pymilvus import utility

            return bool(utility.has_collection(collection_name, using=self._alias))
        except Exception as exc:
            raise MilvusUnavailableError(f"milvus check collection failed: {exc}") from exc

    def create_collection(self, collection_name: str, vector_dim: int) -> None:
        if not self._connected:
            raise MilvusUnavailableError("milvus client not connected")

        try:
            from pymilvus import Collection, CollectionSchema, DataType, FieldSchema

            fields = [
                FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=128, is_primary=True),
                FieldSchema(name="doc_id", dtype=DataType.VARCHAR, max_length=128),
                FieldSchema(name="tenant_id", dtype=DataType.VARCHAR, max_length=64),
                FieldSchema(name="permission_tags", dtype=DataType.VARCHAR, max_length=512),
                FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=vector_dim),
            ]
            schema = CollectionSchema(fields=fields, enable_dynamic_field=False)
            collection = Collection(name=collection_name, schema=schema, using=self._alias)
            collection.create_index(
                field_name="vector",
                index_params={"metric_type": "IP", "index_type": "AUTOINDEX", "params": {}},
            )
            collection.load()
        except Exception as exc:
            raise MilvusUnavailableError(f"milvus create collection failed: {exc}") from exc

    def upsert(self, collection_name: str, rows: list[dict[str, Any]]) -> None:
        if not self._connected:
            raise MilvusUnavailableError("milvus client not connected")

        try:
            from pymilvus import Collection

            collection = Collection(name=collection_name, using=self._alias)
            collection.upsert(rows)
            collection.flush()
        except Exception as exc:
            raise MilvusUnavailableError(f"milvus upsert failed: {exc}") from exc

    def search(
        self,
        collection_name: str,
        vector: list[float],
        top_k: int,
        expr: str,
        output_fields: list[str],
    ) -> list[dict[str, Any]]:
        if not self._connected:
            raise MilvusUnavailableError("milvus client not connected")

        try:
            from pymilvus import Collection

            collection = Collection(name=collection_name, using=self._alias)
            collection.load()
            results = collection.search(
                data=[vector],
                anns_field="vector",
                param={"metric_type": "IP", "params": {}},
                limit=top_k,
                expr=expr,
                output_fields=output_fields,
            )
            flattened: list[dict[str, Any]] = []
            for batch in results:
                for item in batch:
                    entity = item.entity
                    flattened.append(
                        {
                            "doc_id": entity.get("doc_id"),
                            "chunk_id": entity.get("chunk_id"),
                            "score": float(item.score),
                            "tenant_id": entity.get("tenant_id"),
                            "permission_tags": entity.get("permission_tags") or "",
                        }
                    )
            return flattened
        except Exception as exc:
            raise MilvusUnavailableError(f"milvus search failed: {exc}") from exc


@dataclass
class MilvusClient:
    config: MilvusConfig
    adapter: MilvusAdapter

    def connect(self) -> None:
        self.adapter.connect(self.config)

    def ensure_collection(self) -> None:
        if not self.adapter.has_collection(self.config.collection_name):
            self.adapter.create_collection(self.config.collection_name, self.config.vector_dim)

    def upsert(self, rows: list[dict[str, Any]]) -> None:
        self.adapter.upsert(self.config.collection_name, rows)

    def search(self, vector: list[float], top_k: int, expr: str, output_fields: list[str]) -> list[dict[str, Any]]:
        return self.adapter.search(self.config.collection_name, vector, top_k, expr, output_fields)
