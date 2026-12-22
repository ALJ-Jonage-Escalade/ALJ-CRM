"""The judges table (plans/judges.md) is replicated to Firestore, and follows a renumbered member."""

from __future__ import annotations

from infrastructure.firestore.cloud_sync.common import REFERENCES, TRACKED_TABLES


def test_judges_are_replicated_and_follow_renumbered_members() -> None:
    assert "judges" in TRACKED_TABLES
    assert ("judges", "user_id") in REFERENCES["users"]
