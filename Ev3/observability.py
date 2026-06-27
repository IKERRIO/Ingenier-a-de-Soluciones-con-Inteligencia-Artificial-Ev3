"""
EP3 ISY0101 — Módulo de Observabilidad y Métricas
==================================================
Implementa IL3.1 (IE1, IE2):
  - IE1: métricas de precisión, consistencia y frecuencia de errores
  - IE2: métricas de latencia y uso de recursos (CPU, memoria)

Extiende el agente StarCraft II v2 (EP2) con capacidad de monitoreo completo.

Autores : Iker justo / Equipo ISY0101
Curso   : ISY0101 — Ingeniería de Soluciones con IA
Instituto: Duoc UC — Sede San Bernardo
"""

import time
import json
import os
import statistics
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any
from datetime import datetime

# psutil es opcional — si no está instalado, métricas de recursos usan valores simulados
try:
    import psutil
    _PSUTIL = True
except ImportError:
    _PSUTIL = False


# ─────────────────────────────────────────────────────────────────────────────
# DATACLASS DE MÉTRICAS
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class QueryMetric:
    """
    Registro de métricas para una consulta individual.

    Campos IL3.1 IE1 (precisión / consistencia / errores):
      - success        : resultado exitoso (True/False)
      - error_msg      : descripción del error si hubo fallo
      - task_type      : tipo de tarea clasificada por el planificador
      - tools_used     : herramientas LangChain invocadas
      - response_length: longitud de la respuesta generada (proxy de completitud)

    Campos IL3.1 IE2 (latencia / recursos):
      - latency_ms    : tiempo total de respuesta en ms
      - faiss_ms      : latencia de búsqueda semántica FAISS
      - llm_ms        : latencia estimada del LLM
      - cpu_percent   : % CPU al finalizar la consulta
      - memory_mb     : RAM usada por el proceso (MB)
      - tokens_est    : tokens estimados (input+output)
    """
    trace_id      : str
    timestamp     : str
    query         : str
    latency_ms    : float
    faiss_ms      : float
    llm_ms        : float
    success       : bool
    error_msg     : Optional[str]
    tools_used    : List[str]
    response_length: int
    plan_steps    : int
    task_type     : str
    cpu_percent   : float
    memory_mb     : float
    tokens_est    : int


# ─────────────────────────────────────────────────────────────────────────────
# TRACKER PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────
class ObservabilityTracker:
    """
    Tracker de observabilidad para el agente StarCraft II EP3.

    Uso típico:
        tracker = ObservabilityTracker()
        ctx = tracker.start_trace()
        # ... ejecutar consulta ...
        metric = tracker.end_trace(ctx, trace_id="abc", query="...", ...)
        print(tracker.summary())
    """

    METRICS_FILE = "metrics.jsonl"

    def __init__(self):
        self.metrics: List[QueryMetric] = []
        self._pid = os.getpid()
        self._load_existing()

    # ── Carga histórica ───────────────────────────────────────────────────────
    def _load_existing(self):
        """Carga métricas previas del archivo JSONL para continuar el historial."""
        if not os.path.exists(self.METRICS_FILE):
            return
        with open(self.METRICS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                    self.metrics.append(QueryMetric(**d))
                except Exception:
                    pass

    # ── Inicio de medición ────────────────────────────────────────────────────
    def start_trace(self) -> dict:
        """
        Inicia la medición de una nueva consulta.
        Devuelve un contexto que debe pasarse a end_trace().
        """
        ctx = {
            "t0"        : time.perf_counter(),
            "mem_before": self._get_memory_mb(),
            "cpu_before": self._get_cpu_pct(),
        }
        return ctx

    # ── Sub-timers ─────────────────────────────────────────────────────────────
    def mark_faiss_start(self, ctx: dict):
        ctx["faiss_t0"] = time.perf_counter()

    def mark_faiss_end(self, ctx: dict):
        ctx["faiss_ms"] = (time.perf_counter() - ctx.get("faiss_t0", ctx["t0"])) * 1000

    def mark_llm_start(self, ctx: dict):
        ctx["llm_t0"] = time.perf_counter()

    def mark_llm_end(self, ctx: dict):
        ctx["llm_ms"] = (time.perf_counter() - ctx.get("llm_t0", ctx["t0"])) * 1000

    # ── Fin de medición ────────────────────────────────────────────────────────
    def end_trace(
        self,
        ctx       : dict,
        trace_id  : str,
        query     : str,
        success   : bool,
        tools_used: List[str],
        response  : str,
        plan_steps: int,
        task_type : str,
        error_msg : Optional[str] = None,
    ) -> QueryMetric:
        """
        Finaliza la medición, construye el QueryMetric y lo persiste.
        """
        total_ms  = (time.perf_counter() - ctx["t0"]) * 1000
        faiss_ms  = ctx.get("faiss_ms", 0.0)
        llm_ms    = ctx.get("llm_ms",   total_ms * 0.7)   # estimado si no marcado

        metric = QueryMetric(
            trace_id       = trace_id,
            timestamp      = datetime.now().isoformat(timespec="seconds"),
            query          = query[:200],
            latency_ms     = round(total_ms, 2),
            faiss_ms       = round(faiss_ms, 2),
            llm_ms         = round(llm_ms, 2),
            success        = success,
            error_msg      = error_msg,
            tools_used     = tools_used,
            response_length= len(response),
            plan_steps     = plan_steps,
            task_type      = task_type,
            cpu_percent    = round(self._get_cpu_pct(), 2),
            memory_mb      = round(self._get_memory_mb(), 2),
            tokens_est     = len(query.split()) + len(response.split()),
        )

        self.metrics.append(metric)
        self._persist(metric)
        return metric

    # ── Persistencia ──────────────────────────────────────────────────────────
    def _persist(self, metric: QueryMetric):
        with open(self.METRICS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(metric), ensure_ascii=False) + "\n")

    # ── Helpers de recursos ───────────────────────────────────────────────────
    def _get_memory_mb(self) -> float:
        if _PSUTIL:
            return psutil.Process(self._pid).memory_info().rss / 1_048_576
        return 0.0

    def _get_cpu_pct(self) -> float:
        if _PSUTIL:
            return psutil.cpu_percent(interval=None)
        return 0.0

    # ── Resumen estadístico ────────────────────────────────────────────────────
    def summary(self) -> Dict[str, Any]:
        """
        Genera resumen estadístico completo de las métricas acumuladas.

        Cubre IE1 (precisión, consistencia, errores) e IE2 (latencia, recursos).
        """
        m = self.metrics
        if not m:
            return {"total_queries": 0, "message": "Sin métricas aún."}

        latencies  = [x.latency_ms  for x in m]
        memories   = [x.memory_mb   for x in m]
        successes  = [x.success      for x in m]
        faiss_lats = [x.faiss_ms    for x in m]
        llm_lats   = [x.llm_ms      for x in m]

        # Consistencia: inverso del CV (coeficiente de variación)
        mean_lat = statistics.mean(latencies)
        std_lat  = statistics.stdev(latencies) if len(latencies) > 1 else 0
        consistency = round(1 - (std_lat / mean_lat), 3) if mean_lat > 0 else 1.0

        # Uso de herramientas
        tool_counts: Dict[str, int] = {}
        for x in m:
            for t in x.tools_used:
                tool_counts[t] = tool_counts.get(t, 0) + 1

        # Tipos de tarea
        task_counts: Dict[str, int] = {}
        for x in m:
            task_counts[x.task_type] = task_counts.get(x.task_type, 0) + 1

        # Percentil 95
        p95 = sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) >= 20 else max(latencies)

        n = len(m)
        success_n = sum(successes)

        return {
            # IE1
            "total_queries"    : n,
            "success_rate_pct" : round(success_n / n * 100, 1),
            "error_rate_pct"   : round((n - success_n) / n * 100, 1),
            "consistency_score": consistency,
            "task_distribution": task_counts,
            # IE2
            "latency": {
                "mean_ms"  : round(mean_lat, 1),
                "median_ms": round(statistics.median(latencies), 1),
                "stdev_ms" : round(std_lat, 1),
                "min_ms"   : round(min(latencies), 1),
                "max_ms"   : round(max(latencies), 1),
                "p95_ms"   : round(p95, 1),
            },
            "faiss_latency_mean_ms": round(statistics.mean(faiss_lats), 1),
            "llm_latency_mean_ms"  : round(statistics.mean(llm_lats), 1),
            "memory": {
                "mean_mb": round(statistics.mean(memories), 1),
                "max_mb" : round(max(memories), 1),
            },
            "tools_usage": tool_counts,
        }
