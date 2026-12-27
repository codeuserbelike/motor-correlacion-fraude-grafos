"""Pure-Python AML & Fraud Graph Correlation Engine.

Implements directed graph construction, canonical cycle detection (layering),
sliding-window structuring detection (smurfing fan-in), FIFO dwell-time mule
detection, connected components analysis, iterative risk score propagation,
and evaluation metrics against ground-truth labels.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_TX_COLUMNS = {
    "tx_id",
    "timestamp",
    "source_account",
    "target_account",
    "amount_cop",
}


def build_directed_graph(transfers_df: pd.DataFrame) -> dict[str, Any]:
    """Build weighted directed adjacency structures and per-account flow stats.

    Args:
        transfers_df: DataFrame containing directed transfers.

    Returns:
        Dictionary with nodes, out_adj, in_adj, undirected_adj, and account_stats.
    """
    missing = REQUIRED_TX_COLUMNS - set(transfers_df.columns)
    if missing:
        raise ValueError(f"Missing required transfer columns: {sorted(missing)}")

    out_adj: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    in_adj: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    undirected_weight: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    stats: dict[str, dict[str, Any]] = {}

    def ensure_node(node: str) -> None:
        if node not in stats:
            stats[node] = {
                "in_count": 0,
                "out_count": 0,
                "in_total": 0.0,
                "out_total": 0.0,
                "senders": set(),
                "receivers": set(),
            }

    for row in transfers_df.itertuples(index=False):
        src = str(row.source_account)
        dst = str(row.target_account)
        amt = float(row.amount_cop)
        ts = pd.Timestamp(row.timestamp)
        tx_id = str(row.tx_id)

        ensure_node(src)
        ensure_node(dst)

        rec = {
            "tx_id": tx_id,
            "source": src,
            "target": dst,
            "amount_cop": amt,
            "timestamp": ts,
        }
        out_adj[src][dst].append(rec)
        in_adj[dst][src].append(rec)

        if src != dst:
            undirected_weight[src][dst] += amt
            undirected_weight[dst][src] += amt

        stats[src]["out_count"] += 1
        stats[src]["out_total"] += amt
        stats[src]["receivers"].add(dst)

        stats[dst]["in_count"] += 1
        stats[dst]["in_total"] += amt
        stats[dst]["senders"].add(src)

    return {
        "nodes": sorted(stats.keys()),
        "out_adj": out_adj,
        "in_adj": in_adj,
        "undirected_weight": undirected_weight,
        "account_stats": stats,
    }


def _canonical_cycle(nodes: list[str]) -> tuple[str, ...]:
    """Rotate a cycle so the lexicographically smallest account ID is first."""
    min_idx = min(range(len(nodes)), key=lambda idx: nodes[idx])
    rotated = nodes[min_idx:] + nodes[:min_idx]
    return tuple(rotated)


def _find_best_cycle_chain(
    cycle_nodes: tuple[str, ...],
    out_adj: dict[str, dict[str, list[dict[str, Any]]]],
    max_window_hours: float,
    min_amount_cop: float,
    min_flow_ratio: float,
) -> dict[str, Any] | None:
    """Validate whether a directed cycle carries consistent rapid layering flow."""
    length = len(cycle_nodes)
    edge_lists = [
        sorted(out_adj[cycle_nodes[i]][cycle_nodes[(i + 1) % length]], key=lambda r: r["timestamp"])
        for i in range(length)
    ]

    for start_edge in edge_lists[0]:
        if start_edge["amount_cop"] < min_amount_cop:
            continue
        chosen = [start_edge]
        valid = True
        prev_time = start_edge["timestamp"]
        for hop in range(1, length):
            candidates = [
                e
                for e in edge_lists[hop]
                if e["timestamp"] >= prev_time
                and (e["timestamp"] - start_edge["timestamp"]).total_seconds() / 3600.0
                <= max_window_hours
                and e["amount_cop"] >= min_amount_cop
            ]
            if not candidates:
                valid = False
                break
            nxt = candidates[0]
            chosen.append(nxt)
            prev_time = nxt["timestamp"]

        if not valid:
            continue

        amounts = [e["amount_cop"] for e in chosen]
        ratio = min(amounts) / max(amounts) if max(amounts) > 0 else 0.0
        if ratio < min_flow_ratio:
            continue

        span_hours = (chosen[-1]["timestamp"] - chosen[0]["timestamp"]).total_seconds() / 3600.0
        return {
            "nodes": list(cycle_nodes),
            "length": length,
            "total_volume_cop": round(sum(amounts), 2),
            "avg_amount_cop": round(sum(amounts) / length, 2),
            "span_hours": round(span_hours, 2),
            "consistency_ratio": round(ratio, 4),
            "edges": [
                {
                    "source": e["source"],
                    "target": e["target"],
                    "amount_cop": e["amount_cop"],
                    "timestamp": e["timestamp"].isoformat(),
                }
                for e in chosen
            ],
        }
    return None


def detect_circular_rings(
    graph: dict[str, Any],
    min_len: int = 3,
    max_len: int = 5,
    max_window_hours: float = 48.0,
    min_amount_cop: float = 5_000_000.0,
    min_flow_ratio: float = 0.75,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Detect closed directed layering cycles with amount and timing consistency."""
    if min_len < 3 or max_len < min_len:
        raise ValueError("Invalid cycle length bounds.")

    out_adj = graph["out_adj"]
    # Prune candidate edges to high-value transfers for fast pure-Python DFS
    high_neighbors: dict[str, list[str]] = {}
    for src, targets in out_adj.items():
        filtered = [
            dst
            for dst, recs in targets.items()
            if dst != src and any(r["amount_cop"] >= min_amount_cop for r in recs)
        ]
        if filtered:
            high_neighbors[src] = sorted(filtered)

    seen_cycles: set[tuple[str, ...]] = set()
    rings: list[dict[str, Any]] = []

    for start in sorted(high_neighbors.keys()):
        stack: list[tuple[str, list[str]]] = [(start, [start])]
        while stack:
            current, path = stack.pop()
            for nxt in high_neighbors.get(current, []):
                if nxt == start and len(path) >= min_len:
                    canon = _canonical_cycle(path)
                    if canon not in seen_cycles:
                        seen_cycles.add(canon)
                        info = _find_best_cycle_chain(
                            canon,
                            out_adj,
                            max_window_hours=max_window_hours,
                            min_amount_cop=min_amount_cop,
                            min_flow_ratio=min_flow_ratio,
                        )
                        if info is not None:
                            rings.append(info)
                elif nxt > start and nxt not in path and len(path) < max_len:
                    stack.append((nxt, path + [nxt]))

    rings.sort(key=lambda r: r["total_volume_cop"], reverse=True)
    for idx, ring in enumerate(rings, start=1):
        ring["ring_id"] = f"RING-DET-{idx:02d}"

    flagged = {node for ring in rings for node in ring["nodes"]}
    return rings, flagged


def detect_smurfing_hubs(
    transfers_df: pd.DataFrame,
    threshold_cop: float = 10_000_000.0,
    min_senders: int = 6,
    lower_band: float = 0.75,
    window_hours: float = 24.0,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Detect structuring fan-in hubs receiving many deposits just below threshold.

    Filters out legitimate retail merchants whose overall average incoming ratio
    to the reporting threshold is low.
    """
    if threshold_cop <= 0:
        raise ValueError("threshold_cop must be positive.")

    lower_amount = threshold_cop * lower_band
    df = transfers_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    avg_ratio_by_target = (df.groupby("target_account")["amount_cop"].mean() / threshold_cop).to_dict()

    band_df = df[(df["amount_cop"] >= lower_amount) & (df["amount_cop"] < threshold_cop)].sort_values(
        "timestamp"
    )

    hubs: list[dict[str, Any]] = []
    window_delta = pd.Timedelta(hours=window_hours)

    for target, group in band_df.groupby("target_account"):
        target_id = str(target)
        overall_ratio = float(avg_ratio_by_target.get(target_id, 0.0))
        if overall_ratio < 0.65:
            continue

        times = list(group["timestamp"])
        senders = list(group["source_account"])
        amounts = list(group["amount_cop"])

        left = 0
        best_senders = 0
        best_stats: dict[str, Any] | None = None

        for right in range(len(times)):
            while times[right] - times[left] > window_delta:
                left += 1
            unique_senders = len(set(senders[left : right + 1]))
            if unique_senders > best_senders:
                best_senders = unique_senders
                win_amounts = amounts[left : right + 1]
                best_stats = {
                    "account_id": target_id,
                    "peak_senders": unique_senders,
                    "peak_tx_count": right - left + 1,
                    "peak_total_cop": round(float(sum(win_amounts)), 2),
                    "avg_ratio_to_threshold": round(overall_ratio, 4),
                    "window_start": times[left].isoformat(),
                    "window_end": times[right].isoformat(),
                }

        if best_stats is not None and best_senders >= min_senders:
            hubs.append(best_stats)

    hubs.sort(key=lambda h: h["peak_total_cop"], reverse=True)
    flagged = {h["account_id"] for h in hubs}
    return hubs, flagged


def _estimate_fifo_dwell_hours(
    incoming: list[tuple[pd.Timestamp, float]],
    outgoing: list[tuple[pd.Timestamp, float]],
) -> float | None:
    """Estimate median FIFO dwell time in hours between incoming and outgoing flows."""
    if not incoming or not outgoing:
        return None

    in_queue: deque[list[Any]] = deque([[ts, amt] for ts, amt in incoming])
    dwell_samples: list[float] = []

    for out_ts, out_amt in outgoing:
        remaining = out_amt
        while in_queue and remaining > 1e-6:
            in_ts, in_amt = in_queue[0]
            if in_ts > out_ts:
                break
            matched = min(in_amt, remaining)
            dwell_hours = (out_ts - in_ts).total_seconds() / 3600.0
            dwell_samples.append(dwell_hours)
            in_amt -= matched
            remaining -= matched
            if in_amt <= 1e-6:
                in_queue.popleft()
            else:
                in_queue[0][1] = in_amt

    if not dwell_samples:
        return None
    return float(np.median(dwell_samples))


def detect_mule_accounts(
    transfers_df: pd.DataFrame,
    min_in_count: int = 5,
    pass_through_min: float = 0.85,
    max_dwell_hours: float = 3.0,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Detect rapid pass-through mule accounts while filtering payroll hubs."""
    df = transfers_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    in_groups = {acc: grp.sort_values("timestamp") for acc, grp in df.groupby("target_account")}
    out_groups = {acc: grp.sort_values("timestamp") for acc, grp in df.groupby("source_account")}

    mules: list[dict[str, Any]] = []
    candidate_accounts = sorted(set(in_groups.keys()) & set(out_groups.keys()))

    for acc in candidate_accounts:
        in_df = in_groups[acc]
        out_df = out_groups[acc]

        in_count = len(in_df)
        out_count = len(out_df)
        unique_senders = int(in_df["source_account"].nunique())

        if in_count < min_in_count or out_count < 2 or unique_senders < 4:
            continue

        in_total = float(in_df["amount_cop"].sum())
        out_total = float(out_df["amount_cop"].sum())
        if in_total <= 0:
            continue

        pass_ratio = out_total / in_total
        if pass_ratio < pass_through_min or pass_ratio > 1.15:
            continue

        incoming = list(zip(in_df["timestamp"], in_df["amount_cop"].astype(float)))
        outgoing = list(zip(out_df["timestamp"], out_df["amount_cop"].astype(float)))
        median_dwell = _estimate_fifo_dwell_hours(incoming, outgoing)

        if median_dwell is None or median_dwell > max_dwell_hours:
            continue

        mules.append(
            {
                "account_id": str(acc),
                "in_count": int(in_count),
                "out_count": int(out_count),
                "unique_senders": unique_senders,
                "in_total_cop": round(in_total, 2),
                "out_total_cop": round(out_total, 2),
                "pass_through_ratio": round(pass_ratio, 4),
                "median_dwell_hours": round(median_dwell, 2),
            }
        )

    mules.sort(key=lambda m: m["out_total_cop"], reverse=True)
    flagged = {m["account_id"] for m in mules}
    return mules, flagged


def compute_connected_components(graph: dict[str, Any]) -> dict[str, Any]:
    """Compute undirected connected components using pure-Python BFS."""
    nodes = graph["nodes"]
    adj = graph["undirected_weight"]
    visited: set[str] = set()
    components: list[list[str]] = []

    for node in nodes:
        if node in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([node])
        visited.add(node)
        while queue:
            current = queue.popleft()
            comp.append(current)
            for neighbor in adj.get(current, {}):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        components.append(sorted(comp))

    components.sort(key=len, reverse=True)
    isolated_count = sum(1 for c in components if len(c) == 1)
    return {
        "num_components": len(components),
        "largest_component_size": len(components[0]) if components else 0,
        "isolated_nodes": isolated_count,
        "components": components,
    }


def propagate_risk_scores(
    graph: dict[str, Any],
    seed_accounts: set[str],
    damping: float = 0.65,
    iterations: int = 12,
) -> dict[str, float]:
    """Propagate taint risk scores in [0.0, 100.0] from flagged seed accounts."""
    if not (0.0 < damping < 1.0):
        raise ValueError("damping must be strictly between 0 and 1.")
    if iterations < 1:
        raise ValueError("iterations must be at least 1.")

    nodes = graph["nodes"]
    adj = graph["undirected_weight"]

    # Normalize log-volume edge weights per node so high-value ties carry more risk
    norm_neighbors: dict[str, list[tuple[str, float]]] = {}
    for node in nodes:
        raw = adj.get(node, {})
        if not raw:
            norm_neighbors[node] = []
            continue
        log_weights = {nbr: float(np.log1p(w)) for nbr, w in raw.items()}
        total = sum(log_weights.values())
        norm_neighbors[node] = [(nbr, lw / total) for nbr, lw in log_weights.items()]

    scores: dict[str, float] = {n: 100.0 if n in seed_accounts else 0.0 for n in nodes}

    for _ in range(iterations):
        updated: dict[str, float] = {}
        for node in nodes:
            if node in seed_accounts:
                updated[node] = 100.0
                continue
            neighbor_signal = sum(weight * scores[nbr] for nbr, weight in norm_neighbors[node])
            updated[node] = float(np.clip(damping * neighbor_signal, 0.0, 100.0))
        scores = updated

    return {k: round(v, 2) for k, v in scores.items()}


def _binary_metrics(y_true: set[str], y_pred: set[str], universe: set[str]) -> dict[str, Any]:
    tp = len(y_true & y_pred)
    fp = len(y_pred - y_true)
    fn = len(y_true - y_pred)
    tn = len(universe - (y_true | y_pred))

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "fpr": round(fpr, 4),
    }


def evaluate_detections(
    accounts_df: pd.DataFrame,
    ring_accounts: set[str],
    smurfing_accounts: set[str],
    mule_accounts: set[str],
) -> dict[str, Any]:
    """Evaluate overall and per-typology detection metrics against ground truth."""
    universe = set(accounts_df["account_id"].astype(str))
    gt_ring = set(accounts_df.loc[accounts_df["typology"] == "ring_layering", "account_id"])
    gt_smurf = set(accounts_df.loc[accounts_df["typology"] == "smurfing_fan_in", "account_id"])
    gt_mule = set(accounts_df.loc[accounts_df["typology"] == "mule_passthrough", "account_id"])
    gt_all = gt_ring | gt_smurf | gt_mule

    pred_all = ring_accounts | smurfing_accounts | mule_accounts

    edge_cases_df = accounts_df[accounts_df["edge_case"] != "none"]
    benign_edge_ids = set(edge_cases_df["account_id"].astype(str))
    edge_false_positives = sorted(benign_edge_ids & pred_all)

    return {
        "overall": _binary_metrics(gt_all, pred_all, universe),
        "by_typology": {
            "ring_layering": _binary_metrics(gt_ring, ring_accounts, universe),
            "smurfing_fan_in": _binary_metrics(gt_smurf, smurfing_accounts, universe),
            "mule_passthrough": _binary_metrics(gt_mule, mule_accounts, universe),
        },
        "benign_edge_cases": {
            "total": len(benign_edge_ids),
            "false_positives": len(edge_false_positives),
            "flagged_ids": edge_false_positives,
        },
    }
