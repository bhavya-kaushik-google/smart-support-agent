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

"""Unit tests for Async Background Memory Consolidation Service."""

import pytest
from app.memory_service import AsyncMemoryConsolidationService


@pytest.mark.asyncio
async def test_async_memory_consolidation(tmp_path):
    """Test asynchronous background consolidation and persistence of user profile."""
    service = AsyncMemoryConsolidationService(storage_path=str(tmp_path))

    turn_events = [
        {"author": "user", "text": "Can I get a refund for order ORD-1001?"},
        {"author": "tool", "name": "process_refund_tool", "status": "success", "amount": 35.0},
    ]

    profile = await service.consolidate_session_memory_async(
        session_id="test_session_1",
        user_id="CUST-901",
        turn_events=turn_events,
    )

    assert profile.customer_id == "CUST-901"
    assert profile.interaction_count >= 1
    assert profile.sentiment_trend == "Satisfied"
    assert "Refund successfully processed" in profile.recent_issues

    # Test disk reload
    reloaded_service = AsyncMemoryConsolidationService(storage_path=str(tmp_path))
    reloaded_prof = reloaded_service.get_profile("CUST-901")
    assert reloaded_prof.interaction_count == profile.interaction_count
