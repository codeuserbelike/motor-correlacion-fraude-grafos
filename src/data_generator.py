"""Synthetic COP banking transfer generator with injected AML typologies.

Generates 100% fictional data for "Banco Andino Digital" (no real PII).
Includes legitimate retail/SME background activity, tricky benign edge cases
(payroll hubs and retail merchants), and three labeled AML typologies:
- ring_layering: closed directed cycles moving rapid COP amounts within 48h.
- smurfing_fan_in: collector hubs receiving deposits just below COP 10M within 24h.
- mule_passthrough: rapid pass-through accounts forwarding >=88% within 2h.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Tuple

import numpy as np
import pandas as pd

REPORTING_THRESHOLD_COP = 10_000_000.0
BANK_NAME = "Banco Andino Digital"


def generate_synthetic_dataset(
    num_accounts: int = 420,
    target_transfers: int = 4500,
    seed: int = 42,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Generate synthetic accounts and directed COP transfers with ground-truth labels.

    Args:
        num_accounts: Total number of synthetic bank accounts to generate.
        target_transfers: Approximate total number of transfers to generate.
        seed: Random seed for reproducible generation.

    Returns:
        Tuple of (accounts_df, transfers_df).
    """
    if num_accounts < 120:
        raise ValueError("num_accounts must be at least 120 to embed all typologies.")
    if target_transfers < 1000:
        raise ValueError("target_transfers must be at least 1000.")

    rng = np.random.default_rng(seed)
    base_time = datetime(2026, 1, 5, 8, 0, 0)

    account_ids = [f"CTA-{10001 + i}" for i in range(num_accounts)]
    account_meta = {
        acc: {
            "account_id": acc,
            "segment": "retail",
            "is_suspicious": 0,
            "typology": "benign",
            "edge_case": "none",
            "group_id": "NONE",
            "city": str(
                rng.choice(
                    [
                        "Bogota",
                        "Medellin",
                        "Cali",
                        "Barranquilla",
                        "Cartagena",
                        "Bucaramanga",
                    ]
                )
            ),
        }
        for acc in account_ids
    }

    # Reserve disjoint account pools for typologies and benign edge cases
    cursor = 0

    def take(count: int) -> list[str]:
        nonlocal cursor
        selected = account_ids[cursor : cursor + count]
        cursor += count
        return selected

    # 1. Circular Layering rings: 4 cycles of lengths 3, 4, 4, 5 (16 accounts)
    ring_specs = [
        ("RING-01", 3, 18_500_000.0, 2),
        ("RING-02", 4, 24_000_000.0, 6),
        ("RING-03", 4, 31_500_000.0, 12),
        ("RING-04", 5, 16_800_000.0, 19),
    ]
    rings = []
    for ring_id, length, start_amt, day_offset in ring_specs:
        nodes = take(length)
        rings.append((ring_id, nodes, start_amt, day_offset))
        for acc in nodes:
            account_meta[acc]["segment"] = "sme"
            account_meta[acc]["is_suspicious"] = 1
            account_meta[acc]["typology"] = "ring_layering"
            account_meta[acc]["group_id"] = ring_id

    # 2. Smurfing / Structuring collector hubs: 3 hubs (3 accounts)
    smurf_hubs = take(3)
    for idx, hub in enumerate(smurf_hubs, start=1):
        account_meta[hub]["segment"] = "sme"
        account_meta[hub]["is_suspicious"] = 1
        account_meta[hub]["typology"] = "smurfing_fan_in"
        account_meta[hub]["group_id"] = f"SMURF-{idx:02d}"

    # 3. Mule Pass-Through accounts: 4 mules (4 accounts)
    mule_accounts = take(4)
    for idx, mule in enumerate(mule_accounts, start=1):
        account_meta[mule]["segment"] = "retail"
        account_meta[mule]["is_suspicious"] = 1
        account_meta[mule]["typology"] = "mule_passthrough"
        account_meta[mule]["group_id"] = f"MULE-{idx:02d}"

    # Benign edge case A: 2 legitimate corporate payroll hubs
    payroll_hubs = take(2)
    for idx, hub in enumerate(payroll_hubs, start=1):
        account_meta[hub]["segment"] = "corporate"
        account_meta[hub]["edge_case"] = "benign_payroll_hub"
        account_meta[hub]["group_id"] = f"PAYROLL-{idx:02d}"

    # Benign edge case B: 3 legitimate retail merchants
    merchant_hubs = take(3)
    for idx, hub in enumerate(merchant_hubs, start=1):
        account_meta[hub]["segment"] = "merchant"
        account_meta[hub]["edge_case"] = "benign_retail_merchant"
        account_meta[hub]["group_id"] = f"MERCH-{idx:02d}"

    # Remaining pool for legitimate retail/SME background and feeders
    background_pool = account_ids[cursor:]
    for acc in background_pool[:60]:
        account_meta[acc]["segment"] = "sme"

    # Dedicated clean senders/receivers for typologies (kept out of benign hub pools)
    smurf_feeders = background_pool[:36]
    mule_sources = background_pool[36:72]
    mule_cashouts = background_pool[72:84]
    payroll_employees = background_pool[84:128]
    normal_pool = background_pool[128:]

    rows: list[dict[str, object]] = []
    tx_counter = 1

    def add_tx(
        source: str,
        target: str,
        amount_cop: float,
        timestamp: datetime,
        channel: str,
        label: str,
        group_id: str = "NONE",
    ) -> None:
        nonlocal tx_counter
        rows.append(
            {
                "tx_id": f"TX-{tx_counter:06d}",
                "timestamp": timestamp,
                "source_account": source,
                "target_account": target,
                "amount_cop": round(float(amount_cop), 2),
                "channel": channel,
                "tx_label": label,
                "group_id": group_id,
            }
        )
        tx_counter += 1

    # Inject Ring Layering cycles
    for ring_id, nodes, start_amt, day_offset in rings:
        ring_start = base_time + timedelta(days=day_offset, hours=int(rng.integers(1, 6)))
        amount = start_amt
        hop_time = ring_start
        for i in range(len(nodes)):
            src = nodes[i]
            dst = nodes[(i + 1) % len(nodes)]
            add_tx(src, dst, amount, hop_time, "ACH_EMPRESA", "ring_layering", ring_id)
            hop_time += timedelta(hours=float(rng.uniform(3.0, 7.5)))
            amount *= float(rng.uniform(0.96, 0.99))

    # Inject Smurfing / Structuring fan-in hubs (9 to 12 deposits just below 10M in 24h)
    for idx, hub in enumerate(smurf_hubs):
        group_id = f"SMURF-{idx + 1:02d}"
        n_deposits = int(rng.integers(9, 13))
        start_idx = idx * 12
        senders = smurf_feeders[start_idx : start_idx + n_deposits]
        win_start = base_time + timedelta(days=4 + idx * 7, hours=2)
        for sender in senders:
            dep_time = win_start + timedelta(hours=float(rng.uniform(0.2, 20.5)))
            amount = float(rng.uniform(8_400_000.0, 9_850_000.0))
            add_tx(sender, hub, amount, dep_time, "CORRESPONSAL", "smurfing_fan_in", group_id)

    # Inject Mule Pass-Through accounts (high velocity, >=88% forwarded within 2h)
    for idx, mule in enumerate(mule_accounts):
        group_id = f"MULE-{idx + 1:02d}"
        n_incoming = int(rng.integers(6, 9))
        src_start = idx * 9
        sources = mule_sources[src_start : src_start + n_incoming]
        cashouts = mule_cashouts[idx * 3 : idx * 3 + 3]
        win_start = base_time + timedelta(days=3 + idx * 6, hours=3)
        for s_idx, src in enumerate(sources):
            in_time = win_start + timedelta(hours=float(s_idx * 1.4 + rng.uniform(0.0, 0.6)))
            in_amt = float(rng.uniform(1_800_000.0, 5_600_000.0))
            add_tx(src, mule, in_amt, in_time, "APP_MOVIL", "mule_passthrough", group_id)
            out_ratio = float(rng.uniform(0.90, 0.96))
            out_amt = in_amt * out_ratio
            out_time = in_time + timedelta(minutes=float(rng.uniform(20.0, 105.0)))
            cashout = cashouts[s_idx % len(cashouts)]
            add_tx(mule, cashout, out_amt, out_time, "RETIRO_RED", "mule_passthrough", group_id)

    # Inject Benign Edge Case A: Corporate Payroll Hubs (1 funding deposit, 20+ payouts)
    for idx, hub in enumerate(payroll_hubs):
        group_id = f"PAYROLL-{idx + 1:02d}"
        treasury_src = normal_pool[idx]
        emp_slice = payroll_employees[idx * 22 : (idx + 1) * 22]
        for cycle_day in (10, 24):
            fund_time = base_time + timedelta(days=cycle_day - 2, hours=9)
            payouts = [float(rng.uniform(2_600_000.0, 4_800_000.0)) for _ in emp_slice]
            total_payroll = sum(payouts)
            add_tx(
                treasury_src,
                hub,
                total_payroll,
                fund_time,
                "ACH_EMPRESA",
                "benign_payroll",
                group_id,
            )
            pay_time = base_time + timedelta(days=cycle_day, hours=10)
            for emp, salary in zip(emp_slice, payouts):
                add_tx(
                    hub,
                    emp,
                    salary,
                    pay_time + timedelta(minutes=float(rng.uniform(1, 35))),
                    "NOMINA",
                    "benign_payroll",
                    group_id,
                )

    # Inject Benign Edge Case B: Retail Merchants (many small inflows, weekly settlement)
    for idx, merchant in enumerate(merchant_hubs):
        group_id = f"MERCH-{idx + 1:02d}"
        settlement_dst = normal_pool[10 + idx]
        total_week = 0.0
        for d in range(28):
            tx_time = base_time + timedelta(days=d, hours=float(rng.uniform(9, 20)))
            customer = str(rng.choice(normal_pool[20:]))
            sale_amt = float(rng.uniform(45_000.0, 520_000.0))
            total_week += sale_amt
            add_tx(customer, merchant, sale_amt, tx_time, "QR_COMERCIO", "benign_merchant", group_id)
            if (d + 1) % 7 == 0:
                settle_time = base_time + timedelta(days=d + 1, hours=11)
                add_tx(
                    merchant,
                    settlement_dst,
                    total_week * 0.72,
                    settle_time,
                    "ACH_EMPRESA",
                    "benign_merchant_settle",
                    group_id,
                )
                total_week = 0.0

    # Inject Benign Edge Case C: Isolated legitimate SME transfers near threshold
    for idx in range(4):
        src = normal_pool[30 + idx]
        dst = normal_pool[40 + idx]
        inv_time = base_time + timedelta(days=2 + idx * 5, hours=14)
        inv_amt = float(rng.uniform(8_200_000.0, 9_600_000.0))
        add_tx(src, dst, inv_amt, inv_time, "ACH_EMPRESA", "benign_sme_invoice", "NONE")

    # Fill remaining transfers with normal background banking activity
    channels = ["APP_MOVIL", "PSE", "QR_COMERCIO", "ACH_EMPRESA", "CORRESPONSAL"]
    channel_probs = [0.42, 0.22, 0.18, 0.12, 0.06]
    remaining = max(0, target_transfers - len(rows))
    n_normal = len(normal_pool)

    for _ in range(remaining):
        i_src = int(rng.integers(0, n_normal))
        i_dst = int(rng.integers(0, n_normal - 1))
        if i_dst >= i_src:
            i_dst += 1
        src = normal_pool[i_src]
        dst = normal_pool[i_dst]
        # Log-normal retail/SME amounts centered around ~450,000 COP
        amount = float(np.clip(rng.lognormal(mean=13.0, sigma=0.95), 25_000.0, 6_800_000.0))
        ts = base_time + timedelta(
            days=int(rng.integers(0, 30)),
            hours=int(rng.integers(0, 24)),
            minutes=int(rng.integers(0, 60)),
        )
        channel = str(rng.choice(channels, p=channel_probs))
        add_tx(src, dst, amount, ts, channel, "benign_background", "NONE")

    transfers_df = pd.DataFrame(rows)
    transfers_df = transfers_df.sort_values("timestamp").reset_index(drop=True)
    transfers_df["tx_id"] = [f"TX-{i:06d}" for i in range(1, len(transfers_df) + 1)]

    accounts_df = pd.DataFrame(list(account_meta.values()))
    return accounts_df, transfers_df
