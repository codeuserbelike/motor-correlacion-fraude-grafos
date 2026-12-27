# Guía de Aprendizaje: Detección AML y Fraude con Grafos

Esta guía resume los fundamentos de negocio, los algoritmos de grafos implementados en `src/graph_engine.py` y 6 preguntas típicas de entrevista técnica fundamentadas en las cifras reales obtenidas por **Banco Andino Digital** (`seed=42`, `420` cuentas, `4.500` transferencias, volumen `$4.436.398.046 COP`).

---

## 1. ¿Por qué grafos en AML y no solo reglas tabulares?

Las reglas tradicionales por transacción individual (por ejemplo, `monto > $10.000.000 COP`) no capturan patrones coordinados entre múltiples cuentas:

- **Estratificación circular (`ring_layering`)**: una cadena de transferencias parece normal si se analiza fila por fila, pero al representarla como grafo dirigido aparecen ciclos cerrados (`k = 3, 4, 5`) en ventanas cortas (`12.23 h` a `22.11 h`).
- **Pitufeo (`smurfing_fan_in`)**: cada depósito se mantiene por debajo del umbral regulatorio (`$8.4M`–`$9.85M COP`), pero el *fan-in* en ventana deslizante de 24h revela la acumulación (`9` a `12` remitentes distintos por hub).
- **Cuentas mula (`mule_passthrough`)**: la señal clave no es solo el monto, sino la **velocidad de paso** (*dwell time* FIFO mediano de `1.44 h` a `1.67 h`) y el **ratio de reenvío** (`92.3%` a `94.3%`).

---

## 2. Algoritmos Implementados en Python Puro

| Algoritmo | Complejidad / Estrategia | Propósito |
| :--- | :--- | :--- |
| **Grafo dirigido ponderado** | Listas de adyacencia `out_adj` / `in_adj` | Acceso rápido a vecinos, montos y marcas temporales. |
| **Detección de ciclos (`detect_circular_rings`)** | DFS con poda por monto (`>= $5M COP`) y rotación canónica | Evita duplicar el mismo anillo empezando por distintos nodos y valida secuencia temporal + consistencia de flujo (`>= 0.75`). |
| **Ventana deslizante (`detect_smurfing_hubs`)** | Dos punteros (`left`, `right`) sobre timestamps ordenados en 24h | Detecta picos de remitentes únicos en la banda `75%–99.9%` del umbral filtrando comercios minoristas (`avg_in_ratio >= 0.65`). |
| **Dwell time FIFO (`detect_mule_accounts`)** | Cola `deque` de entradas emparejadas cronológicamente con salidas | Mide cuánto tiempo permanece el dinero en la cuenta antes de salir. |
| **Componentes conexos (`compute_connected_components`)** | BFS iterativo sobre vista no dirigida | Identifica islas de actividad (`12` componentes; el mayor tiene `313` cuentas). |
| **Propagación de riesgo (`propagate_risk_scores`)** | Iteraciones tipo *label/taint propagation* (`damping=0.65`, `12` iter.) | Prioriza investigación en cuentas vecinas (`1-hop`) expuestas a nodos AML confirmados. |

---

## 3. Seis Preguntas de Entrevista Técnica (con respuestas ancladas al proyecto)

### P1. ¿Cómo evitas reportar el mismo anillo varias veces al ejecutar DFS?
> Aplico **rotación canónica** en `_canonical_cycle`: roto la lista de nodos para que el identificador lexicográficamente menor quede primero y lo guardo en un `set`. Además, durante el DFS solo exploro vecinos `nxt > start`. En nuestro dataset de `4.500` transferencias, esto identifica exactamente los **4 anillos únicos** (`RING-DET-01` a `RING-DET-04`, `16` cuentas totales) sin duplicados.

### P2. ¿Por qué tu detector de pitufeo no marca falsamente a los comercios minoristas?
> Porque los comercios reciben muchos pagos pequeños (`$45.000`–`$520.000 COP`), cuyo ratio promedio respecto al umbral de `$10M COP` es muy bajo. En `detect_smurfing_hubs` combino la ventana deslizante de 24h en la banda `[7.5M, 10M)` con un filtro de **ratio promedio global `>= 0.65`**. Así detectamos los 3 hubs reales (`CTA-10017`, `CTA-10018`, `CTA-10019`, con ratios `89.6%`–`91.0%`) y obtuvimos **0/3 falsos positivos** en comercios.

### P3. ¿Cómo distingues una cuenta mula de una cuenta corporativa de nómina?
> Ambas mueven un volumen similar entre entrada y salida (*pass-through* alto). La diferencia estructural está en la **topología de entrada** y el **tiempo de permanencia**: una nómina típica recibe `1` o `2` fondeos de tesorería y dispersa días después, mientras que una mula recibe de múltiples orígenes (`>= 4` remitentes distintos, `>= 5` depósitos) y reenvía en menos de `3 h` (en nuestras pruebas, `1.44 h`–`1.67 h` de mediana FIFO). Resultado: **0/2 falsos positivos** en los hubs de nómina.

### P4. ¿Por qué usaste escala logarítmica para ponderar aristas en la propagación de riesgo?
> Para evitar que una sola transferencia gigante monopolice el 100% del peso y borre conexiones medianas relevantes. Con `log1p(volumen)` normalizado por nodo y `damping=0.65`, las **23 cuentas semilla** se mantienen ancladas en `100.0`, los vecinos directos reciben hasta `65.0` y el promedio de cuentas benignas se mantiene bajo (`11.46`), dejando **93 cuentas** sobre el umbral de alerta alta (`>= 50` pts).

### P5. ¿El F1 de 100% significa que el motor es perfecto en producción?
> No. En datos sintéticos controlados con señales bien definidas y 5 casos benignos borde, lograr `Precision=100%`, `Recall=100%` y `FPR=0.00%` valida que la lógica de grafos y los filtros anti-falsos-positivos funcionan correctamente. En producción real esperaríamos solapamiento (por ejemplo, mulas de menor velocidad o pitufeo entre distintos bancos), por lo que habría que calibrar umbrales, incorporar características de canal/dispositivo y evaluar deriva temporal (*drift*).

### P6. ¿Por qué implementarlo en Python puro sin `networkx` y qué medidas de seguridad aplicaste?
> Para minimizar dependencias externas, facilitar auditoría en entornos bancarios restringidos y demostrar dominio directo de estructuras de grafos (BFS/DFS, colas FIFO, adyacencia ponderada). En seguridad, evitamos `assert` en código productivo, escapamos todo contenido dinámico en HTML con `html.escape(..., quote=True)`, usamos expresiones simples sin riesgo ReDoS y ejecutamos **Bandit** en CI con permisos mínimos `contents: read`.
