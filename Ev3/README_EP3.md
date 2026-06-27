# StarCraft II Intelligence Agent — EP3 (v3)
## ISY0101 — Ingeniería de Soluciones con IA | Duoc UC San Bernardo

Extensión del agente EP2 con **observabilidad completa**, trazabilidad, seguridad/ética y dashboard de monitoreo.

---

## Indicadores de Logro cubiertos

| IL | Descripción | Módulo |
|---|---|---|
| IL3.1 IE1 | Métricas de precisión, consistencia y errores | `observability.py` |
| IL3.1 IE2 | Métricas de latencia y uso de recursos | `observability.py` |
| IL3.2 IE3 | Logging estructurado y análisis de logs | `traceability.py` |
| IL3.2 IE4 | Detección de patrones y anomalías | `traceability.py` |
| IL3.3 IE5 | Dashboard visual interactivo | `generate_dashboard.py` → `dashboard_ep3.html` |
| IL3.3 IE6 | Protocolos de seguridad y ética | `security_ethics.py` |
| IL3.4 IE7 | Recomendaciones de escalabilidad | `starcraft_agent_v3.py` → `get_scalability_recommendations()` |

---

## Estructura del Proyecto

```
ep3/
├── starcraft_agent_v3.py     ← Agente principal EP3 (integra todo)
├── observability.py           ← IL3.1: métricas de latencia, precisión, recursos
├── traceability.py            ← IL3.2: trazabilidad y análisis de logs
├── security_ethics.py         ← IL3.3: seguridad, ética y privacidad
├── generate_dashboard.py      ← Generador del dashboard HTML (IE5)
├── generate_demo_data.py      ← Genera datos JSONL de prueba sin API key
│
│   [heredados de EP2]
├── memory_config.py           ← FAISS IndexFlatIP (memoria largo plazo)
├── planner.py                 ← HierarchicalPlanner
├── starcraft_limpio.csv       ← Dataset SkillCraft (3,395 partidas)
├── demo.py                    ← Demo EP2 (5 consultas)
│
│   [generados en ejecución]
├── metrics.jsonl              ← Métricas por consulta (IL3.1)
├── traces.jsonl               ← Trazas completas del pipeline (IL3.2)
├── agent_traces.log           ← Log estructurado en texto (IL3.2)
├── audit_log.jsonl            ← Audit trail de seguridad (IL3.3)
├── chat_history.jsonl         ← Historial de conversación persistente
├── query_results_v3.json      ← Resultados del demo
└── dashboard_ep3.html         ← Dashboard visual (IE5)
```

---

## Instalación

```bash
# 1. Instalar dependencias
pip install langchain langchain-openai langgraph openai faiss-cpu \
            sentence-transformers pandas numpy python-dotenv requests psutil

# 2. Configurar variables de entorno
cp .env.example .env
# Editar .env con tu GITHUB_TOKEN
```

## Variables de entorno (.env)

```
GITHUB_TOKEN=tu_token_aqui
CSV_PATH=starcraft_limpio.csv
```

---

## Ejecución

### Demo completo con observabilidad (requiere API key)
```bash
python starcraft_agent_v3.py
```

### Generar datos de prueba sin API key
```bash
python generate_demo_data.py   # crea metrics.jsonl y traces.jsonl
```

### Generar dashboard
```bash
python generate_dashboard.py   # produce dashboard_ep3.html
# Abrir dashboard_ep3.html en el navegador
```

---

## Arquitectura EP3

```
┌──────────────────────────────────────────────────────────────────┐
│  INPUT: Pregunta del usuario                                     │
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  SecurityEthicsLayer (IL3.3 IE6)                                 │
│  · Sanitización · Anti-injection · Rate limiting · Audit trail   │
└───────────────────────────┬──────────────────────────────────────┘
                            │ query segura
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  ObservabilityTracker + TraceLogger (IL3.1 IE1/IE2, IL3.2 IE3)  │
│  · start_trace() · mark_faiss_start/end · mark_llm_start/end    │
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  HierarchicalPlanner (EP2)                                       │
│  Clasifica → COMPARISON | STATS_QUERY | RECOMMENDATION | EXTERNAL│
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  FAISS IndexFlatIP — semantic_search (EP2)                       │
│  384 dims coseno · ~360 docs indexados                           │
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  create_react_agent — LangGraph (EP2)                            │
│  query_league_stats | compare_leagues | recommend_training | arxiv│
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  ObservabilityTracker · end_trace()  (IL3.1 IE1/IE2)            │
│  TraceLogger · persist_trace()       (IL3.2 IE3/IE4)            │
│  chat_history.jsonl persistido       (IL3.4 IE7)                 │
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│  Dashboard HTML (Plotly.js)  generate_dashboard.py (IE5)        │
│  KPIs · Latencia · Éxito/Error · Tools · Recursos · Anomalías   │
└──────────────────────────────────────────────────────────────────┘
```

---

## Archivos de salida

| Archivo | Formato | Contenido |
|---|---|---|
| `metrics.jsonl` | JSONL | Métricas por consulta (latencia, CPU, RAM, errores) |
| `traces.jsonl` | JSONL | Trazas completas del pipeline |
| `agent_traces.log` | TEXT | Log estructurado legible con timestamps |
| `audit_log.jsonl` | JSONL | Eventos de seguridad (hashes de contexto) |
| `chat_history.jsonl` | JSONL | Historial de conversación persistente |
| `dashboard_ep3.html` | HTML | Dashboard visual standalone (abrir en navegador) |

---

## Métricas implementadas (IL3.1)

### IE1 — Precisión, consistencia y errores
- **Tasa de éxito** (`success_rate_pct`): porcentaje de consultas sin error
- **Tasa de error** (`error_rate_pct`): porcentaje de fallos
- **Consistencia** (1 - CV_latencia): estabilidad del tiempo de respuesta
- **Distribución de tareas**: proporción por tipo (comparison, stats_query, etc.)

### IE2 — Latencia y recursos
- **Latencia total** (ms): tiempo end-to-end por consulta
- **Latencia FAISS** (ms): tiempo de búsqueda semántica
- **Latencia LLM** (ms): tiempo estimado del modelo
- **Percentil P95** (ms): latencia del 95% de las consultas
- **Memoria RAM** (MB): uso del proceso por consulta
- **CPU %**: porcentaje de CPU al finalizar la consulta
