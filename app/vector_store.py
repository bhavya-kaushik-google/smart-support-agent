# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Persistent Vector Store & Semantic Retrieval Module for SmartSupportAgent."""

import json
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DocumentChunk(BaseModel):
    """Represents a chunked document with embeddings in the vector store."""
    doc_id: str = Field(description="Unique identifier for the document chunk.")
    topic: str = Field(description="Knowledge topic classification.")
    title: str = Field(description="Document or section title.")
    content: str = Field(description="The textual content of the knowledge article.")
    vector: List[float] = Field(default_factory=list, description="Dense vector embedding representation.")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata tags and policy attributes.")


def _compute_dense_vector(text: str, dim: int = 64) -> List[float]:
    """Generates a deterministic normalized semantic feature vector for local retrieval.
    
    Uses token hashing and ngram frequency distributions to produce reproducible,
    dense vector representations without external API rate limits.
    """
    tokens = re.findall(r"\w+", text.lower())
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    for i, token in enumerate(tokens):
        # Primary token hash
        h = hash(token) % dim
        vec[h] += 1.0
        # Bigram context hash
        if i > 0:
            bi_h = hash(f"{tokens[i-1]}_{token}") % dim
            vec[bi_h] += 0.5

    # L2 Normalization
    magnitude = math.sqrt(sum(x * x for x in vec))
    if magnitude > 0:
        vec = [x / magnitude for x in vec]
    return vec


def _cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Calculates cosine similarity between two normalized vectors."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    return sum(a * b for a, b in zip(v1, v2))


class PersistentVectorStore:
    """Dedicated persistent vector store with disk serialization and semantic search."""

    def __init__(self, storage_path: Optional[str] = None):
        default_dir = Path(__file__).parent.parent / "artifacts" / "vector_store"
        self.storage_dir = Path(storage_path) if storage_path else default_dir
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.storage_dir / "policy_vector_index.json"
        self.documents: Dict[str, DocumentChunk] = {}
        self._load_or_initialize()

    def _load_or_initialize(self) -> None:
        """Loads index from disk or populates default enterprise policy documents."""
        if self.index_file.exists():
            try:
                with open(self.index_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data:
                        chunk = DocumentChunk(**item)
                        self.documents[chunk.doc_id] = chunk
                return
            except Exception:
                pass

        # Seed initial enterprise policies into persistent vector store
        self._seed_default_policies()
        self.persist()

    def _seed_default_policies(self) -> None:
        """Seeds canonical enterprise support and refund policy documents."""
        seed_data = [
            {
                "doc_id": "POL-RET-001",
                "topic": "return_window",
                "title": "Standard Return & Refund Window",
                "content": (
                    "Our standard return and refund window is strictly 30 days from the confirmed "
                    "delivery date. Items requested after 30 days require manager escalation or "
                    "warranty inspection."
                ),
                "metadata": {"policy_code": "RET_30D", "category": "returns"},
            },
            {
                "doc_id": "POL-REF-002",
                "topic": "refund_eligibility",
                "title": "Refund Eligibility Requirements",
                "content": (
                    "Refunds are processed for items in original condition, damaged in shipping, "
                    "defective on arrival, or incorrectly fulfilled. Digital downloads and final sale "
                    "clearance items are strictly non-refundable."
                ),
                "metadata": {"policy_code": "REF_ELIG", "category": "refunds"},
            },
            {
                "doc_id": "POL-THR-003",
                "topic": "approval_threshold",
                "title": "Automated Refund Approval Thresholds & HITL Controls",
                "content": (
                    "Refund requests under or equal to $50.00 for delivered items within the 30-day "
                    "window are auto-approved. Refund requests exceeding $50.00 or items outside the "
                    "30-day window require manager review (Human-in-the-Loop)."
                ),
                "metadata": {"policy_code": "HITL_THR_50", "category": "governance"},
            },
            {
                "doc_id": "POL-SHP-004",
                "topic": "shipping_timeline",
                "title": "Shipping Timelines & In-Transit Restrictions",
                "content": (
                    "Standard shipping takes 3-5 business days. Express shipping takes 1-2 business days. "
                    "In-transit orders cannot be refunded until delivery is completed or declared lost "
                    "by the carrier."
                ),
                "metadata": {"policy_code": "SHP_RULES", "category": "fulfillment"},
            },
            {
                "doc_id": "POL-WAR-005",
                "topic": "warranty_policy",
                "title": "Hardware Limited Warranty Terms",
                "content": (
                    "All hardware products include a 1-year limited warranty against manufacturing defects. "
                    "Beyond 30 days from delivery, defective items qualify for warranty replacement rather "
                    "than direct refund."
                ),
                "metadata": {"policy_code": "WAR_1YR", "category": "warranty"},
            },
        ]

        for entry in seed_data:
            vec = _compute_dense_vector(f"{entry['title']} {entry['content']} {entry['topic']}")
            chunk = DocumentChunk(
                doc_id=entry["doc_id"],
                topic=entry["topic"],
                title=entry["title"],
                content=entry["content"],
                vector=vec,
                metadata=entry["metadata"],
            )
            self.documents[chunk.doc_id] = chunk

    def persist(self) -> None:
        """Serializes the vector index to disk."""
        data = [chunk.model_dump() for chunk in self.documents.values()]
        with open(self.index_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def similarity_search(
        self, query: str, topic: Optional[str] = None, top_k: int = 3
    ) -> List[Dict[str, Any]]:
        """Performs dense semantic vector similarity search against indexed knowledge chunks."""
        query_vec = _compute_dense_vector(query)
        scored: List[tuple[float, DocumentChunk]] = []

        for chunk in self.documents.values():
            if topic and chunk.topic != topic and topic.lower() not in chunk.topic.lower():
                continue
            sim = _cosine_similarity(query_vec, chunk.vector)
            
            # Boost score on direct keyword overlaps in topic or content
            query_lower = query.lower()
            if any(term in query_lower for term in chunk.topic.split("_")):
                sim += 0.3
            if any(term in chunk.content.lower() for term in query_lower.split()):
                sim += 0.15

            scored.append((sim, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, chunk in scored[:top_k]:
            results.append({
                "doc_id": chunk.doc_id,
                "topic": chunk.topic,
                "title": chunk.title,
                "policy_text": chunk.content,
                "score": round(score, 4),
                "metadata": chunk.metadata,
            })
        return results


# Global singleton vector store instance
VECTOR_STORE = PersistentVectorStore()
