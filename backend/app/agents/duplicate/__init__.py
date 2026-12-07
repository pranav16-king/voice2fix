"""Duplicate Clustering Agent (Agent 4): Zero Silent Drops Linking, Merging, and Splitting."""

from app.core.llm import get_llm_client

from .agent import (
    create_singleton_incident,
    evaluate_duplicates,
    merge_incidents,
    notify_incident_members,
    recompute_incident_counts,
    split_incident_member,
    verify_zero_silent_drops,
)

__all__ = [
    "create_singleton_incident",
    "evaluate_duplicates",
    "get_llm_client",
    "merge_incidents",
    "notify_incident_members",
    "recompute_incident_counts",
    "split_incident_member",
    "verify_zero_silent_drops",
]
