"""Predictive SLA Agent (Agent 5): Survival Breach Forecaster, Alerts, and Bottlenecks."""

from app.core.llm import get_llm_client

from .agent import (
    assess_ticket_risk,
    compute_duration_baselines,
    detect_recurrence_hotspots,
    generate_bottleneck_insights,
    run_backtest,
    run_predictive_scan,
)

__all__ = [
    "assess_ticket_risk",
    "compute_duration_baselines",
    "detect_recurrence_hotspots",
    "generate_bottleneck_insights",
    "get_llm_client",
    "run_backtest",
    "run_predictive_scan",
]
