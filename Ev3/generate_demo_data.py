"""
EP3 ISY0101 — Generador de Datos Demo
======================================
Simula ejecuciones del agente StarCraft II v3 para poblar
los archivos JSONL de métricas y trazas, permitiendo demostrar
el dashboard sin necesidad del API key.

Cubre IE1, IE2, IE3, IE4 (datos realistas para visualización).
"""

import json, random, time, uuid
from datetime import datetime, timedelta


random.seed(42)

QUERIES_DEMO = [
    ("Compara el APM entre Professional y Bronze.",    "comparison",   ["compare_leagues"],        2, 1),
    ("¿Cuántas horas practican los de Diamond?",       "stats_query",  ["query_league_stats"],      2, 1),
    ("¿Cómo subo de Gold a Platinum?",                "recommendation",["recommend_training"],      3, 1),
    ("En base a eso, ¿cuánto con 15h semanales?",     "general",      ["query_league_stats"],      2, 1),
    ("Papers sobre APM en StarCraft II.",             "external",     ["fetch_arxiv_papers"],       2, 1),
    ("Estadísticas de liga Master.",                  "stats_query",  ["query_league_stats"],       2, 1),
    ("Compara Silver y Platinum.",                    "comparison",   ["compare_leagues"],          2, 1),
    ("¿Qué es el NumberOfPACs?",                      "general",      [],                           1, 1),
    ("Recomienda entrenamiento para Bronze.",          "recommendation",["recommend_training"],      3, 1),
    ("Comparación completa Bronze vs Professional.",  "comparison",   ["compare_leagues","query_league_stats"], 4, 1),
    ("Papers sobre IA en e-sports.",                  "external",     ["fetch_arxiv_papers"],       2, 1),
    ("Latencia de Gold.",                             "stats_query",  ["query_league_stats"],       2, 1),
    ("¿Cómo subir de Master a GrandMaster?",         "recommendation",["recommend_training"],      3, 1),
    ("Diferencia de edad entre ligas.",               "comparison",   ["compare_leagues"],          2, 1),
    ("Estadísticas de Bronze.",                       "stats_query",  ["query_league_stats"],       2, 1),
]

# Distribución de latencias (ms) por tipo de tarea
LATENCY_PARAMS = {
    "comparison"    : (3200, 600),
    "stats_query"   : (1800, 300),
    "recommendation": (2900, 500),
    "external"      : (4100, 800),
    "general"       : (2100, 400),
}

BASE_MEMORY_MB = 245.0

metrics_out = []
traces_out  = []

base_time = datetime.now() - timedelta(hours=2)

for i, (query, task_type, tools, plan_steps, _) in enumerate(QUERIES_DEMO):
    mu, sigma  = LATENCY_PARAMS[task_type]
    latency    = max(500, random.gauss(mu, sigma))
    faiss_ms   = random.gauss(80, 20)
    llm_ms     = latency * random.uniform(0.55, 0.75)
    success    = random.random() > 0.08       # 8% error rate para demostrar IE3
    memory_mb  = BASE_MEMORY_MB + random.gauss(0, 5)
    cpu_pct    = random.gauss(15, 4)
    resp_len   = int(random.gauss(400, 80))
    tokens_est = int(len(query.split()) + resp_len/5)
    ts         = (base_time + timedelta(minutes=i*8)).isoformat(timespec="seconds")
    trace_id   = str(uuid.uuid4())[:8]
    err_msg    = ("APIError: rate limit exceeded" if not success else None)

    metrics_out.append({
        "trace_id"      : trace_id,
        "timestamp"     : ts,
        "query"         : query,
        "latency_ms"    : round(latency, 2),
        "faiss_ms"      : round(abs(faiss_ms), 2),
        "llm_ms"        : round(abs(llm_ms), 2),
        "success"       : success,
        "error_msg"     : err_msg,
        "tools_used"    : tools,
        "response_length": resp_len,
        "plan_steps"    : plan_steps,
        "task_type"     : task_type,
        "cpu_percent"   : round(abs(cpu_pct), 2),
        "memory_mb"     : round(abs(memory_mb), 2),
        "tokens_est"    : tokens_est,
    })

    traces_out.append({
        "trace_id"  : trace_id,
        "timestamp" : ts,
        "query"     : query[:200],
        "latency_ms": round(latency, 2),
        "faiss_ms"  : round(abs(faiss_ms), 2),
        "llm_ms"    : round(abs(llm_ms), 2),
        "success"   : success,
        "error_msg" : err_msg,
        "tools_used": tools,
        "task_type" : task_type,
        "plan_steps": plan_steps,
        "memory_mb" : round(abs(memory_mb), 2),
        "cpu_percent": round(abs(cpu_pct), 2),
    })

# Guardar JSONL
with open("metrics.jsonl","w",encoding="utf-8") as f:
    for m in metrics_out:
        f.write(json.dumps(m, ensure_ascii=False) + "\n")

with open("traces.jsonl","w",encoding="utf-8") as f:
    for t in traces_out:
        f.write(json.dumps(t, ensure_ascii=False) + "\n")

print(f"✅ Generados {len(metrics_out)} registros en metrics.jsonl y traces.jsonl")
