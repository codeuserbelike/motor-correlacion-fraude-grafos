"""CLI entrypoint for the AML & Fraud Graph Correlation Engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.charts import (
    plot_detection_metrics,
    plot_risk_distribution,
    plot_suspicious_network,
)
from src.data_generator import (
    BANK_NAME,
    REPORTING_THRESHOLD_COP,
    generate_synthetic_dataset,
)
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


def run_pipeline(
    output_dir: Path,
    charts_dir: Path,
    seed: int = 42,
    num_accounts: int = 420,
    target_transfers: int = 4500,
) -> dict[str, Any]:
    """Execute the full AML graph correlation pipeline and write artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    accounts_df, transfers_df = generate_synthetic_dataset(
        num_accounts=num_accounts,
        target_transfers=target_transfers,
        seed=seed,
    )
    graph = build_directed_graph(transfers_df)
    components = compute_connected_components(graph)

    rings, ring_accounts = detect_circular_rings(graph, min_len=3, max_len=5)
    smurf_hubs, smurf_accounts = detect_smurfing_hubs(
        transfers_df,
        threshold_cop=REPORTING_THRESHOLD_COP,
        min_senders=6,
        lower_band=0.75,
    )
    mules, mule_accounts = detect_mule_accounts(
        transfers_df,
        min_in_count=5,
        pass_through_min=0.85,
        max_dwell_hours=3.0,
    )

    seed_accounts = ring_accounts | smurf_accounts | mule_accounts
    risk_scores = propagate_risk_scores(
        graph,
        seed_accounts=seed_accounts,
        damping=0.65,
        iterations=12,
    )
    evaluation = evaluate_detections(
        accounts_df,
        ring_accounts=ring_accounts,
        smurfing_accounts=smurf_accounts,
        mule_accounts=mule_accounts,
    )

    benign_scores = [
        risk_scores.get(acc, 0.0)
        for acc in accounts_df.loc[accounts_df["is_suspicious"] == 0, "account_id"]
    ]
    susp_scores = [
        risk_scores.get(acc, 0.0)
        for acc in accounts_df.loc[accounts_df["is_suspicious"] == 1, "account_id"]
    ]

    chart_1 = plot_suspicious_network(
        rings=rings,
        smurf_hubs=smurf_hubs,
        mules=mules,
        transfers_df=transfers_df,
        output_path=charts_dir / "01_red_sospechosa_grafos.png",
    )
    chart_2 = plot_detection_metrics(
        evaluation=evaluation,
        output_path=charts_dir / "02_deteccion_por_tipologia_aml.png",
    )
    chart_3 = plot_risk_distribution(
        accounts_df=accounts_df,
        risk_scores=risk_scores,
        output_path=charts_dir / "03_distribucion_riesgo_propagado.png",
    )

    summary: dict[str, Any] = {
        "bank_name": BANK_NAME,
        "dataset": {
            "seed": seed,
            "total_accounts": int(len(accounts_df)),
            "total_transfers": int(len(transfers_df)),
            "total_volume_cop": round(float(transfers_df["amount_cop"].sum()), 2),
            "suspicious_ground_truth_accounts": int(accounts_df["is_suspicious"].sum()),
            "reporting_threshold_cop": REPORTING_THRESHOLD_COP,
        },
        "graph": {
            "nodes_active": int(len(graph["nodes"])),
            "num_components": int(components["num_components"]),
            "largest_component_size": int(components["largest_component_size"]),
            "isolated_nodes": int(components["isolated_nodes"]),
        },
        "detections": {
            "rings": rings,
            "ring_accounts_count": len(ring_accounts),
            "smurfing_hubs": smurf_hubs,
            "smurfing_hubs_count": len(smurf_accounts),
            "mules": mules,
            "mules_count": len(mule_accounts),
            "total_flagged_accounts": len(seed_accounts),
        },
        "risk_propagation": {
            "damping": 0.65,
            "iterations": 12,
            "benign_mean_score": round(sum(benign_scores) / max(len(benign_scores), 1), 2),
            "benign_max_score": round(max(benign_scores, default=0.0), 2),
            "suspicious_mean_score": round(sum(susp_scores) / max(len(susp_scores), 1), 2),
            "high_risk_accounts_ge_50": int(sum(1 for v in risk_scores.values() if v >= 50.0)),
        },
        "evaluation": evaluation,
    }

    json_path = output_dir / "resumen_grafos_aml.json"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    html_path = output_dir / "reporte_grafos_aml.html"
    generate_html_report(summary, [chart_1, chart_2, chart_3], html_path)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Motor de Correlación AML y Fraude con Grafos (Banco Andino Digital)"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("reports"),
        help="Directory for JSON summary and HTML executive report.",
    )
    parser.add_argument(
        "--charts-dir",
        type=Path,
        default=Path("docs/img"),
        help="Directory for generated PNG charts.",
    )
    args = parser.parse_args()

    summary = run_pipeline(output_dir=args.output_dir, charts_dir=args.charts_dir)
    ov = summary["evaluation"]["overall"]
    print(f"[{summary['bank_name']}] AML Graph Engine completed.")
    print(
        f"Accounts: {summary['dataset']['total_accounts']} | "
        f"Transfers: {summary['dataset']['total_transfers']} | "
        f"Components: {summary['graph']['num_components']}"
    )
    print(
        f"Detected -> Rings: {len(summary['detections']['rings'])} "
        f"({summary['detections']['ring_accounts_count']} accts), "
        f"Smurfing hubs: {summary['detections']['smurfing_hubs_count']}, "
        f"Mules: {summary['detections']['mules_count']}"
    )
    print(
        f"Overall -> Precision: {ov['precision']*100:.2f}% | "
        f"Recall: {ov['recall']*100:.2f}% | "
        f"F1: {ov['f1_score']*100:.2f}% | "
        f"FPR: {ov['fpr']*100:.2f}%"
    )


if __name__ == "__main__":
    main()
