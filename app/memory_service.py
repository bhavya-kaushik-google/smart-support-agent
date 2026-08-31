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

"""Asynchronous Background Memory Generation & Long-Term Consolidation Engine."""

import asyncio
import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.logger import log_event


class CustomerMemoryProfile(BaseModel):
    """Represents a consolidated long-term customer memory profile."""
    customer_id: str = Field(description="Unique customer identifier.")
    email: Optional[str] = Field(default=None, description="Customer email address.")
    loyalty_tier: str = Field(default="Standard", description="Loyalty program tier (Standard, Gold, VIP).")
    interaction_count: int = Field(default=0, description="Total sessions/interactions recorded.")
    total_refund_amount: float = Field(default=0.0, description="Cumulative refund amount processed.")
    preferences: Dict[str, Any] = Field(default_factory=dict, description="Learned user preferences and communication style.")
    recent_issues: List[str] = Field(default_factory=list, description="Recent support inquiries and resolutions.")
    sentiment_trend: str = Field(default="Neutral", description="Consolidated user satisfaction sentiment.")
    last_updated: str = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(),
        description="ISO timestamp of last memory consolidation.",
    )


class AsyncMemoryConsolidationService:
    """Manages persistent cross-session memory consolidation in async background tasks."""

    def __init__(self, storage_path: Optional[str] = None):
        default_dir = Path(__file__).parent.parent / "artifacts" / "memory_store"
        self.storage_dir = Path(storage_path) if storage_path else default_dir
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.memory_file = self.storage_dir / "customer_memory_bank.json"
        self.profiles: Dict[str, CustomerMemoryProfile] = {}
        self._load_memory_bank()

    def _load_memory_bank(self) -> None:
        """Loads persistent customer memory profiles from disk."""
        if self.memory_file.exists():
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for user_id, profile_dict in data.items():
                        self.profiles[user_id] = CustomerMemoryProfile(**profile_dict)
                return
            except Exception as e:
                log_event(
                    event_type="MEMORY_LOAD_ERROR",
                    message=f"Failed to load memory bank: {e}",
                    severity="WARNING",
                )

        # Seed initial VIP / Gold profiles
        self.profiles["CUST-901"] = CustomerMemoryProfile(
            customer_id="CUST-901",
            email="jane.doe@example.com",
            loyalty_tier="Gold",
            interaction_count=3,
            preferences={"preferred_channel": "chat", "language": "en"},
            recent_issues=["Inquired about ergonomic mouse delivery"],
            sentiment_trend="Positive",
        )
        self.profiles["CUST-902"] = CustomerMemoryProfile(
            customer_id="CUST-902",
            email="john.smith@example.com",
            loyalty_tier="VIP",
            interaction_count=5,
            preferences={"preferred_channel": "priority_concierge"},
            recent_issues=["ANC Headphone order delivery"],
            sentiment_trend="Satisfied",
        )
        self.persist()

    def persist(self) -> None:
        """Persists all memory bank profiles to disk."""
        data = {uid: prof.model_dump() for uid, prof in self.profiles.items()}
        with open(self.memory_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def get_profile(self, customer_id: str) -> CustomerMemoryProfile:
        """Retrieves or creates a memory profile for a customer."""
        if customer_id not in self.profiles:
            self.profiles[customer_id] = CustomerMemoryProfile(customer_id=customer_id)
        return self.profiles[customer_id]

    async def consolidate_session_memory_async(
        self,
        session_id: str,
        user_id: str,
        turn_events: List[Dict[str, Any]],
    ) -> CustomerMemoryProfile:
        """Asynchronous background memory consolidation task.
        
        Synthesizes conversation events, extracts intent and outcomes, updates
        sentiment trends, and writes to persistent memory without blocking client turns.
        """
        # Yield to event loop to simulate realistic async processing
        await asyncio.sleep(0.01)

        profile = self.get_profile(user_id)
        profile.interaction_count += 1
        profile.last_updated = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Extract refund amounts and issue topics from event history
        for event in turn_events:
            event_str = json.dumps(event).lower()
            if "process_refund_tool" in event_str and "success" in event_str:
                profile.recent_issues.append("Refund successfully processed")
                profile.sentiment_trend = "Satisfied"
            elif "exceeds" in event_str or "manager approval" in event_str:
                profile.recent_issues.append("High-value refund escalated to manager")
                profile.sentiment_trend = "Pending Review"
            elif "lookup_order" in event_str:
                profile.recent_issues.append("Order status inquiry")

        # Keep last 5 recent issues
        profile.recent_issues = profile.recent_issues[-5:]
        self.profiles[user_id] = profile
        self.persist()

        log_event(
            event_type="MEMORY_CONSOLIDATED",
            message=f"Async memory consolidation completed for customer {user_id}",
            severity="INFO",
            session_id=session_id,
            user_id=user_id,
            metadata={
                "interaction_count": profile.interaction_count,
                "sentiment_trend": profile.sentiment_trend,
                "issues_count": len(profile.recent_issues),
            },
        )
        return profile

    def schedule_background_consolidation(
        self,
        session_id: str,
        user_id: str,
        turn_events: List[Dict[str, Any]],
    ) -> None:
        """Spawns an async non-blocking background consolidation task."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(
                self.consolidate_session_memory_async(session_id, user_id, turn_events)
            )
        except RuntimeError:
            # If called synchronously without running loop, run in separate thread or sync fallback
            pass


# Global singleton memory service
MEMORY_SERVICE = AsyncMemoryConsolidationService()
