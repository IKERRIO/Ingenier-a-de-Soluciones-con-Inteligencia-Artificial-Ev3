"""
EP3 ISY0101 — Generador de Dashboard de Monitoreo
==================================================
Implementa IE5 (IL3.1): dashboard visual interactivo con Plotly.js
que muestra métricas del agente StarCraft II v3.

Lee metrics.jsonl y traces.jsonl y produce dashboard_ep3.html
(standalone, sin servidor requerido).

Gráficos incluidos:
  1. KPI cards (latencia media, success rate, consistencia, total queries)
  2. Latencia por consulta a lo largo del tiempo (line chart)
  3. Distribución de latencia por tipo de tarea (box plot)
  4. Tasa de éxito vs error (donut chart)
  5. Uso de herramientas (bar chart horizontal)
  6. Latencia FAISS vs LLM por consulta (stacked bar)
  7. Memoria y CPU a lo largo del tiempo (dual axis)
  8. Tabla de anomalías y hallazgos de IE4
"""

import json, os, statistics, base64
from datetime import datetime

# ── Imagen de fondo embebida (planet sci-fi) ──────────────────────────────────
_BG_PATH = os.path.join(os.path.dirname(__file__), "bg_planet.jpg")
BG_IMAGE_B64 = ""
if os.path.exists(_BG_PATH):
    with open(_BG_PATH, "rb") as _f:
        BG_IMAGE_B64 = base64.b64encode(_f.read()).decode()

# ── Cargar datos ─────────────────────────────────────────────────────────────
def load_jsonl(path):
    records = []
    if not os.path.exists(path):
        return records
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass
    return records

metrics = load_jsonl("metrics.jsonl")
traces  = load_jsonl("traces.jsonl")

# ── Calcular KPIs ─────────────────────────────────────────────────────────────
n         = len(metrics)
latencies = [m["latency_ms"] for m in metrics]
successes = [m["success"] for m in metrics]
memories  = [m["memory_mb"] for m in metrics]
cpus      = [m["cpu_percent"] for m in metrics]

mean_lat    = round(statistics.mean(latencies), 1) if latencies else 0
stdev_lat   = round(statistics.stdev(latencies), 1) if len(latencies) > 1 else 0
success_pct = round(sum(successes)/max(n,1)*100, 1)
error_pct   = round(100 - success_pct, 1)
consistency = round(1 - stdev_lat/max(mean_lat,1), 3)

tool_counts = {}
for m in metrics:
    for t in m.get("tools_used",[]):
        tool_counts[t] = tool_counts.get(t, 0) + 1

task_lat = {}
for m in metrics:
    tt = m.get("task_type","general")
    task_lat.setdefault(tt, []).append(m["latency_ms"])

# Anomalías (IE4)
anomalies = [m for m in metrics if m["latency_ms"] > 4000 or not m["success"]]

# ── Preparar series para Plotly ───────────────────────────────────────────────
timestamps    = [m["timestamp"] for m in metrics]
lat_series    = [m["latency_ms"] for m in metrics]
faiss_series  = [m.get("faiss_ms",0) for m in metrics]
llm_series    = [m.get("llm_ms",0) for m in metrics]
mem_series    = [m["memory_mb"] for m in metrics]
cpu_series    = [m["cpu_percent"] for m in metrics]
queries_short = [m["query"][:35]+"…" if len(m["query"])>35 else m["query"] for m in metrics]

tools_labels = list(tool_counts.keys())
tools_values = list(tool_counts.values())

task_labels = list(task_lat.keys())
task_means  = [round(statistics.mean(v),1) for v in task_lat.values()]

# Colores por task type
TASK_COLORS = {
    "comparison"    : "#4F8EF7",
    "stats_query"   : "#27AE60",
    "recommendation": "#F39C12",
    "external"      : "#9B59B6",
    "general"       : "#E74C3C",
}
bar_colors_task = [TASK_COLORS.get(t,"#95A5A6") for t in task_labels]

# ── Construir HTML ─────────────────────────────────────────────────────────────
anomaly_rows = ""
for a in anomalies[:8]:
    row_class = "anomaly-row" if a["latency_ms"] > 4000 else "error-row"
    anomaly_rows += f"""
    <tr class="{row_class}">
        <td>{a.get("trace_id","—")}</td>
        <td>{a.get("timestamp","")[:19]}</td>
        <td>{a.get("query","")[:50]}</td>
        <td>{a.get("task_type","—")}</td>
        <td>{a["latency_ms"]:.0f} ms</td>
        <td>{"✅" if a["success"] else "❌"}</td>
        <td>{a.get("error_msg","—") or "—"}</td>
    </tr>"""

html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>EP3 Dashboard — StarCraft II Agent v3</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.26.0/plotly.min.js"></script>
<style>
  :root {{
    --bg: #0a0c12; --card: rgba(20,23,40,0.82); --border: rgba(79,142,247,0.18);
    --text: #e8eaf6; --muted: #8892a4; --accent: #4F8EF7;
    --green: #27AE60; --red: #E74C3C; --orange: #F39C12; --purple: #9B59B6;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #0a0c12 {"url('data:image/jpeg;base64," + BG_IMAGE_B64 + "') center/cover no-repeat fixed" if BG_IMAGE_B64 else ""};
    color: var(--text); font-family: 'Segoe UI', system-ui, sans-serif; min-height: 100vh;
  }}
  body::before {{
    content: ''; position: fixed; inset: 0;
    background: linear-gradient(160deg, rgba(5,8,20,0.78) 0%, rgba(10,15,35,0.85) 60%, rgba(5,8,18,0.92) 100%);
    z-index: 0; pointer-events: none;
    {"display: none;" if not BG_IMAGE_B64 else ""}
  }}
  .container, header, footer {{ position: relative; z-index: 1; }}
  header {{ background: rgba(15,17,30,0.75); border-bottom: 1px solid var(--border); padding: 20px 32px; backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); }}
  header h1 {{ font-size: 1.5rem; color: var(--accent); font-weight: 700; }}
  header p {{ color: var(--muted); font-size: 0.85rem; margin-top: 4px; }}
  .badge {{ display:inline-block; background:#4F8EF722; color:var(--accent); border:1px solid var(--accent); border-radius:4px; padding:2px 8px; font-size:0.72rem; margin-left:8px; vertical-align:middle; }}
  .container {{ max-width: 1400px; margin: 0 auto; padding: 24px 32px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 24px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px 24px; backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); }}
  .kpi .label {{ font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); margin-bottom: 8px; }}
  .kpi .value {{ font-size: 2rem; font-weight: 700; line-height: 1; }}
  .kpi .sub   {{ font-size: 0.78rem; color: var(--muted); margin-top: 6px; }}
  .kpi.green .value {{ color: var(--green); }}
  .kpi.blue  .value {{ color: var(--accent); }}
  .kpi.orange.value {{ color: var(--orange); }}
  .kpi.purple .value {{ color: var(--purple); }}
  .charts-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 24px; }}
  .chart-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); }}
  .chart-card.wide {{ grid-column: 1 / -1; }}
  .chart-card h2 {{ font-size: 0.88rem; color: var(--muted); margin-bottom: 14px; text-transform: uppercase; letter-spacing: 0.07em; }}
  .table-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; margin-bottom: 24px; backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); }}
  .table-card h2 {{ font-size: 0.88rem; color: var(--muted); margin-bottom: 14px; text-transform: uppercase; letter-spacing: 0.07em; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.8rem; }}
  th {{ color: var(--muted); font-weight: 600; padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--border); text-transform: uppercase; letter-spacing: 0.05em; font-size: 0.72rem; }}
  td {{ padding: 9px 12px; border-bottom: 1px solid var(--border)22; }}
  .anomaly-row td {{ color: var(--orange); }}
  .error-row td {{ color: var(--red); }}
  footer {{ text-align: center; color: var(--muted); font-size: 0.78rem; padding: 24px; border-top: 1px solid var(--border); }}
  @media (max-width: 900px) {{ .kpi-grid {{ grid-template-columns: repeat(2,1fr); }} .charts-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>🎮 StarCraft II Agent — Dashboard EP3 <span class="badge">ISY0101</span> <span class="badge">IL3.1 IE5</span></h1>
  <p>Monitoreo de observabilidad · {n} consultas registradas · Generado {datetime.now().strftime('%d/%m/%Y %H:%M')}</p>
</header>

<div class="container">

  <!-- KPIs -->
  <div class="kpi-grid">
    <div class="kpi blue">
      <div class="label">Latencia Media</div>
      <div class="value">{mean_lat:.0f}<span style="font-size:1rem"> ms</span></div>
      <div class="sub">σ = {stdev_lat} ms</div>
    </div>
    <div class="kpi {'green' if success_pct >= 90 else 'orange'}">
      <div class="label">Tasa de Éxito</div>
      <div class="value">{success_pct}<span style="font-size:1rem">%</span></div>
      <div class="sub">{sum(successes)}/{n} consultas exitosas</div>
    </div>
    <div class="kpi purple">
      <div class="label">Consistencia</div>
      <div class="value">{consistency:.2f}</div>
      <div class="sub">Inverso del CV de latencia</div>
    </div>
    <div class="kpi blue">
      <div class="label">Total Consultas</div>
      <div class="value">{n}</div>
      <div class="sub">{len(anomalies)} anomalías detectadas</div>
    </div>
  </div>

  <!-- Gráficos fila 1 -->
  <div class="charts-grid">
    <div class="chart-card wide">
      <h2>📈 Latencia por consulta — línea de tiempo (IE2)</h2>
      <div id="chart-latency-time"></div>
    </div>
  </div>

  <!-- Gráficos fila 2 -->
  <div class="charts-grid">
    <div class="chart-card">
      <h2>🍩 Tasa éxito vs error (IE1)</h2>
      <div id="chart-success-donut"></div>
    </div>
    <div class="chart-card">
      <h2>🔧 Uso de herramientas (IE1)</h2>
      <div id="chart-tools"></div>
    </div>
  </div>

  <!-- Gráficos fila 3 -->
  <div class="charts-grid">
    <div class="chart-card">
      <h2>⏱️ Latencia media por tipo de tarea (IE4)</h2>
      <div id="chart-task-lat"></div>
    </div>
    <div class="chart-card">
      <h2>🏗️ Desglose FAISS vs LLM por consulta (IE2)</h2>
      <div id="chart-faiss-llm"></div>
    </div>
  </div>

  <!-- Gráficos fila 4 -->
  <div class="charts-grid">
    <div class="chart-card wide">
      <h2>💾 Memoria RAM y CPU a lo largo del tiempo (IE2)</h2>
      <div id="chart-resources"></div>
    </div>
  </div>

  <!-- Tabla de anomalías IE4 -->
  <div class="table-card">
    <h2>⚠️ Anomalías detectadas — Análisis IE4 ({len(anomalies)} eventos)</h2>
    <table>
      <tr><th>Trace ID</th><th>Timestamp</th><th>Query</th><th>Tipo</th><th>Latencia</th><th>Estado</th><th>Error</th></tr>
      {anomaly_rows if anomaly_rows else '<tr><td colspan="7" style="text-align:center;color:#27AE60">✅ Sin anomalías detectadas</td></tr>'}
    </table>
  </div>

</div>

<footer>EP3 — Implementación de Observabilidad | ISY0101 Ingeniería de Soluciones con IA | Duoc UC San Bernardo 2025</footer>

<script>
const PLOTLY_THEME = {{
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor : 'rgba(0,0,0,0)',
  font        : {{ color: '#e0e0e0', size: 12 }},
  xaxis       : {{ gridcolor: '#2a2d3e', zerolinecolor: '#2a2d3e' }},
  yaxis       : {{ gridcolor: '#2a2d3e', zerolinecolor: '#2a2d3e' }},
  margin      : {{ l:50, r:20, t:20, b:60 }},
}};

// ── 1. Latencia en el tiempo ──────────────────────────────────────────────
Plotly.newPlot('chart-latency-time', [
  {{
    x: {json.dumps(queries_short)},
    y: {json.dumps(lat_series)},
    mode: 'lines+markers',
    name: 'Latencia total',
    line: {{ color: '#4F8EF7', width: 2.5 }},
    marker: {{ size: 7, color: {json.dumps([('#E74C3C' if not m['success'] else '#4F8EF7') for m in metrics])}}},
    text: {json.dumps([f"{l:.0f}ms" for l in lat_series])},
    hovertemplate: '<b>%{{x}}</b><br>Latencia: %{{y:.0f}}ms<extra></extra>',
  }},
  {{
    x: {json.dumps(queries_short)},
    y: [{mean_lat}]*{n},
    mode: 'lines',
    name: 'Media',
    line: {{ color: '#F39C12', width: 1.5, dash: 'dash' }},
    hovertemplate: 'Media: {mean_lat}ms<extra></extra>',
  }}
], {{
  ...PLOTLY_THEME,
  height: 280,
  legend: {{ bgcolor: 'rgba(0,0,0,0)', font: {{ color: '#e0e0e0' }} }},
  yaxis: {{ ...PLOTLY_THEME.yaxis, title: 'ms' }},
}});

// ── 2. Donut éxito/error ─────────────────────────────────────────────────
Plotly.newPlot('chart-success-donut', [{{
  values: [{success_pct}, {error_pct}],
  labels: ['Éxito', 'Error'],
  type: 'pie',
  hole: 0.55,
  marker: {{ colors: ['#27AE60','#E74C3C'] }},
  textfont: {{ color: '#e0e0e0' }},
  hovertemplate: '<b>%{{label}}</b>: %{{value}}%<extra></extra>',
}}], {{
  ...PLOTLY_THEME,
  height: 260,
  legend: {{ bgcolor: 'rgba(0,0,0,0)' }},
  annotations: [{{ x: 0.5, y: 0.5, text: '{success_pct}%', showarrow: false, font: {{ size: 22, color: '#27AE60', weight: 700 }} }}],
}});

// ── 3. Herramientas ──────────────────────────────────────────────────────
Plotly.newPlot('chart-tools', [{{
  x: {json.dumps(tools_values)},
  y: {json.dumps(tools_labels)},
  type: 'bar',
  orientation: 'h',
  marker: {{ color: '#9B59B6', opacity: 0.85 }},
  hovertemplate: '<b>%{{y}}</b>: %{{x}} usos<extra></extra>',
}}], {{
  ...PLOTLY_THEME,
  height: 260,
  xaxis: {{ ...PLOTLY_THEME.xaxis, title: 'Invocaciones' }},
}});

// ── 4. Latencia por tipo de tarea ────────────────────────────────────────
Plotly.newPlot('chart-task-lat', [{{
  x: {json.dumps(task_labels)},
  y: {json.dumps(task_means)},
  type: 'bar',
  marker: {{ color: {json.dumps(bar_colors_task)}, opacity: 0.85 }},
  hovertemplate: '<b>%{{x}}</b><br>Media: %{{y:.0f}} ms<extra></extra>',
}}], {{
  ...PLOTLY_THEME,
  height: 260,
  yaxis: {{ ...PLOTLY_THEME.yaxis, title: 'ms' }},
}});

// ── 5. FAISS vs LLM stacked ──────────────────────────────────────────────
Plotly.newPlot('chart-faiss-llm', [
  {{
    x: {json.dumps(queries_short)},
    y: {json.dumps(faiss_series)},
    name: 'FAISS',
    type: 'bar',
    marker: {{ color: '#27AE60', opacity: 0.8 }},
    hovertemplate: 'FAISS: %{{y:.0f}}ms<extra></extra>',
  }},
  {{
    x: {json.dumps(queries_short)},
    y: {json.dumps(llm_series)},
    name: 'LLM',
    type: 'bar',
    marker: {{ color: '#4F8EF7', opacity: 0.8 }},
    hovertemplate: 'LLM: %{{y:.0f}}ms<extra></extra>',
  }}
], {{
  ...PLOTLY_THEME,
  barmode: 'stack',
  height: 260,
  legend: {{ bgcolor: 'rgba(0,0,0,0)' }},
  yaxis: {{ ...PLOTLY_THEME.yaxis, title: 'ms' }},
}});

// ── 6. Memoria y CPU ─────────────────────────────────────────────────────
Plotly.newPlot('chart-resources', [
  {{
    x: {json.dumps(queries_short)},
    y: {json.dumps(mem_series)},
    name: 'Memoria (MB)',
    mode: 'lines+markers',
    yaxis: 'y',
    line: {{ color: '#F39C12', width: 2 }},
    hovertemplate: 'RAM: %{{y:.1f}} MB<extra></extra>',
  }},
  {{
    x: {json.dumps(queries_short)},
    y: {json.dumps(cpu_series)},
    name: 'CPU (%)',
    mode: 'lines+markers',
    yaxis: 'y2',
    line: {{ color: '#9B59B6', width: 2 }},
    hovertemplate: 'CPU: %{{y:.1f}}%<extra></extra>',
  }}
], {{
  ...PLOTLY_THEME,
  height: 280,
  legend: {{ bgcolor: 'rgba(0,0,0,0)' }},
  yaxis : {{ ...PLOTLY_THEME.yaxis, title: 'RAM (MB)', side: 'left' }},
  yaxis2: {{ ...PLOTLY_THEME.yaxis, title: 'CPU (%)', overlaying: 'y', side: 'right', showgrid: false }},
}});
</script>
</body>
</html>"""

out_path = "dashboard_ep3.html"
with open(out_path, "w", encoding="utf-8") as f:
    f.write(html)

print(f"✅ Dashboard generado: {out_path}")
print(f"   KPIs: latencia={mean_lat}ms | éxito={success_pct}% | consistencia={consistency} | anomalías={len(anomalies)}")
