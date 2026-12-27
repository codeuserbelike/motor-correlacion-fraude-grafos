"""Unit and integration tests for the AML & Fraud Graph Correlation Engine."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pandas as pd

from main import run_pipeline
from src.data_generator import REPORTING_THRESHOLD_COP, generate_synthetic_dataset
from src.graph_engine import (
    build_directed_graph,
    compute_connected_components,
    detect_circular_rings,
    detect_mule_accounts,
    detect_smurfing_hubs,
    evaluate_detections,
    propagate_risk_scores,
)
from src.html_report import generate_html_report

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_ring_detection_finds_all_injected_cycles() -> None:
    accounts_df, transfers_df = generate_synthetic_dataset(seed=42)
    graph = build_directed_graph(transfers_df)
    rings, ring_accounts = detect_circular_rings(graph, min_len=3, max_len=5)

    gt_ring = set(accounts_df.loc[accounts_df["typology"] == "ring_layering", "account_id"])
    assert len(rings) == 4
    assert ring_accounts == gt_ring


def test_smurfing_detection_excludes_benign_merchants() -> None:
    accounts_df, transfers_df = generate_synthetic_dataset(seed=42)
    hubs, smurf_accounts = detect_smurfing_hubs(
        transfers_df,
        threshold_cop=REPORTING_THRESHOLD_COP,
        min_senders=6,
        lower_band=0.75,
    )

    gt_smurf = set(accounts_df.loc[accounts_df["typology"] == "smurfing_fan_in", "account_id"])
    merchants = set(
        accounts_df.loc[accounts_df["edge_case"] == "benign_retail_merchant", "account_id"]
    )
    assert len(hubs) == 3
    assert smurf_accounts == gt_smurf
    assert smurf_accounts.isdisjoint(merchants)


def test_mule_detection_excludes_benign_payroll_hubs() -> None:
    accounts_df, transfers_df = generate_synthetic_dataset(seed=42)
    mules, mule_accounts = detect_mule_accounts(
        transfers_df,
        min_in_count=5,
        pass_through_min=0.85,
        max_dwell_hours=3.0,
    )

    gt_mule = set(accounts_df.loc[accounts_df["typology"] == "mule_passthrough", "account_id"])
    payroll = set(
        accounts_df.loc[accounts_df["edge_case"] == "benign_payroll_hub", "account_id"]
    )
    assert len(mules) == 4
    assert mule_accounts == gt_mule
    assert mule_accounts.isdisjoint(payroll)


def test_risk_propagation_bounds_and_anchor_behavior() -> None:
    _, transfers_df = generate_synthetic_dataset(seed=42)
    graph = build_directed_graph(transfers_df)
    _, ring_accounts = detect_circular_rings(graph, min_len=3, max_len=5)

    scores = propagate_risk_scores(graph, seed_accounts=ring_accounts, damping=0.65, iterations=12)
    assert len(scores) == len(graph["nodes"])
    for val in scores.values():
        assert 0.0 <= val <= 100.0
    for acc in ring_accounts:
        assert scores[acc] == 100.0


def test_connected_components_covers_all_active_nodes() -> None:
    sample_df = pd.DataFrame(
        [
            {"tx_id": "T1", "timestamp": "2026-01-01 10:00", "source_account": "A", "target_account": "B", "amount_cop": 1000.0},
            {"tx_id": "T2", "timestamp": "2026-01-01 11:00", "source_account": "B", "target_account": "C", "amount_cop": 1000.0},
            {"tx_id": "T3", "timestamp": "2026-01-01 12:00", "source_account": "D", "target_account": "E", "amount_cop": 2000.0},
        ]
    )
    graph = build_directed_graph(sample_df)
    comp = compute_connected_components(graph)

    assert comp["num_components"] == 2
    assert comp["largest_component_size"] == 3
    flattened = [node for group in comp["components"] for node in group]
    assert set(flattened) == {"A", "B", "C", "D", "E"}


def test_full_pipeline_metrics_and_artifacts(tmp_path: Path) -> None:
    out_dir = tmp_path / "reports"
    charts_dir = tmp_path / "img"
    summary = run_pipeline(output_dir=out_dir, charts_dir=charts_dir, seed=42)

    json_file = out_dir / "resumen_grafos_aml.json"
    html_file = out_dir / "reporte_grafos_aml.html"
    assert json_file.exists()
    assert html_file.exists()

    loaded = json.loads(json_file.read_text(encoding="utf-8"))
    ov = loaded["evaluation"]["overall"]
    assert ov["precision"] >= 0.90
    assert ov["recall"] >= 0.90
    assert ov["f1_score"] >= 0.90
    assert loaded["evaluation"]["benign_edge_cases"]["false_positives"] == 0
    assert summary["dataset"]["total_accounts"] == 420


def test_html_report_escapes_dynamic_strings(tmp_path: Path) -> None:
    payload = "<script>alert('xss')</script>"
    fake_summary = {
        "bank_name": payload,
        "dataset": {
            "seed": 42,
            "total_accounts": 10,
            "total_transfers": 20,
        },
        "graph": {"num_components": 1},
        "detections": {
            "rings": [
                {
                    "ring_id": payload,
                    "length": 3,
                    "nodes": ["A", "B", "C"],
                    "total_volume_cop": 1_000_000.0,
                    "span_hours": 1.0,
                    "consistency_ratio": 0.95,
                }
            ],
            "smurfing_hubs": [],
            "mules": [],
        },
        "evaluation": {
            "overall": {"tp": 0, "fp": 0, "fn": 0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0, "fpr": 0.0},
            "by_typology": {
                "ring_layering": {"tp": 0, "fp": 0, "fn": 0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0},
                "smurfing_fan_in": {"tp": 0, "fp": 0, "fn": 0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0},
                "mule_passthrough": {"tp": 0, "fp": 0, "fn": 0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0},
            },
            "benign_edge_cases": {"total": 0, "false_positives": 0},
        },
    }
    out_file = tmp_path / "report.html"
    generate_html_report(fake_summary, [], out_file)
    content = out_file.read_text(encoding="utf-8")

    assert "<script>alert('xss')</script>" not in content
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;" in content


def test_no_assert_statements_in_production_code() -> None:
    targets = list((PROJECT_ROOT / "src").glob("*.py")) + [PROJECT_ROOT / "main.py"]
    for file_path in targets:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        assert_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]
        assert not assert_nodes, f"Found assert statement in {file_path}"
