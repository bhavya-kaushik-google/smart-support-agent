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

"""Unit tests for Persistent Vector Store and semantic search."""

import pytest
from app.vector_store import PersistentVectorStore, _compute_dense_vector, _cosine_similarity


def test_compute_dense_vector():
    """Test normalized dense vector generation."""
    v1 = _compute_dense_vector("return policy 30 days")
    v2 = _compute_dense_vector("return policy 30 days")
    v3 = _compute_dense_vector("completely different warranty hardware")

    assert len(v1) == 64
    assert _cosine_similarity(v1, v2) == pytest.approx(1.0, 0.001)
    assert _cosine_similarity(v1, v3) < 0.8


def test_vector_store_persistence(tmp_path):
    """Test creating, indexing, persisting, and querying vector store."""
    store = PersistentVectorStore(storage_path=str(tmp_path))
    assert len(store.documents) >= 5

    results = store.similarity_search("return window within 30 days")
    assert len(results) > 0
    assert results[0]["topic"] in ("return_window", "refund_eligibility", "approval_threshold")
    assert "30 days" in results[0]["policy_text"]

    # Test reloading from disk
    store2 = PersistentVectorStore(storage_path=str(tmp_path))
    assert len(store2.documents) == len(store.documents)
