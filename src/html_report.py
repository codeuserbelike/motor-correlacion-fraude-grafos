"""Self-contained executive HTML report generator with strict HTML escaping."""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _img_data_uri(image_path: Path) -> str:
    if not image_path.exists():
        return ""
    raw = image_path.read_bytes()
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _format_cop(amount: float) -> str:
    return f"${amount:,.0f} COP".replace(",", ".")


def generate_html_report(
    summary: dict[str, Any],
    chart_paths: list[Path],
    output_path: Path,
) -> Path:
    """Write a self-contained executive Spanish HTML report."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    overall = summary["evaluation"]["overall"]
    by_typ = summary["evaluation"]["by_typology"]
    edge = summary["evaluation"]["benign_edge_cases"]
    dataset = summary["dataset"]
    graph_stats = summary["graph"]

    ring_rows = "\n".join(
        f"<tr>"
        f"<td>{_esc(r['ring_id'])}</td>"
        f"<td>{_esc(r['length'])}</td>"
        f"<td>{_esc(' -> '.join(r['nodes']))}</td>"
        f"<td>{_esc(_format_cop(r['total_volume_cop']))}</td>"
        f"<td>{_esc(r['span_hours'])} h</td>"
        f"<td>{_esc(round(r['consistency_ratio'] * 100, 1))}%</td>"
        f"</tr>"
        for r in summary["detections"]["rings"]
    )

    smurf_rows = "\n".join(
        f"<tr>"
        f"<td>{_esc(h['account_id'])}</td>"
        f"<td>{_esc(h['peak_senders'])}</td>"
        f"<td>{_esc(h['peak_tx_count'])}</td>"
        f"<td>{_esc(_format_cop(h['peak_total_cop']))}</td>"
        f"<td>{_esc(round(h['avg_ratio_to_threshold'] * 100, 1))}%</td>"
        f"</tr>"
        for h in summary["detections"]["smurfing_hubs"]
    )

    mule_rows = "\n".join(
        f"<tr>"
        f"<td>{_esc(m['account_id'])}</td>"
        f"<td>{_esc(m['in_count'])} / {_esc(m['out_count'])}</td>"
        f"<td>{_esc(m['unique_senders'])}</td>"
        f"<td>{_esc(round(m['pass_through_ratio'] * 100, 1))}%</td>"
        f"<td>{_esc(m['median_dwell_hours'])} h</td>"
        f"<td>{_esc(_format_cop(m['out_total_cop']))}</td>"
        f"</tr>"
        for m in summary["detections"]["mules"]
    )

    typology_rows = "\n".join(
        f"<tr>"
        f"<td>{_esc(label)}</td>"
        f"<td>{_esc(m['tp'])}</td>"
        f"<td>{_esc(m['fp'])}</td>"
        f"<td>{_esc(m['fn'])}</td>"
        f"<td>{_esc(round(m['precision'] * 100, 2))}%</td>"
        f"<td>{_esc(round(m['recall'] * 100, 2))}%</td>"
        f"<td>{_esc(round(m['f1_score'] * 100, 2))}%</td>"
        f"</tr>"
        for label, m in [
            ("Anillos (ring_layering)", by_typ["ring_layering"]),
            ("Pitufeo (smurfing_fan_in)", by_typ["smurfing_fan_in"]),
            ("Mulas (mule_passthrough)", by_typ["mule_passthrough"]),
            ("Global", overall),
        ]
    )

    img_blocks = []
    titles = [
        "Subgrafo de Tipologías Sospechosas",
        "Desempeño por Tipología AML",
        "Distribución de Riesgo Propagado",
    ]
    for idx, path in enumerate(chart_paths):
        uri = _img_data_uri(path)
        title = titles[idx] if idx < len(titles) else path.name
        if uri:
            img_blocks.append(
                f'<section class="card"><h2>{_esc(title)}</h2>'
                f'<img src="{uri}" alt="{_esc(title)}" class="chart" /></section>'
            )

    html_doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{_esc(summary["bank_name"])} — Reporte Ejecutivo AML con Grafos</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      margin: 0;
      padding: 28px;
      line-height: 1.5;
    }}
    .container {{ max-width: 1120px; margin: 0 auto; }}
    header {{ margin-bottom: 24px; border-bottom: 1px solid #334155; padding-bottom: 16px; }}
    h1 {{ margin: 0 0 6px; font-size: 1.75rem; color: #f8fafc; }}
    h2 {{ margin: 0 0 12px; font-size: 1.15rem; color: #38bdf8; }}
    .subtitle {{ color: #94a3b8; font-size: 0.95rem; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
    }}
    .kpi {{
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi .label {{ color: #94a3b8; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi .value {{ font-size: 1.45rem; font-weight: 700; color: #f8fafc; margin-top: 4px; }}
    .card {{
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 10px;
      padding: 18px 20px;
      margin-bottom: 20px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
    th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #334155; }}
    th {{ color: #94a3b8; font-weight: 600; }}
    .chart {{ width: 100%; border-radius: 8px; border: 1px solid #334155; }}
    footer {{ color: #64748b; font-size: 0.82rem; margin-top: 24px; text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>{_esc(summary["bank_name"])} — Motor de Correlación AML con Grafos</h1>
      <div class="subtitle">Datos 100% sintéticos en COP &middot; Semilla {_esc(dataset["seed"])} &middot; {_esc(dataset["total_accounts"])} cuentas &middot; {_esc(dataset["total_transfers"])} transferencias</div>
    </header>

    <div class="kpi-grid">
      <div class="kpi"><div class="label">Precisión Global</div><div class="value">{_esc(round(overall["precision"] * 100, 1))}%</div></div>
      <div class="kpi"><div class="label">Recall Global</div><div class="value">{_esc(round(overall["recall"] * 100, 1))}%</div></div>
      <div class="kpi"><div class="label">F1-Score Global</div><div class="value">{_esc(round(overall["f1_score"] * 100, 1))}%</div></div>
      <div class="kpi"><div class="label">FPR Global</div><div class="value">{_esc(round(overall["fpr"] * 100, 2))}%</div></div>
      <div class="kpi"><div class="label">Componentes Grafo</div><div class="value">{_esc(graph_stats["num_components"])}</div></div>
      <div class="kpi"><div class="label">FP Casos Borde</div><div class="value">{_esc(edge["false_positives"])} / {_esc(edge["total"])}</div></div>
    </div>

    <section class="card">
      <h2>Métricas de Detección por Tipología</h2>
      <table>
        <thead><tr><th>Tipología</th><th>TP</th><th>FP</th><th>FN</th><th>Precisión</th><th>Recall</th><th>F1-Score</th></tr></thead>
        <tbody>{typology_rows}</tbody>
      </table>
    </section>

    <section class="card">
      <h2>Anillos Circulares Detectados (Layering)</h2>
      <table>
        <thead><tr><th>ID</th><th>Long.</th><th>Ciclo de Cuentas</th><th>Volumen Total</th><th>Ventana</th><th>Consistencia</th></tr></thead>
        <tbody>{ring_rows}</tbody>
      </table>
    </section>

    <section class="card">
      <h2>Hubs de Pitufeo Detectados (Smurfing Fan-In)</h2>
      <table>
        <thead><tr><th>Cuenta Hub</th><th>Remitentes (24h)</th><th>Depósitos</th><th>Total Ventana</th><th>Ratio vs Umbral</th></tr></thead>
        <tbody>{smurf_rows}</tbody>
      </table>
    </section>

    <section class="card">
      <h2>Cuentas Mula Detectadas (Pass-Through)</h2>
      <table>
        <thead><tr><th>Cuenta Mula</th><th>Entradas / Salidas</th><th>Orígenes Únicos</th><th>Ratio Reenvío</th><th>Permanencia Med.</th><th>Volumen Salida</th></tr></thead>
        <tbody>{mule_rows}</tbody>
      </table>
    </section>

    {"".join(img_blocks)}

    <footer>Generado localmente con Python puro (sin dependencias de grafos externas) &middot; Banco Andino Digital (ficticio).</footer>
  </div>
</body>
</html>
"""
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path
