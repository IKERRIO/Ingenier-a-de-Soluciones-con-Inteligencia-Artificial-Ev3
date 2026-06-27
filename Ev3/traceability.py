"""
EP3 ISY0101 — Módulo de Trazabilidad y Análisis de Logs
========================================================
Implementa IL3.2 (IE3, IE4):
  - IE3: Logging estructurado de cada etapa del pipeline del agente
         (plan → FAISS → tools → LLM → respuesta)
  - IE4: Análisis de patrones, anomalías y cuellos de botella en los logs

Autores : Iker Justo / Equipo ISY0101
Curso   : ISY0101 — Ingeniería de Soluciones con IA
Instituto: Duoc UC — Sede San Bernardo
"""

import logging
import json
import uuid
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional


# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN DEL LOGGER ESTRUCTURADO
# ─────────────────────────────────────────────────────────────────────────────
LOG_FILE   = "agent_traces.log"
TRACE_FILE = "traces.jsonl"

def setup_logger() -> logging.Logger:
    """
    Configura el logger estructurado del agente EP3.

    - FileHandler  (DEBUG)  → agent_traces.log  (persistente para auditoría)
    - StreamHandler (INFO)  → consola (solo mensajes importantes)
    """
    logger = logging.getLogger("SC2AgentEP3")
    if logger.handlers:          # Evitar handlers duplicados en recargas
        return logger
    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Archivo: guarda TODO (DEBUG+)
    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    # Consola: solo INFO+
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


# ─────────────────────────────────────────────────────────────────────────────
# CLASE PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────
class TraceLogger:
    """
    Logger de trazabilidad para el agente StarCraft II EP3.

    Registra cada etapa del pipeline con trace IDs únicos (UUID4 truncado).
    Los logs en texto van a agent_traces.log; las trazas JSON van a traces.jsonl.

    Implementa IL3.2:
    - IE3: logging de query_start → plan → faiss → tool_call → llm_call → query_end
    - IE4: análisis de bottlenecks, errores recurrentes y queries anómalas
    """

    SLOW_THRESHOLD_MS  = 5_000   # Consulta "lenta" (> 5 s)
    ANOMALY_MEMORY_PCT = 90.0    # Uso de memoria anómalo

    def __init__(self):
        self.logger = setup_logger()
        self.traces: List[dict] = []
        self._load_existing()

    # ── Carga histórica ──────────────────────────────────────────────────────
    def _load_existing(self):
        if Path(TRACE_FILE).exists():
            with open(TRACE_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            self.traces.append(json.loads(line))
                        except Exception:
                            pass

    # ── Generación de IDs ────────────────────────────────────────────────────
    @staticmethod
    def new_trace_id() -> str:
        """Genera un trace ID corto y único (8 caracteres hex)."""
        return str(uuid.uuid4())[:8]

    # ── Logging de pipeline ──────────────────────────────────────────────────
    def log_query_start(self, trace_id: str, query: str, task_type: str):
        """IE3: Inicio de consulta — registra pregunta y tipo de tarea."""
        self.logger.info(
            f"[{trace_id}] QUERY_START | task={task_type} | "
            f"query=\"{query[:80]}\""
        )

    def log_plan(self, trace_id: str, steps: List[str], task_type: str):
        """IE3: Plan jerárquico generado por HierarchicalPlanner."""
        self.logger.debug(
            f"[{trace_id}] PLAN_CREATED | type={task_type} | "
            f"steps={len(steps)} | {steps}"
        )

    def log_faiss_retrieval(self, trace_id: str, k: int, latency_ms: float, docs_found: int):
        """IE3: Resultado de búsqueda semántica FAISS (memoria LP)."""
        self.logger.debug(
            f"[{trace_id}] FAISS_SEARCH | k_requested={k} | "
            f"docs_found={docs_found} | latency={latency_ms:.1f}ms"
        )

    def log_tool_call(
        self,
        trace_id : str,
        tool_name: str,
        args     : str,
        success  : bool,
        latency_ms: float = 0.0,
    ):
        """IE3: Invocación de herramienta LangChain (@tool)."""
        if success:
            self.logger.debug(
                f"[{trace_id}] TOOL_CALL | tool={tool_name} | "
                f"args=\"{args[:60]}\" | latency={latency_ms:.1f}ms | OK"
            )
        else:
            self.logger.warning(
                f"[{trace_id}] TOOL_ERROR | tool={tool_name} | "
                f"args=\"{args[:60]}\" | FAILED"
            )

    def log_llm_call(self, trace_id: str, latency_ms: float, tokens_est: int):
        """IE3: Llamada al LLM (GPT-4o via GitHub Models)."""
        self.logger.debug(
            f"[{trace_id}] LLM_CALL | latency={latency_ms:.1f}ms | "
            f"tokens_est={tokens_est}"
        )

    def log_memory_update(self, trace_id: str, history_len: int):
        """IE3: Actualización de WindowMemory (memoria de corto plazo)."""
        self.logger.debug(
            f"[{trace_id}] MEMORY_CP_UPDATE | history_len={history_len} | "
            f"window_k=3"
        )

    def log_query_end(
        self,
        trace_id  : str,
        total_ms  : float,
        success   : bool,
        memory_mb : float = 0.0,
        error     : Optional[str] = None,
    ):
        """
        IE3: Cierre de consulta.
        IE4: Detecta automáticamente latencia anómala.
        """
        if not success:
            self.logger.error(
                f"[{trace_id}] QUERY_FAILED | total={total_ms:.1f}ms | "
                f"error=\"{error}\""
            )
        elif total_ms > self.SLOW_THRESHOLD_MS:
            self.logger.warning(
                f"[{trace_id}] QUERY_SLOW ⚠️ | total={total_ms:.1f}ms "
                f"(umbral={self.SLOW_THRESHOLD_MS}ms) | "
                f"mem={memory_mb:.1f}MB"
            )
        else:
            self.logger.info(
                f"[{trace_id}] QUERY_OK | total={total_ms:.1f}ms | "
                f"mem={memory_mb:.1f}MB"
            )

    # ── Persistencia de trazas ───────────────────────────────────────────────
    def persist_trace(self, trace: dict):
        """Guarda la traza completa en el archivo JSONL."""
        self.traces.append(trace)
        with open(TRACE_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(trace, ensure_ascii=False) + "\n")

    # ── Análisis de logs (IE3, IE4) ──────────────────────────────────────────
    def analyze_logs(self) -> Dict[str, Any]:
        """
        IE3: Examina logs para identificar errores y cuellos de botella.
        IE4: Detecta patrones y anomalías en los registros.

        Returns un dict con hallazgos y recomendaciones.
        """
        if not self.traces:
            return {"status": "SIN_DATOS", "message": "No hay trazas registradas aún."}

        # ── IE3: Análisis de errores ─────────────────────────────────────────
        errors       = [t for t in self.traces if not t.get("success", True)]
        error_msgs   = [t.get("error_msg", "unknown") for t in errors]
        error_counts = dict(Counter(error_msgs))

        # ── IE3: Bottleneck de herramientas ─────────────────────────────────
        tool_errors: Dict[str, int] = {}
        for t in self.traces:
            for tool in t.get("tools_used", []):
                if not t.get("success", True):
                    tool_errors[tool] = tool_errors.get(tool, 0) + 1

        # ── IE4: Queries anómalas (latencia alta) ────────────────────────────
        slow_queries = [
            {
                "trace_id" : t.get("trace_id"),
                "query"    : t.get("query", "")[:60],
                "latency_ms": t.get("latency_ms", 0),
                "task_type": t.get("task_type", ""),
            }
            for t in self.traces
            if t.get("latency_ms", 0) > self.SLOW_THRESHOLD_MS
        ]
        slow_queries.sort(key=lambda x: x["latency_ms"], reverse=True)

        # ── IE4: Patrón de task_type más lento ──────────────────────────────
        task_latencies: Dict[str, List[float]] = {}
        for t in self.traces:
            tt  = t.get("task_type", "general")
            lat = t.get("latency_ms", 0)
            task_latencies.setdefault(tt, []).append(lat)
        task_avg_lat = {
            tt: round(sum(lats) / len(lats), 1)
            for tt, lats in task_latencies.items()
        }

        # ── IE4: Bottleneck principal ────────────────────────────────────────
        n      = len(self.traces)
        n_err  = len(errors)
        if n_err / max(n, 1) > 0.10:
            bottleneck = "ALTA_TASA_ERROR — Verificar API key y límites de rate"
        elif slow_queries:
            bottleneck = "LATENCIA_ALTA — Posible saturación del LLM o red"
        else:
            bottleneck = "Ninguno — sistema operando normalmente"

        return {
            "total_traces"       : n,
            "error_count"        : n_err,
            "error_rate_pct"     : round(n_err / n * 100, 1),
            "error_patterns"     : error_counts,
            "tool_errors"        : tool_errors,
            "slow_queries_count" : len(slow_queries),
            "slow_queries_sample": slow_queries[:3],
            "task_avg_latency_ms": task_avg_lat,
            "bottleneck"         : bottleneck,
            "recommendation"     : (
                "Implementar retry con backoff exponencial en LLM calls; "
                "agregar caché de respuestas frecuentes (TTL=10min)."
                if n_err > 0 else
                "Mantener monitoreo activo; considerar cache de queries frecuentes."
            ),
        }
