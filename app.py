"""SandOps · L07 — Última milla sin NPT (pantalla de pitch).
Entradas: OpenWells (plan + NPT contractual), OpenWells de pads cercanos, lecciones aprendidas y workflow de riesgos.
Motor determinista: ultima_milla.py · Mapa: mapa.py. Datos de ejemplo y costos SIMULADOS.
"""
import html
from io import StringIO
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
import ultima_milla as U
import mapa as M

st.set_page_config(page_title="SandOps", layout="wide", initial_sidebar_state="collapsed")
esc = html.escape
TZ = "America/Argentina/Buenos_Aires"
AHORA = pd.Timestamp.now(tz=TZ).floor("h")


def k(x):  # USD compacto
    return f"USD {x / 1000:,.0f}k".replace(",", ".") if abs(x) >= 1000 else f"USD {x:,.0f}"


st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');
:root{--bg:#0a0f1a;--pn:#111827;--pn2:#0f172a;--ln:#1f2a3d;--tx:#e6edf7;--mu:#8b9bb4;--ok:#22c55e;--bd:#ef4444;--ac:#38bdf8}
html,body,[data-testid=stAppViewContainer],.stApp{background:var(--bg)!important;color:var(--tx);font-family:Inter,system-ui,sans-serif}
header[data-testid=stHeader],#MainMenu,footer,[data-testid=stToolbar],[data-testid=stDecoration]{display:none!important}
.block-container{padding:.55rem 1rem 0!important;max-width:100%}
[data-testid=stVerticalBlock]{gap:.5rem}
h1,h2,h3,h4,p,label,span,div{color:var(--tx)}
.kp{display:grid;grid-template-columns:auto repeat(4,minmax(0,1fr));gap:10px;align-items:stretch;min-height:74px;margin-bottom:6px}
.brand{font-weight:900;font-size:22px;display:flex;align-items:center;padding:0 8px 0 2px}.brand b{color:var(--ac)}
.kk{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:8px 14px;border-left:5px solid var(--c);min-height:70px}
.kk small{display:block;font-size:11px;color:var(--mu);font-weight:600;letter-spacing:.4px}
.kk b{font-size:30px;font-weight:900;line-height:1.05;color:var(--c)}
.cc{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:12px 14px;margin-bottom:10px}
.cc .t{display:flex;justify-content:space-between;align-items:center}
.cc .t span{font-weight:800;font-size:15px}.cc .t em{font-style:normal;font:800 12px Inter;padding:2px 9px;border-radius:99px;background:rgba(234,179,8,.15);color:#fde047}
.cc .s{font-size:11.5px;color:var(--mu);margin:1px 0 6px}
.cc .g{display:grid;grid-template-columns:86px 1fr;gap:10px;align-items:center}
.cc .n{font-size:36px;font-weight:900;line-height:1}.cc .n small{font-size:12px;color:var(--mu);font-weight:600}
.bar2{display:flex;flex-direction:column;gap:4px}
.bar2 div{display:flex;align-items:center;gap:6px;font:800 13.5px Inter;white-space:nowrap}
.bar2 i{display:block;height:12px;border-radius:6px}
.pp{background:var(--pn);border:1px solid var(--ln);border-top:4px solid var(--c);border-radius:12px;padding:8px 10px;text-align:center}
.pp .h{font-weight:900;font-size:14px;color:var(--c)}.pp .l{font-size:11px;color:var(--mu);min-height:28px;line-height:1.25}
.pp .n{font-size:28px;font-weight:900;line-height:1.05}.pp .n small{font-size:11px;color:var(--mu);font-weight:600}
.pp .r{font:800 13px Inter;color:#fca5a5}.pp .v{font:800 15px Inter;color:#86efac}
.pp .ic{font-size:11px;color:var(--mu);margin-top:4px;line-height:1.3}
.hk{display:flex;gap:8px;flex-wrap:wrap}
.hk span{font:700 12px Inter;padding:5px 10px;border-radius:99px;background:var(--pn2);border:1px solid #334155;color:#cbd5e1}
.hk span b{color:var(--ac)}
.ttl{font:800 11.5px Inter;letter-spacing:.8px;color:var(--mu);margin:0 0 5px}
[data-testid=stPopover] button{background:transparent!important;border:1px solid var(--ln)!important;color:var(--mu)!important;min-height:28px;padding:0 8px}
iframe{border-radius:12px}
</style>""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def cargar(*files):
    plan, hist, lecc, wf = U.leer_entradas(*files)
    prog = U.programa_plan(plan)
    return plan, hist, lecc, wf, prog, U.camiones(prog)


# configuración discreta (subir archivos reales y costo del bundle)
cfg = st.columns([12, 1])
with cfg[1]:
    with st.popover("⚙"):
        f_plan = st.file_uploader("OpenWells · plan del pad", type="csv")
        f_hist = st.file_uploader("OpenWells · pads cercanos", type="csv")
        f_lecc = st.file_uploader("Lecciones aprendidas", type="csv")
        f_wf = st.file_uploader("Workflow de riesgos", type="csv")
        bundle = st.slider("Bundle parado (USD/día)", 80_000, 300_000, U.BUNDLE_DIA, 10_000)
        otros = st.slider("Otros servicios 24/7 (% bundle)", 0, 80, int(U.OTROS_PCT * 100), 5) / 100

plan, hist, lecc, wf, prog, cams = cargar(f_plan, f_hist, f_lecc, f_wf)
CH = U.costo_h(bundle, otros)


@st.cache_data(show_spinner="Simulando…")
def analizar(wf_json, ch, n):
    w = pd.read_json(StringIO(wf_json))
    P = U.peores(prog, cams, w, ch)
    W = U.combinar([v["ev"] for v in P.values()])
    base, props = U.propuestas(prog, cams, W, ch)
    R = U.riesgo_esperado(prog, cams, w, ch)
    return P, W, base, props, R


P, W, baseW, props, R = analizar(wf.to_json(), CH, len(prog))
con = props[0]
esperado = float(R.esperado.sum())

with cfg[0]:
    st.markdown(
        '<div class="kp"><div class="brand">SAND<b>OPS</b></div>'
        f'<div class="kk" style="--c:#ef4444"><small>PEOR ESCENARIO · NPT</small><b>{baseW["npt"]:.1f} h</b></div>'
        f'<div class="kk" style="--c:#ef4444"><small>PÉRDIDA OPERADORA</small><b>−{k(baseW["costo"])}</b></div>'
        f'<div class="kk" style="--c:#22c55e"><small>RECUPERABLE</small><b>+{k(max(p["ahorro"] for p in props))}</b></div>'
        f'<div class="kk" style="--c:#f59e0b"><small>RIESGO ESPERADO DEL PAD</small><b>{k(esperado)}</b></div></div>',
        unsafe_allow_html=True)

c1, c2, c3 = st.columns([1.05, 0.85, 1.35])

# ------------------------------------------------------------------ mapa
with c1:
    tramo_txt = {"S1": "acceso Añelo", "S2": "RP 7", "S3": "RP 17", "S4": "ripio"}
    riesgos = []
    for r in wf.itertuples():
        if r.tipo == "lluvia":
            riesgos.append({"tramo": "S4", "prob": r.probabilidad, "tipo": "clima", "texto": f"Lluvia · ripio {r.duracion_h:.0f} h"})
        elif r.tipo == "viento":
            riesgos.append({"tramo": "S2", "prob": r.probabilidad, "tipo": "clima", "texto": f"Viento {r.duracion_h:.0f} h"})
        elif r.tipo == "corte":
            riesgos.append({"tramo": r.tramo, "prob": r.probabilidad, "tipo": "rutas", "texto": f"Corte {tramo_txt.get(r.tramo, '')} {r.duracion_h:.0f} h"})
        else:
            riesgos.append({"tramo": "ALL", "prob": r.probabilidad, "tipo": "paro", "texto": f"Paro {r.duracion_h:.0f} h"})
    components.html(M.html_mapa(riesgos, alto=690), height=696)

# ------------------------------------------------------------------ peor condición por contingencia
with c2:
    st.markdown('<div class="ttl">PEOR CONDICIÓN POR CONTINGENCIA</div>', unsafe_allow_html=True)
    icon = {"Clima": "🌦 Clima", "Rutas": "🚧 Rutas", "Paro": "✊ Paro"}
    items = list(P.items()) + [("Las tres", {"npt": baseW["npt"], "perdida": baseW["costo"],
                                             "ganado": max(p["ahorro"] for p in props), "fila": None})]
    mx = max(v["perdida"] for _, v in items) or 1
    html_c = ""
    for cont, v in items:
        r = v["fila"]
        if r is not None:
            sub = (f'{r["tipo"].capitalize()}' + (f' {tramo_txt.get(r["tramo"], "")}' if isinstance(r["tramo"], str) else "")
                   + f' · {r["duracion_h"]:.0f} h')
            badge = f'<em>{r["probabilidad"]:.0%}</em>'
            nom = icon[cont]
        else:
            sub, badge, nom = "Clima + rutas + paro", '<em style="background:rgba(239,68,68,.18);color:#fca5a5">peor caso</em>', "⚠ Las tres"
        g = max(0, v["ganado"])
        html_c += (f'<div class="cc"><div class="t"><span>{nom}</span>{badge}</div><div class="s">{esc(sub)}</div>'
                   f'<div class="g"><div class="n">{v["npt"]:.1f}<small> h</small></div><div class="bar2">'
                   f'<div style="color:#fca5a5"><i style="width:{v["perdida"] / mx * 100:.0f}%;background:#ef4444"></i>−{k(v["perdida"])}</div>'
                   f'<div style="color:#86efac"><i style="width:{g / mx * 100:.0f}%;background:#22c55e"></i>+{k(g)}</div>'
                   f'</div></div></div>')
    st.markdown(html_c, unsafe_allow_html=True)

# ------------------------------------------------------------------ propuestas + impacto
with c3:
    st.markdown('<div class="ttl">PROPUESTAS FRENTE AL PEOR ESCENARIO</div>', unsafe_allow_html=True)
    colores = {"Conservadora": "#22c55e", "Normal": "#38bdf8", "Optimista": "#f59e0b"}
    iconos = {"Conservadora": "🛡 Pile 8 etapas · Allen standby · anticipar",
              "Normal": "⚡ Despacho anticipado · Allen · picada", "Optimista": "👁 Monitorear · picada"}
    fin_plan = float(prog.inicio.max() + U.ETAPA_H)
    cols = st.columns(3)
    for col, p in zip(cols, props):
        col.markdown(f'<div class="pp" style="--c:{colores[p["nombre"]]}"><div class="h">{p["nombre"].upper()}</div>'
                     f'<div class="l">{iconos[p["nombre"]]}</div>'
                     f'<div class="n">{p["npt"]:.1f}<small> h NPT</small></div>'
                     f'<div class="r">−{k(p["total"])} · +{p["fin_h"] - fin_plan:.0f} h</div>'
                     f'<div class="v">+{k(max(0, p["ahorro"]))}</div></div>', unsafe_allow_html=True)

    fig = go.Figure()
    filas_g = [("Plan", None, "#64748b")] + [(p["nombre"], p, colores[p["nombre"]]) for p in props]
    for yi, (nm, p, colr) in enumerate(filas_g):
        y = len(filas_g) - yi
        d = None if p is None else p["sim"]["etapas"]
        ini = prog.inicio if d is None else d.ini
        et = prog.etapa if d is None else d.etapa
        fig.add_trace(go.Bar(base=list(ini), x=[U.ETAPA_H] * len(ini), y=[y] * len(ini), orientation="h", width=0.62,
                             marker=dict(color=colr, line=dict(width=0.6, color="#0a0f1a")), customdata=list(et),
                             hovertemplate=nm + " · %{customdata}<extra></extra>", showlegend=False))
        if d is not None:
            w = d[d.npt > 0.01]
            if len(w):
                fig.add_trace(go.Bar(base=w.ini - w.npt, x=w.npt, y=[y] * len(w), orientation="h", width=0.62,
                                     marker=dict(color="#ef4444", pattern=dict(shape="/")),
                                     hovertemplate="NPT %{x:.1f} h<extra></extra>", showlegend=False))
                fig.add_annotation(x=float(d.fin.max()), y=y, text=f"+{p['fin_h'] - fin_plan:.0f} h", showarrow=False,
                                   xanchor="left", xshift=6, font=dict(color="#fca5a5", size=13, family="Inter"))
    for kk, colr in (("clima", "#f59e0b"), ("corte", "#ef4444")):
        if W.get(kk):
            fig.add_vrect(x0=W[kk]["ini"], x1=W[kk]["fin"], fillcolor=colr, opacity=0.1, line_width=0,
                          annotation_text={"clima": "🌦", "corte": "🚧"}[kk], annotation_position="top left")
    if W.get("paro"):
        fig.add_vrect(x0=W["paro"][0], x1=W["paro"][1], fillcolor="#7c3aed", opacity=0.14, line_width=0,
                      annotation_text="✊", annotation_position="top left")
    fig.add_vline(x=fin_plan, line=dict(color="#e6edf7", dash="dot", width=1.5))
    hmax = max(p["fin_h"] for p in props) + 8
    fig.update_layout(height=360, margin=dict(l=4, r=4, t=18, b=4), barmode="overlay", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="#0f172a", font=dict(color="#e6edf7", family="Inter", size=12),
                      xaxis=dict(range=[0, hmax], showticklabels=False, gridcolor="#1f2a3d", title=None),
                      yaxis=dict(tickvals=list(range(len(filas_g), 0, -1)), ticktext=[f[0] for f in filas_g],
                                 tickfont=dict(size=13, color="#e6edf7"), gridcolor="#1f2a3d"))
    st.markdown('<div class="ttl" style="margin-top:4px">PROGRAMA DEL PAD · PLAN VS. CADA PROPUESTA</div>', unsafe_allow_html=True)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    # disparadores de preguntas para el jurado
    peso_paro = float(R[R.contingencia == "Paro"].esperado.sum() / esperado) if esperado else 0
    st.markdown(
        '<div class="hk">'
        f'<span>1 h de NPT = <b>{k(CH)}</b></span>'
        f'<span>✊ paro = <b>{peso_paro:.0%}</b> del riesgo</span>'
        f'<span>Pile <b>4 → 8</b> etapas</span>'
        f'<span>Allen <b>{U.viaje_base("allen"):.1f} h</b> vs Añelo <b>{U.viaje_base():.1f} h</b></span>'
        f'<span>Anticipar <b>10 h</b></span>'
        f'<span>NPT contrato <b>{plan.npt_plan_h.sum():.1f} h</b></span>'
        '</div>', unsafe_allow_html=True)
