from __future__ import annotations

import json
from dataclasses import dataclass

from .milvus_client import MilvusClient
from .types import RetrievalResultItem


@dataclass
class MilvusRepository:
    client: MilvusClient

    def ensure_collection(self) -> None:
        self.client.connect()
        self.client.ensure_collection()

    def upsert_chunks(self, chunks: list[dict]) -> None:
        payload: list[dict] = []
        for chunk in chunks:
            payload.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "doc_id": chunk["doc_id"],
                    "tenant_id": chunk["tenant_id"],
                    "permission_tags": json.dumps(chunk.get("permission_tags", []), ensure_ascii=True),
                    "vector": chunk["vector"],
                }
            )
        self.client.upsert(payload)

    def search(self, vector: list[float], tenant_id: str, permission_tags: list[str], top_k: int) -> list[RetrievalResultItem]:
        expr = self._build_expr(tenant_id)
        raw_items = self.client.search(
            vector=vector,
            top_k=top_k,
            expr=expr,
            output_fields=["doc_id", "chunk_id", "tenant_id", "permission_tags"],
        )
        return [self._to_item(raw) for raw in raw_items if self._passes_acl(raw, tenant_id, permission_tags)]

    @staticmethod
    def _build_expr(tenant_id: str) -> str:
        safe_tenant_id = tenant_id.replace('"', "")
        return f'tenant_id == "{safe_tenant_id}"'

    @staticmethod
    def _parse_tags(raw_tags: str | list[str] | None) -> list[str]:
        if raw_tags is None:
            return []
        if isinstance(raw_tags, list):
            return [str(tag) for tag in raw_tags]
        if isinstance(raw_tags, str):
            stripped = raw_tags.strip()
            if not stripped:
                return []
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                return [tag.strip() for tag in stripped.split(",") if tag.strip()]
            if isinstance(parsed, list):
                return [str(tag) for tag in parsed]
        return []

    def _to_item(self, raw: dict) -> RetrievalResultItem:
        tags = self._parse_tags(raw.get("permission_tags"))
        return RetrievalResultItem(
            doc_id=str(raw.get("doc_id", "")),
            chunk_id=str(raw.get("chunk_id", "")),
            score=float(raw.get("score", 0.0)),
            tenant_id=str(raw.get("tenant_id", "")),
            permission_tags=tags,
        )

    def _passes_acl(self, raw: dict, tenant_id: str, permission_tags: list[str]) -> bool:
        item_tenant_id = str(raw.get("tenant_id", ""))
        if item_tenant_id != tenant_id:
            return False

        required_tags = set(permission_tags)
        if not required_tags:
            return True

        item_tags = set(self._parse_tags(raw.get("permission_tags")))
        return bool(item_tags.intersection(required_tags))
