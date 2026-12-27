# Motor de Correlación AML y Fraude con Grafos

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![Pure Python Graphs](https://img.shields.io/badge/Grafos-Python%20Puro-10b981?style=flat-square)
![CI](https://img.shields.io/badge/CI-pytest%20%2B%20Bandit-0ea5e9?style=flat-square)
![License: MIT](https://img.shields.io/badge/Licencia-MIT-f59e0b?style=flat-square)

Motor analítico de **prevención de lavado de activos (AML) y correlación de fraude transaccional basado en grafos** implementado en Python puro (sin dependencia de `networkx`), diseñado para el caso sintético de **Banco Andino Digital**.

> Todos los datos son **100% sintéticos** en pesos colombianos (`COP`), generados de forma reproducible (`seed=42`) sin información personal real (PII).

---

## Arquitectura y Tipologías Detectadas

El motor construye un grafo dirigido ponderado sobre **4.500 transferencias** y **420 cuentas** (`406` activas en transacciones, `12` componentes conexos, componente principal de `313` cuentas) y ejecuta cuatro etapas:

1. **Anillos circulares de estratificación (`ring_layering`)**
   - DFS con rotación canónica (longitud 3 a 5), validando secuencia temporal dentro de 48h y consistencia de monto (ratio mín/máx ≥ 0.75).
2. **Pitufeo / Estructuración (`smurfing_fan_in`)**
   - Ventana deslizante de 24h para detectar concentradores que reciben ≥ 6 depósitos distintos justo por debajo del umbral regulatorio simulado de **`$10.000.000 COP`** (banda 75%–99.9%).
   - Filtra comercios minoristas legítimos exigiendo un ratio promedio de depósito respecto al umbral ≥ 0.65.
3. **Cuentas mula de paso rápido (`mule_passthrough`)**
   - Emparejamiento FIFO para estimar el tiempo mediano de permanencia del dinero (*dwell time*), exigiendo ≥ 5 entradas, ≥ 4 orígenes únicos, ratio de reenvío ≥ 85% y permanencia mediana ≤ 3.0h.
   - Excluye concentradores legítimos de nómina corporativa.
4. **Propagación iterativa de riesgo en grafo (`propagate_risk_scores`)**
   - Propaga puntajes `[0.0, 100.0]` desde las cuentas bandera hacia sus vecinos ponderados por volumen logarítmico (`damping=0.65`, `12` iteraciones).

---

## Resultados Verificados (`seed=42`)

### Métricas de Detección por Tipología

| Tipología | TP | FP | FN | Precisión | Recall | F1-Score | FPR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Anillos (`ring_layering`)** | 16 | 0 | 0 | 100.00% | 100.00% | 100.00% | 0.00% |
| **Pitufeo (`smurfing_fan_in`)** | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% | 0.00% |
| **Mulas (`mule_passthrough`)** | 4 | 0 | 0 | 100.00% | 100.00% | 100.00% | 0.00% |
| **Global (Motor Completo)** | **23** | **0** | **0** | **100.00%** | **100.00%** | **100.00%** | **0.00%** |

- **Casos benignos borde evaluados**: `5` (`2` hubs corporativos de nómina + `3` comercios minoristas) → **`0 / 5` falsos positivos**.
- **Propagación de riesgo**: promedio benignas `11.46` (máx. `65.0` en vecinos 1-hop) vs. promedio AML confirmadas `100.0`; `93` cuentas superan el umbral de alerta alta (`>= 50` pts) para revisión prioritaria.

### Anillos Circulares Detectados

| ID | Long. | Ciclo de Cuentas | Volumen Total | Ventana | Consistencia |
| :--- | :---: | :--- | :---: | :---: | :---: |
| `RING-DET-01` | 4 | `CTA-10008 → CTA-10009 → CTA-10010 → CTA-10011` | `$120.715.588 COP` | 12.6 h | 91.5% |
| `RING-DET-02` | 4 | `CTA-10004 → CTA-10005 → CTA-10006 → CTA-10007` | `$93.192.906 COP` | 13.54 h | 93.8% |
| `RING-DET-03` | 5 | `CTA-10012 → CTA-10013 → CTA-10014 → CTA-10015 → CTA-10016` | `$80.670.780 COP` | 22.11 h | 91.7% |
| `RING-DET-04` | 3 | `CTA-10001 → CTA-10002 → CTA-10003` | `$53.910.465 COP` | 12.23 h | 94.8% |

### Hubs de Pitufeo y Cuentas Mula

| Tipo | Cuenta | Indicador Clave | Volumen |
| :--- | :--- | :--- | :---: |
| Pitufeo | `CTA-10017` | 12 remitentes / 24h (ratio 90.0% umbral) | `$108.021.867 COP` |
| Pitufeo | `CTA-10018` | 11 remitentes / 24h (ratio 89.6% umbral) | `$98.548.589 COP` |
| Pitufeo | `CTA-10019` | 9 remitentes / 24h (ratio 91.0% umbral) | `$81.888.913 COP` |
| Mula | `CTA-10021` | 8 in / 8 out, 93.1% reenvío, 1.67 h | `$29.415.217 COP` |
| Mula | `CTA-10023` | 6 in / 6 out, 92.3% reenvío, 1.52 h | `$26.361.118 COP` |
| Mula | `CTA-10020` | 6 in / 6 out, 93.9% reenvío, 1.55 h | `$20.717.527 COP` |
| Mula | `CTA-10022` | 6 in / 6 out, 94.3% reenvío, 1.44 h | `$19.783.092 COP` |

---

## Visualizaciones

### 1. Subgrafo de Tipologías Sospechosas Detectadas
![Subgrafo de tipologías sospechosas](./docs/img/01_red_sospechosa_grafos.png)

### 2. Desempeño de Detección AML por Tipología
![Desempeño por tipología AML](./docs/img/02_deteccion_por_tipologia_aml.png)

### 3. Distribución de Riesgo Propagado
![Distribución de riesgo propagado](./docs/img/03_distribucion_riesgo_propagado.png)

---

## Estructura del Proyecto

```text
motor-correlacion-fraude-grafos/
├── .github/
│   ├── dependabot.yml
│   └── workflows/ci.yml
├── docs/img/
│   ├── 01_red_sospechosa_grafos.png
│   ├── 02_deteccion_por_tipologia_aml.png
│   └── 03_distribucion_riesgo_propagado.png
├── reports/
│   ├── resumen_grafos_aml.json      # Versionado
│   └── reporte_grafos_aml.html      # Generado localmente (en .gitignore)
├── src/
│   ├── data_generator.py            # Generador sintético + casos benignos borde
│   ├── graph_engine.py              # Motor de grafos en Python puro
│   ├── charts.py                    # Visualizaciones dark-theme de alta resolución
│   └── html_report.py               # Reporte ejecutivo con html.escape
├── tests/
│   └── test_graph_aml.py            # 8 pruebas unitarias y de integración
├── main.py                          # CLI (--output-dir, --charts-dir)
├── GUIA_APRENDIZAJE.md             # Guía AML/grafos y preguntas de entrevista
├── requirements.txt
└── LICENSE
```

## Ejecución Rápida

```bash
pip install -r requirements.txt
python main.py --output-dir reports
python -m pytest -v
```

Ver también [GUIA_APRENDIZAJE.md](./GUIA_APRENDIZAJE.md) para el desglose conceptual y preguntas técnicas de entrevista.

## Licencia

Distribuido bajo licencia MIT. Ver [LICENSE](./LICENSE).
