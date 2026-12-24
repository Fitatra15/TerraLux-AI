"""Mission 1.9 — Research & Development package: experiment registry, dataset manifest,
rules-v3 backtesting and CV model-card governance.
"""
from app.rd.registry import (
    register_experiment, list_experiments, get_experiment, REGISTRY_FILENAME,
)
from app.rd.datasets import build_dataset_manifest, sha256_file, scan_text_pii
from app.rd.backtest import run_rules_v3_backtest
from app.rd.card import ensure_leaf_model_card, MODEL_CARD_PATH, validate_model_card

__all__ = [
    "register_experiment", "list_experiments", "get_experiment", "REGISTRY_FILENAME",
    "build_dataset_manifest", "sha256_file", "scan_text_pii",
    "run_rules_v3_backtest", "ensure_leaf_model_card", "MODEL_CARD_PATH", "validate_model_card",
]
