"""
StarCraft II Performance Intelligence Agent — v3 (EP3)
======================================================
EP3 ISY0101 — Ingeniería de Soluciones con IA

Extiende el agente EP2 (v2) con observabilidad completa:

  IL3.1 (IE1, IE2) — Métricas de observabilidad:
    · ObservabilityTracker: latencia, precisión, consistencia,
      frecuencia de errores, uso de CPU y memoria

  IL3.2 (IE3, IE4) — Trazabilidad y análisis de logs:
    · TraceLogger: logging estructurado de cada etapa del pipeline
    · Análisis automático de bottlenecks y anomalías

  IL3.3 (IE6) — Seguridad y ética:
    · SecurityEthicsLayer: validación de inputs, anti-prompt-injection,
      rate limiting, audit trail, privacidad de respuestas

  IL3.4 (IE7) — Escalabilidad y sostenibilidad:
    · Recomendaciones automáticas basadas en métricas observadas
    · Historial persistente de conversación (chat_history logs)

Mantiene toda la funcionalidad del EP2:
  · LangChain + LangGraph (create_react_agent)
  · WindowMemory k=3 (memoria de corto plazo)
  · FAISS IndexFlatIP coseno (memoria de largo plazo)
  · HierarchicalPlanner
  · 4 herramientas especializadas (query, compare, recommend, arxiv)

Autores : Iker Justo / Equipo ISY0101
Curso   : ISY0101 — Ingeniería de Soluciones con IA
Instituto: Duoc UC — Sede San Bernardo
"""

import warnings, os, json, time, threading, sys, requests
import numpy as np
import pandas as pd
from datetime import datetime
from typing import Optional, List

warnings.filterwarnings("ignore")
os.environ["TOKENIZERS_PARALLELISM"] = "false"

from dotenv import load_dotenv

# ── LangChain / LangGraph ────────────────────────────────────────────────────
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

# Compatibilidad con distintas versiones de LangGraph
try:
    from langgraph.prebuilt import create_react_agent
except ImportError:
    from langchain.agents import AgentExecutor, create_react_agent  # fallback

# ── FAISS + Embeddings ───────────────────────────────────────────────────────
import faiss
from sentence_transformers import SentenceTransformer

# ── EP2 base modules ─────────────────────────────────────────────────────────
from memory_config import build_semantic_index, semantic_search
from planner       import HierarchicalPlanner

# ── EP3 observabilidad ────────────────────────────────────────────────────────
from observability     import ObservabilityTracker
from traceability      import TraceLogger
from security_ethics   import SecurityEthicsLayer

load_dotenv()

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN GLOBAL
# ─────────────────────────────────────────────────────────────────────────────
CSV_PATH     = os.getenv("CSV_PATH",     "starcraft_limpio.csv")
EMBED_MODEL  = "all-MiniLM-L6-v2"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

LEAGUE_NAMES = {
    1: "Bronze", 2: "Silver",  3: "Gold",    4: "Platinum",
    5: "Diamond",6: "Master",  7: "GrandMaster", 8: "Professional",
}

_df: pd.DataFrame = None


# ─────────────────────────────────────────────────────────────────────────────
# SPINNER (heredado de v2)
# ─────────────────────────────────────────────────────────────────────────────
class Spinner:
    FRAMES = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    def __init__(self, msg, color="\033[96m"):
        self.msg=msg; self.color=color; self.reset="\033[0m"
        self.verde="\033[92m"; self.rojo="\033[91m"
        self._stop=threading.Event()
        self._t=threading.Thread(target=self._spin, daemon=True)
    def _spin(self):
        i=0
        while not self._stop.is_set():
            sys.stdout.write(f"\r  {self.color}{self.FRAMES[i%len(self.FRAMES)]}{self.reset} {self.msg}...")
            sys.stdout.flush(); time.sleep(0.08); i+=1
    def __enter__(self): self._t.start(); return self
    def __exit__(self, exc_type, *_):
        self._stop.set(); self._t.join()
        sym = f"{self.verde}✅{self.reset}" if exc_type is None else f"{self.rojo}❌{self.reset}"
        sys.stdout.write(f"\r  {sym} {self.msg}        \n"); sys.stdout.flush()


# ─────────────────────────────────────────────────────────────────────────────
# CARGA DE DATOS
# ─────────────────────────────────────────────────────────────────────────────
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, sep=";", decimal=",")
    for col in df.columns:
        if df[col].dtype == object:
            try:
                df[col] = pd.to_numeric(df[col].str.replace(",","."), errors="coerce")
            except Exception:
                pass
    df = df.dropna(subset=["APM","LeagueIndex","ActionLatency"])
    df["LeagueName"] = df["LeagueIndex"].map(LEAGUE_NAMES)
    return df


# ─────────────────────────────────────────────────────────────────────────────
# HERRAMIENTAS (heredadas de v2)
# ─────────────────────────────────────────────────────────────────────────────
@tool
def query_league_stats(league_name: str) -> str:
    """
    Consulta estadísticas agregadas de una liga específica de StarCraft II.
    Acepta: Bronze, Silver, Gold, Platinum, Diamond, Master, GrandMaster, Professional.
    """
    global _df
    name_map = {v.lower(): k for k, v in LEAGUE_NAMES.items()}
    idx = name_map.get(league_name.strip().lower())
    if idx is None:
        return f"Liga '{league_name}' no reconocida. Usa: {list(LEAGUE_NAMES.values())}"
    g = _df[_df["LeagueIndex"]==idx]
    if g.empty:
        return f"No hay datos para la liga {league_name}."
    return (
        f"Estadísticas de {league_name} (nivel {idx}/8) — {len(g)} partidas:\n"
        f"  APM promedio       : {g['APM'].mean():.1f}\n"
        f"  ActionLatency (ms) : {g['ActionLatency'].mean():.1f}\n"
        f"  SelectByHotkeys    : {g['SelectByHotkeys'].mean():.4f}\n"
        f"  NumberOfPACs       : {g['NumberOfPACs'].mean():.4f}\n"
        f"  HoursPerWeek       : {g['HoursPerWeek'].mean():.1f}\n"
        f"  TotalHours         : {g['TotalHours'].mean():.0f}\n"
        f"  Edad promedio      : {g['Age'].mean():.1f} años"
    )


@tool
def compare_leagues(league_a: str, league_b: str) -> str:
    """Compara dos ligas en todas las métricas clave con diferencias porcentuales."""
    global _df
    name_map = {v.lower(): k for k, v in LEAGUE_NAMES.items()}
    ia = name_map.get(league_a.strip().lower())
    ib = name_map.get(league_b.strip().lower())
    if ia is None or ib is None:
        return "Una o ambas ligas no reconocidas."
    ga = _df[_df["LeagueIndex"]==ia]; gb = _df[_df["LeagueIndex"]==ib]
    metrics = ["APM","ActionLatency","SelectByHotkeys","NumberOfPACs","HoursPerWeek"]
    lines = [f"Comparación {league_a} vs {league_b}:"]
    for m in metrics:
        va, vb = ga[m].mean(), gb[m].mean()
        d = ((vb-va)/va*100) if va!=0 else 0
        lines.append(f"  {m:<22}: {league_a}={va:.2f}  {league_b}={vb:.2f}  (Δ {d:+.1f}%)")
    return "\n".join(lines)


@tool
def recommend_training(current_league: str) -> str:
    """Genera recomendaciones para subir de liga calculando brechas de métricas."""
    global _df
    name_map = {v.lower(): k for k, v in LEAGUE_NAMES.items()}
    idx = name_map.get(current_league.strip().lower())
    if idx is None:
        return f"Liga '{current_league}' no reconocida."
    if idx+1 > 8:
        return "Ya estás en la liga máxima (Professional)."
    gc = _df[_df["LeagueIndex"]==idx]; gn = _df[_df["LeagueIndex"]==idx+1]
    metrics = {
        "APM"           : ("aumentar","practica micro y macro constantemente"),
        "ActionLatency" : ("reducir", "entrena reflejos con micro challenges"),
        "SelectByHotkeys":("aumentar","memoriza control groups y atajos"),
        "NumberOfPACs"  : ("aumentar","cicla la cámara y el minimapa cada 2-3s"),
    }
    lines = [f"Para subir de {LEAGUE_NAMES[idx]} a {LEAGUE_NAMES[idx+1]}:"]
    for m,(dir,tip) in metrics.items():
        vc, vn = gc[m].mean(), gn[m].mean()
        lines.append(f"  • {m}: debes {dir} {abs(vn-vc):.2f} ({vc:.2f} → {vn:.2f}). Tip: {tip}.")
    return "\n".join(lines)


@tool
def fetch_arxiv_papers(topic: str) -> str:
    """Consulta arXiv para papers científicos sobre StarCraft II y e-sports."""
    import xml.etree.ElementTree as ET
    ns = "http://www.w3.org/2005/Atom"
    enriched = topic.replace(" ","+") + "+skillcraft+starcraft+esports+APM"
    url = f"https://export.arxiv.org/api/query?search_query=all:{enriched}&max_results=2&sortBy=relevance"
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent":"SC2AgentEP3/1.0"})
        root = ET.fromstring(resp.text)
        results = []
        for entry in root.findall(f"{{{ns}}}entry"):
            title   = entry.findtext(f"{{{ns}}}title","").strip()
            summary = entry.findtext(f"{{{ns}}}summary","").strip()[:300]
            if title:
                results.append(f"Título: {title}\nResumen: {summary}")
        return "\n\n".join(results) if results else "No se encontraron papers."
    except Exception as e:
        return f"Error consultando arXiv: {e}"


TOOLS = [query_league_stats, compare_leagues, recommend_training, fetch_arxiv_papers]


# ─────────────────────────────────────────────────────────────────────────────
# AGENTE V3
# ─────────────────────────────────────────────────────────────────────────────
class StarCraftAgentV3:
    """
    Agente conversacional StarCraft II — EP3 (v3).

    Extiende StarCraftAgentV2 con capa completa de observabilidad:
        - ObservabilityTracker (IL3.1): métricas de latencia, precisión y recursos
        - TraceLogger (IL3.2): trazabilidad estructurada del pipeline
        - SecurityEthicsLayer (IL3.3): seguridad, ética y privacidad
        - Historial de conversación persistente (IL3.4)
    """

    # Archivo de historial de conversación (IL3.4)
    HISTORY_FILE = "chat_history.jsonl"

    def __init__(self):
        global _df

        CYAN = "\033[96m"; BOLD = "\033[1m"; RESET = "\033[0m"
        AMARILLO = "\033[93m"

        print(f"\n{BOLD}{CYAN}{'─'*62}{RESET}")
        print(f"{BOLD}{CYAN}  🎮  StarCraft II Intelligence Agent — v3 (EP3){RESET}")
        print(f"{BOLD}{CYAN}{'─'*62}{RESET}\n")

        # ── EP3: Módulos de observabilidad ──────────────────────────────────
        with Spinner("Inicializando ObservabilityTracker (IL3.1)"):
            self.obs     = ObservabilityTracker()
            time.sleep(0.1)
        with Spinner("Inicializando TraceLogger (IL3.2)"):
            self.tracer  = TraceLogger()
            time.sleep(0.1)
        with Spinner("Inicializando SecurityEthicsLayer (IL3.3)"):
            self.security = SecurityEthicsLayer()
            time.sleep(0.1)

        # ── LLM ──────────────────────────────────────────────────────────────
        with Spinner("Configurando LLM GPT-4o (GitHub Models)"):
            self.llm = ChatOpenAI(
                model="gpt-4o",
                base_url="https://models.github.ai/inference",
                api_key=GITHUB_TOKEN,
                temperature=0.3,
            )

        # ── Dataset ──────────────────────────────────────────────────────────
        with Spinner(f"Cargando dataset SkillCraft ({CSV_PATH})"):
            _df     = load_data(CSV_PATH)
            self.df = _df
        print(f"     {AMARILLO}↳ {len(_df):,} partidas · {_df['LeagueIndex'].nunique()} ligas{RESET}")

        # ── Memoria de corto plazo (WindowMemory k=3) ─────────────────────
        self.chat_history : List = []
        self.k             = 3
        self._load_chat_history()
        print(f"  \033[92m✅\033[0m Memoria CP: WindowMemory k=3 | historial cargado ({len(self.chat_history)} msgs)")

        # ── Embeddings + FAISS ────────────────────────────────────────────
        with Spinner("Cargando embeddings (all-MiniLM-L6-v2)"):
            self.embed_model = SentenceTransformer(EMBED_MODEL)
        with Spinner("Construyendo índice FAISS (memoria LP)"):
            self.docs, self.faiss_index = build_semantic_index(self.df, self.embed_model)
        print(f"     {AMARILLO}↳ {self.faiss_index.ntotal} documentos · similitud coseno{RESET}")

        # ── Planificador ──────────────────────────────────────────────────
        with Spinner("Inicializando HierarchicalPlanner"):
            self.planner = HierarchicalPlanner()
            time.sleep(0.2)

        # ── Agente LangGraph ──────────────────────────────────────────────
        with Spinner("Montando agente LangGraph (create_react_agent)"):
            self.agent = create_react_agent(self.llm, TOOLS)
            time.sleep(0.2)

        print(f"\n{BOLD}{CYAN}{'─'*62}{RESET}")
        print(f"{BOLD}  ✅  Agente EP3 listo — observabilidad activa{RESET}")
        print(f"{BOLD}{CYAN}{'─'*62}{RESET}\n")

    # ── Historial de conversación persistente ────────────────────────────────
    def _load_chat_history(self):
        """IL3.4: Carga historial de conversación previo (máx últimas k sesiones)."""
        if not os.path.exists(self.HISTORY_FILE):
            return
        entries = []
        with open(self.HISTORY_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except Exception:
                        pass
        # Reconstruir los últimos k*2 mensajes
        for e in entries[-(self.k * 2):]:
            role, content = e.get("role"), e.get("content","")
            if role == "human":
                self.chat_history.append(HumanMessage(content=content))
            elif role == "ai":
                self.chat_history.append(AIMessage(content=content))

    def _save_to_history(self, question: str, answer: str):
        """IL3.4: Persiste los nuevos mensajes al historial."""
        with open(self.HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"role":"human","content":question,"ts":datetime.now().isoformat()}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"role":"ai",   "content":answer,  "ts":datetime.now().isoformat()}, ensure_ascii=False) + "\n")

    # ── Consulta principal ────────────────────────────────────────────────────
    def query(self, question: str, session_id: str = "default") -> dict:
        """
        Pipeline EP3 completo:
        0. SecurityEthicsLayer — validación de input (IL3.3)
        1. HierarchicalPlanner — clasificación y plan (EP2)
        2. FAISS — recuperación semántica (EP2)
        3. create_react_agent — ejecución con herramientas (EP2)
        4. WindowMemory — actualización de historial (EP2)
        5. ObservabilityTracker — registro de métricas (IL3.1)
        6. TraceLogger — logging estructurado (IL3.2)
        7. SecurityEthicsLayer — validación de output (IL3.3)
        """
        print(f"\n{'='*62}")
        print(f"❓ Pregunta: {question}")
        print(f"{'='*62}")

        # ── 0. Seguridad: validar input ──────────────────────────────────────
        is_safe, sanitized_q, reason = self.security.validate_input(question, session_id)
        if not is_safe:
            msg = self._blocked_message(reason)
            print(f"\n🔒 Consulta bloqueada ({reason}): {msg}")
            return {"question": question, "answer": msg, "blocked": True, "reason": reason}

        # ── Iniciar trazas y métricas ────────────────────────────────────────
        trace_id = self.tracer.new_trace_id()
        ctx      = self.obs.start_trace()

        # ── 1. Planificación ─────────────────────────────────────────────────
        plan = self.planner.create_plan(sanitized_q)
        self.tracer.log_query_start(trace_id, sanitized_q, plan.task_type.value)
        self.tracer.log_plan(trace_id, [s.description for s in plan.steps], plan.task_type.value)
        print(f"\n📋 Plan ({plan.task_type.value}, {len(plan.steps)} pasos):")
        for i, step in enumerate(plan.steps, 1):
            print(f"   {i}. {step.description}")

        # ── 2. Recuperación semántica FAISS ──────────────────────────────────
        self.obs.mark_faiss_start(ctx)
        semantic_ctx  = semantic_search(self.embed_model, self.faiss_index, self.docs, sanitized_q, k=3)
        self.obs.mark_faiss_end(ctx)
        faiss_ms = ctx.get("faiss_ms", 0)
        self.tracer.log_faiss_retrieval(trace_id, 3, faiss_ms, len(semantic_ctx))
        context_text  = "\n".join([d["text"][:200] for d in semantic_ctx])
        enriched_q    = f"{sanitized_q}\n\n[Contexto semántico]:\n{context_text}"

        # ── 3. Ejecutar agente ───────────────────────────────────────────────
        messages = self.chat_history[-(self.k * 2):] + [HumanMessage(content=enriched_q)]
        tools_used: List[str] = []
        success    = True
        error_msg  = None
        answer     = ""

        try:
            self.obs.mark_llm_start(ctx)
            result = self.agent.invoke({"messages": messages})
            self.obs.mark_llm_end(ctx)

            answer     = result["messages"][-1].content
            # Detectar herramientas usadas desde los mensajes intermedios
            for msg in result["messages"]:
                if hasattr(msg, "tool_calls"):
                    for tc in (msg.tool_calls or []):
                        t_name = tc.get("name","") if isinstance(tc,dict) else getattr(tc,"name","")
                        if t_name:
                            tools_used.append(t_name)
                            self.tracer.log_tool_call(trace_id, t_name, str(tc), True)

        except Exception as e:
            success   = False
            error_msg = str(e)
            answer    = f"⚠️ Error en el agente: {e}"
            self.tracer.log_query_end(trace_id, 0, False, error=error_msg)

        # ── 4. Actualizar WindowMemory + historial persistente ───────────────
        self.chat_history.append(HumanMessage(content=question))
        self.chat_history.append(AIMessage(content=answer))
        self._save_to_history(question, answer)
        self.tracer.log_memory_update(trace_id, len(self.chat_history))

        # ── 5. Métricas de observabilidad ────────────────────────────────────
        metric = self.obs.end_trace(
            ctx        = ctx,
            trace_id   = trace_id,
            query      = question,
            success    = success,
            tools_used = tools_used,
            response   = answer,
            plan_steps = len(plan.steps),
            task_type  = plan.task_type.value,
            error_msg  = error_msg,
        )
        self.tracer.log_query_end(
            trace_id  = trace_id,
            total_ms  = metric.latency_ms,
            success   = success,
            memory_mb = metric.memory_mb,
            error     = error_msg,
        )

        # ── 6. Persistir traza completa ──────────────────────────────────────
        self.tracer.persist_trace({
            "trace_id"   : trace_id,
            "timestamp"  : metric.timestamp,
            "query"      : question[:200],
            "latency_ms" : metric.latency_ms,
            "faiss_ms"   : metric.faiss_ms,
            "llm_ms"     : metric.llm_ms,
            "success"    : success,
            "error_msg"  : error_msg,
            "tools_used" : tools_used,
            "task_type"  : plan.task_type.value,
            "plan_steps" : len(plan.steps),
            "memory_mb"  : metric.memory_mb,
            "cpu_percent": metric.cpu_percent,
        })

        # ── 7. Seguridad: validar output ─────────────────────────────────────
        resp_safe, resp_reason = self.security.check_response(answer)
        if not resp_safe:
            answer = f"[Respuesta filtrada por seguridad: {resp_reason}]"

        print(f"\n💬 Respuesta:\n{answer}")
        print(f"\n📊 Métricas: latencia={metric.latency_ms:.0f}ms | "
              f"FAISS={metric.faiss_ms:.0f}ms | herramientas={tools_used} | "
              f"mem={metric.memory_mb:.1f}MB")

        return {
            "question"   : question,
            "answer"     : answer,
            "trace_id"   : trace_id,
            "latency_ms" : metric.latency_ms,
            "tools_used" : tools_used,
            "task_type"  : plan.task_type.value,
            "success"    : success,
        }

    # ── Recomendaciones de escalabilidad (IL3.4) ─────────────────────────────
    def get_scalability_recommendations(self) -> dict:
        """
        IL3.4 (IE7): Propone mejoras basadas en métricas observadas.
        Analiza patrones para aumentar escalabilidad y sostenibilidad.
        """
        summary   = self.obs.summary()
        log_analysis = self.tracer.analyze_logs()

        recs = []
        if summary.get("latency",{}).get("mean_ms",0) > 4000:
            recs.append({
                "prioridad": "ALTA",
                "área"    : "Latencia LLM",
                "problema": f"Latencia media {summary['latency']['mean_ms']}ms supera umbral de 4s",
                "acción"  : "Implementar caché de respuestas frecuentes con TTL=10min (Redis)",
                "impacto" : "Reducción estimada del 40% en latencia promedio",
            })
        if summary.get("consistency_score",1) < 0.7:
            recs.append({
                "prioridad": "MEDIA",
                "área"    : "Consistencia",
                "problema": f"Score de consistencia {summary['consistency_score']} bajo (umbral: 0.7)",
                "acción"  : "Estandarizar prompts del sistema y agregar retry con backoff",
                "impacto" : "Mayor predictibilidad de tiempos de respuesta",
            })
        if summary.get("error_rate_pct",0) > 5:
            recs.append({
                "prioridad": "ALTA",
                "área"    : "Tasa de Error",
                "problema": f"Error rate {summary['error_rate_pct']}% supera umbral del 5%",
                "acción"  : "Agregar circuit breaker para API calls + alertas automáticas",
                "impacto" : "Reducción de errores y mejora de SLA",
            })
        # Recomendación de sostenibilidad siempre presente
        recs.append({
            "prioridad": "BAJA",
            "área"    : "Sostenibilidad (IL3.4)",
            "problema": "Sin optimización activa de recursos",
            "acción"  : "Implementar model quantization + batch requests para reducir tokens",
            "impacto" : "Reducción del 20-30% en consumo de tokens y costos API",
        })

        return {
            "observability_summary" : summary,
            "log_analysis"          : log_analysis,
            "recommendations"       : recs,
            "security_audit"        : self.security.get_audit_summary(),
        }

    # ── Helper ────────────────────────────────────────────────────────────────
    @staticmethod
    def _blocked_message(reason: str) -> str:
        msgs = {
            "prompt_injection"  : "Detecté un intento de modificar mis instrucciones. Solo respondo consultas sobre StarCraft II.",
            "rate_limit_exceeded":"Has superado el límite de consultas por minuto. Espera antes de continuar.",
        }
        if reason.startswith("harmful_topic"):
            return "Esa consulta está fuera del alcance de este agente. Solo proceso preguntas sobre StarCraft II y rendimiento en e-sports."
        return msgs.get(reason, "Consulta no procesable por restricciones de seguridad.")


# ─────────────────────────────────────────────────────────────────────────────
# DEMO RÁPIDO
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    agent = StarCraftAgentV3()

    queries = [
        "Compara el APM y la latencia entre Professional y Bronze.",
        "¿Cuántas horas practican los jugadores de liga Diamond?",
        "¿Qué métricas debo mejorar para subir de Gold a Platinum?",
        "En base a lo anterior, ¿cuánto tiempo tomaría con 15 horas semanales?",
        "¿Qué dice la literatura científica sobre APM en StarCraft II?",
    ]

    results = []
    for q in queries:
        r = agent.query(q)
        results.append(r)

    with open("query_results_v3.json","w",encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # Reporte de escalabilidad
    report = agent.get_scalability_recommendations()
    print("\n\n" + "="*62)
    print("📊  REPORTE EP3 — OBSERVABILIDAD Y RECOMENDACIONES")
    print("="*62)
    import json as _j; print(_j.dumps(report, ensure_ascii=False, indent=2))
