"""Predictive SLA Agent (Agent 5): Survival Breach Forecaster, Alerts, and Bottlenecks."""

from app.core.llm import get_llm_client

from .agent import (
    assess_ticket_risk,
    build_predictive_summary,
    compute_duration_baselines,
    detect_recurrence_hotspots,
    generate_bottleneck_insights,
    run_backtest,
    run_predictive_scan,
)
from .hotspots import (
    analyze_recurring_hotspots,
    classify_episode_sequence,
    compare_burst_vs_recurring,
    review_hotspot_inspection,
)
from .pipeline import get_pipeline_status, run_full_prediction_pipeline
from .stats import (
    get_historical_profiles,
    invalidate_prediction_cache,
    normalize_locality,
    predict_recurrence_cohorts,
)

__all__ = [
    "analyze_recurring_hotspots",
    "assess_ticket_risk",
    "build_predictive_summary",
    "classify_episode_sequence",
    "compare_burst_vs_recurring",
    "compute_duration_baselines",
    "detect_recurrence_hotspots",
    "generate_bottleneck_insights",
    "get_historical_profiles",
    "get_llm_client",
    "get_pipeline_status",
    "invalidate_prediction_cache",
    "normalize_locality",
    "predict_recurrence_cohorts",
    "review_hotspot_inspection",
    "run_backtest",
    "run_full_prediction_pipeline",
    "run_predictive_scan",
]
