"""Dark-theme high-DPI visualizations for the AML & Fraud Graph Correlation Engine."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BG_DARK = "#0f172a"
PANEL_DARK = "#1e293b"
GRID_COLOR = "#334155"
TEXT_LIGHT = "#f8fafc"
TEXT_MUTED = "#94a3b8"

COLOR_RING = "#f43f5e"
COLOR_SMURF = "#f59e0b"
COLOR_MULE = "#a855f7"
COLOR_NEIGHBOR = "#38bdf8"
COLOR_BENIGN = "#10b981"
COLOR_PRECISION = "#38bdf8"
COLOR_RECALL = "#10b981"
COLOR_F1 = "#f59e0b"


def _apply_dark_style(ax: plt.Axes) -> None:
    ax.set_facecolor(PANEL_DARK)
    ax.tick_params(colors=TEXT_MUTED, labelsize=9)
    for spine in ax.spines.values():
        spine.set_color(GRID_COLOR)
    ax.xaxis.label.set_color(TEXT_LIGHT)
    ax.yaxis.label.set_color(TEXT_LIGHT)
    ax.title.set_color(TEXT_LIGHT)


def plot_suspicious_network(
    rings: list[dict[str, Any]],
    smurf_hubs: list[dict[str, Any]],
    mules: list[dict[str, Any]],
    transfers_df: pd.DataFrame,
    output_path: Path,
) -> Path:
    """Render a structured network subgraph of the 3 detected AML typologies."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13.5, 8.2), dpi=180)
    fig.patch.set_facecolor(BG_DARK)
    ax.set_facecolor(BG_DARK)
    ax.axis("off")

    # Section divider boxes for crisp readability
    zones = [
        (0.3, 4.9, 13.4, 3.6, "Capa 1: Anillos Circulares de Estratificación (Layering)", COLOR_RING),
        (0.3, 0.4, 6.4, 4.1, "Capa 2: Concentradores de Pitufeo (Smurfing Fan-In)", COLOR_SMURF),
        (7.1, 0.4, 6.6, 4.1, "Capa 3: Cuentas Mula de Paso Rápido (Pass-Through)", COLOR_MULE),
    ]
    for x, y, w, h, title, color in zones:
        rect = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.12,rounding_size=0.2",
            facecolor=PANEL_DARK,
            edgecolor=color,
            linewidth=1.3,
            alpha=0.88,
        )
        ax.add_patch(rect)
        ax.text(
            x + 0.25,
            y + h - 0.30,
            title,
            color=color,
            fontsize=10.5,
            fontweight="bold",
            va="top",
        )

    # 1. Draw Circular Rings in top zone
    n_rings = max(len(rings), 1)
    ring_xs = np.linspace(2.0, 12.0, n_rings)
    for idx, ring in enumerate(rings):
        cx, cy = float(ring_xs[idx]), 6.55
        radius = 0.92
        nodes = ring["nodes"]
        k = len(nodes)
        coords = []
        for i in range(k):
            angle = math.pi / 2 - (2 * math.pi * i / k)
            coords.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))

        for i in range(k):
            x1, y1 = coords[i]
            x2, y2 = coords[(i + 1) % k]
            ax.annotate(
                "",
                xy=(x2, y2),
                xytext=(x1, y1),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color=COLOR_RING,
                    lw=1.7,
                    shrinkA=14,
                    shrinkB=14,
                    alpha=0.92,
                ),
            )

        for (nx, ny), node_id in zip(coords, nodes):
            ax.scatter([nx], [ny], s=500, color=COLOR_RING, edgecolor=TEXT_LIGHT, lw=1.1, zorder=5)
            short_id = node_id.replace("CTA-", "")
            ax.text(nx, ny, short_id, color=TEXT_LIGHT, fontsize=6.4, fontweight="bold", ha="center", va="center", zorder=6)

        vol_m = ring["total_volume_cop"] / 1e6
        ax.text(
            cx,
            5.18,
            f"{ring['ring_id']}  |  k={k}  |  ${vol_m:.1f}M COP",
            color=TEXT_MUTED,
            fontsize=7.6,
            ha="center",
            va="bottom",
        )

    # 2. Draw Smurfing Hubs in bottom-left zone
    n_hubs = max(len(smurf_hubs), 1)
    hub_xs = np.linspace(1.5, 5.5, n_hubs)
    for idx, hub in enumerate(smurf_hubs):
        hx, hy = float(hub_xs[idx]), 1.95
        hub_id = hub["account_id"]
        sub_df = transfers_df[
            (transfers_df["target_account"] == hub_id)
            & (transfers_df["amount_cop"] >= 7_500_000.0)
            & (transfers_df["amount_cop"] < 10_000_000.0)
        ]
        senders = sorted(sub_df["source_account"].unique())[:10]
        for s_idx, _ in enumerate(senders):
            ang = math.radians(195 - (210 * s_idx / max(len(senders) - 1, 1)))
            sx = hx + 0.78 * math.cos(ang)
            sy = hy + 0.95 * math.sin(ang)
            ax.annotate(
                "",
                xy=(hx, hy),
                xytext=(sx, sy),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color=COLOR_NEIGHBOR,
                    lw=1.0,
                    alpha=0.55,
                    shrinkA=5,
                    shrinkB=15,
                ),
            )
            ax.scatter([sx], [sy], s=42, color=COLOR_NEIGHBOR, alpha=0.82, zorder=4)

        ax.scatter([hx], [hy], s=660, color=COLOR_SMURF, edgecolor=TEXT_LIGHT, lw=1.2, zorder=5)
        ax.text(hx, hy, hub_id.replace("CTA-", ""), color=BG_DARK, fontsize=6.6, fontweight="bold", ha="center", va="center", zorder=6)
        vol_m = hub["peak_total_cop"] / 1e6
        ax.text(
            hx,
            0.72,
            f"{hub_id}\n{hub['peak_senders']} remit. | ${vol_m:.1f}M",
            color=TEXT_MUTED,
            fontsize=7.3,
            ha="center",
            va="bottom",
        )

    # 3. Draw Mule Pass-Through accounts in bottom-right zone
    n_mules = max(len(mules), 1)
    mule_xs = np.linspace(8.15, 12.65, n_mules)
    for idx, mule in enumerate(mules):
        mx, my = float(mule_xs[idx]), 2.15
        m_id = mule["account_id"]
        in_srcs = sorted(transfers_df[transfers_df["target_account"] == m_id]["source_account"].unique())[:6]
        out_dsts = sorted(transfers_df[transfers_df["source_account"] == m_id]["target_account"].unique())[:3]

        for s_idx, _ in enumerate(in_srcs):
            sy = my + np.linspace(0.95, -0.70, len(in_srcs))[s_idx] if len(in_srcs) > 1 else my
            sx = mx - 0.56
            ax.annotate(
                "",
                xy=(mx, my),
                xytext=(sx, sy),
                arrowprops=dict(arrowstyle="-|>", color=COLOR_NEIGHBOR, lw=0.95, alpha=0.55, shrinkA=5, shrinkB=14),
            )
            ax.scatter([sx], [sy], s=36, color=COLOR_NEIGHBOR, alpha=0.80, zorder=4)

        for d_idx, _ in enumerate(out_dsts):
            dy = my + np.linspace(0.60, -0.60, len(out_dsts))[d_idx] if len(out_dsts) > 1 else my
            dx = mx + 0.56
            ax.annotate(
                "",
                xy=(dx, dy),
                xytext=(mx, my),
                arrowprops=dict(arrowstyle="-|>", color=COLOR_MULE, lw=1.15, alpha=0.82, shrinkA=14, shrinkB=5),
            )
            ax.scatter([dx], [dy], s=42, color="#f472b6", alpha=0.85, zorder=4)

        ax.scatter([mx], [my], s=620, color=COLOR_MULE, edgecolor=TEXT_LIGHT, lw=1.2, zorder=5)
        ax.text(mx, my, m_id.replace("CTA-", ""), color=TEXT_LIGHT, fontsize=6.4, fontweight="bold", ha="center", va="center", zorder=6)
        ax.text(
            mx,
            0.72,
            f"{m_id}\n{mule['pass_through_ratio']*100:.0f}% | {mule['median_dwell_hours']:.1f}h",
            color=TEXT_MUTED,
            fontsize=7.3,
            ha="center",
            va="bottom",
        )

    # Legend in header area
    legend_handles = [
        mpatches.Patch(color=COLOR_RING, label="Anillos (Layering)"),
        mpatches.Patch(color=COLOR_SMURF, label="Hubs Pitufeo (Smurfing)"),
        mpatches.Patch(color=COLOR_MULE, label="Cuentas Mula (Pass-Through)"),
        mpatches.Patch(color=COLOR_NEIGHBOR, label="Remitentes / Orígenes conectados"),
        mpatches.Patch(color="#f472b6", label="Nodos destino (Cash-Out)"),
    ]
    ax.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.995),
        ncol=5,
        frameon=False,
        labelcolor=TEXT_LIGHT,
        fontsize=8.2,
    )

    fig.suptitle(
        "Subgrafo de Tipologías Sospechosas Detectadas — Banco Andino Digital",
        color=TEXT_LIGHT,
        fontsize=14.5,
        fontweight="bold",
        y=0.975,
    )
    ax.set_xlim(0.0, 14.0)
    ax.set_ylim(0.15, 9.25)

    plt.tight_layout(rect=(0.0, 0.0, 1.0, 0.94))
    fig.savefig(output_path, facecolor=BG_DARK, dpi=180)
    plt.close(fig)
    return output_path


def plot_detection_metrics(
    evaluation: dict[str, Any],
    output_path: Path,
) -> Path:
    """Render grouped bar chart of Precision, Recall, and F1 by typology."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    by_typ = evaluation["by_typology"]
    overall = evaluation["overall"]

    categories = [
        "Anillos\n(Layering)",
        "Pitufeo\n(Smurfing Fan-In)",
        "Mulas\n(Pass-Through)",
        "Global\n(Motor Completo)",
    ]
    metrics_list = [
        by_typ["ring_layering"],
        by_typ["smurfing_fan_in"],
        by_typ["mule_passthrough"],
        overall,
    ]

    precision = [m["precision"] * 100 for m in metrics_list]
    recall = [m["recall"] * 100 for m in metrics_list]
    f1_scores = [m["f1_score"] * 100 for m in metrics_list]

    x = np.arange(len(categories))
    width = 0.25

    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=180)
    fig.patch.set_facecolor(BG_DARK)
    _apply_dark_style(ax)

    b1 = ax.bar(x - width, precision, width, label="Precisión (%)", color=COLOR_PRECISION, edgecolor=BG_DARK, lw=0.6)
    b2 = ax.bar(x, recall, width, label="Recall (%)", color=COLOR_RECALL, edgecolor=BG_DARK, lw=0.6)
    b3 = ax.bar(x + width, f1_scores, width, label="F1-Score (%)", color=COLOR_F1, edgecolor=BG_DARK, lw=0.6)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                h + 1.4,
                f"{h:.1f}%",
                ha="center",
                va="bottom",
                color=TEXT_LIGHT,
                fontsize=8.2,
                fontweight="bold",
            )

    ax.set_ylim(0, 114)
    ax.set_xticks(x)
    ax.set_xticklabels(categories, color=TEXT_LIGHT, fontsize=9.8)
    ax.set_ylabel("Porcentaje (%)", fontsize=10.5)
    ax.set_title("Desempeño de Detección AML por Tipología de Grafo", fontsize=13, fontweight="bold", pad=14)
    ax.grid(axis="y", color=GRID_COLOR, linestyle="--", alpha=0.45)
    ax.set_axisbelow(True)

    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=3,
        frameon=False,
        labelcolor=TEXT_LIGHT,
        fontsize=9.5,
    )

    edge = evaluation["benign_edge_cases"]
    fig.text(
        0.5,
        0.015,
        f"Falsos positivos en casos benignos borde (nóminas y comercios): {edge['false_positives']}/{edge['total']}  |  "
        f"FPR global: {overall['fpr']*100:.2f}%",
        ha="center",
        color=TEXT_MUTED,
        fontsize=8.8,
    )

    plt.tight_layout(rect=(0.0, 0.05, 1.0, 0.98))
    fig.savefig(output_path, facecolor=BG_DARK, dpi=180)
    plt.close(fig)
    return output_path


def plot_risk_distribution(
    accounts_df: pd.DataFrame,
    risk_scores: dict[str, float],
    output_path: Path,
) -> Path:
    """Render distribution of propagated risk scores for benign vs suspicious accounts."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df = accounts_df.copy()
    df["risk_score"] = df["account_id"].map(risk_scores).fillna(0.0)

    benign_scores = df.loc[df["is_suspicious"] == 0, "risk_score"].to_numpy()
    susp_scores = df.loc[df["is_suspicious"] == 1, "risk_score"].to_numpy()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.4), dpi=180, gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor(BG_DARK)

    # Panel 1: Histogram with log Y scale so both classes are visible
    _apply_dark_style(ax1)
    bins = np.linspace(0, 100, 21)
    ax1.hist(
        benign_scores,
        bins=bins,
        color=COLOR_BENIGN,
        alpha=0.72,
        edgecolor=BG_DARK,
        label=f"Benignas (n={len(benign_scores)})",
    )
    ax1.hist(
        susp_scores,
        bins=bins,
        color=COLOR_RING,
        alpha=0.88,
        edgecolor=BG_DARK,
        label=f"AML Confirmadas (n={len(susp_scores)})",
    )
    ax1.axvline(50.0, color=COLOR_SMURF, linestyle="--", linewidth=1.6, label="Umbral alerta alta (50 pts)")
    ax1.set_yscale("log")
    ax1.set_ylim(0.7, max(len(benign_scores), 100) * 1.4)
    ax1.set_xlabel("Puntaje de Riesgo Propagado (0 – 100)", fontsize=10)
    ax1.set_ylabel("Número de cuentas (escala log)", fontsize=10)
    ax1.set_title("Distribución Global de Riesgo Propagado", fontsize=11.8, fontweight="bold", pad=10)
    ax1.grid(axis="y", color=GRID_COLOR, linestyle="--", alpha=0.45)
    ax1.set_axisbelow(True)
    ax1.legend(
        frameon=True,
        facecolor=PANEL_DARK,
        edgecolor=GRID_COLOR,
        framealpha=0.94,
        labelcolor=TEXT_LIGHT,
        fontsize=8.3,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.98),
    )

    # Panel 2: Mean risk score by account segment
    _apply_dark_style(ax2)
    segments = [
        ("AML: Anillos", df[df["typology"] == "ring_layering"]["risk_score"], COLOR_RING),
        ("AML: Pitufeo", df[df["typology"] == "smurfing_fan_in"]["risk_score"], COLOR_SMURF),
        ("AML: Mulas", df[df["typology"] == "mule_passthrough"]["risk_score"], COLOR_MULE),
        ("Nóminas (borde)", df[df["edge_case"] == "benign_payroll_hub"]["risk_score"], COLOR_NEIGHBOR),
        ("Comercios (borde)", df[df["edge_case"] == "benign_retail_merchant"]["risk_score"], "#60a5fa"),
        ("Retail / SME", df[(df["is_suspicious"] == 0) & (df["edge_case"] == "none")]["risk_score"], COLOR_BENIGN),
    ]
    labels = [s[0] for s in segments]
    means = [float(s[1].mean()) if len(s[1]) > 0 else 0.0 for s in segments]
    colors = [s[2] for s in segments]
    y_pos = np.arange(len(labels))

    bars = ax2.barh(y_pos, means, color=colors, edgecolor=BG_DARK, height=0.6)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(labels, color=TEXT_LIGHT, fontsize=9.0)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 118)
    ax2.set_xlabel("Puntaje promedio de riesgo (0 – 100)", fontsize=10)
    ax2.set_title("Riesgo Promedio por Segmento", fontsize=11.8, fontweight="bold", pad=10)
    ax2.grid(axis="x", color=GRID_COLOR, linestyle="--", alpha=0.45)
    ax2.set_axisbelow(True)

    for bar, val in zip(bars, means):
        ax2.text(val + 2.0, bar.get_y() + bar.get_height() / 2, f"{val:.1f}", color=TEXT_LIGHT, va="center", fontsize=8.8, fontweight="bold")

    fig.suptitle(
        "Propagación Iterativa de Riesgo en Grafo (damping = 0.65, 12 iteraciones)",
        color=TEXT_LIGHT,
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=(0.0, 0.0, 1.0, 0.93))
    fig.savefig(output_path, facecolor=BG_DARK, dpi=180)
    plt.close(fig)
    return output_path
