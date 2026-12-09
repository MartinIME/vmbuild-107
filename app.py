"""SandOps · L07 — Última milla sin NPT.
Entradas: OpenWells (plan del pad y NPT contractual), OpenWells histórico de pads cercanos, lecciones aprendidas
y el workflow de riesgos (probabilidad de clima, cortes y paros por lectura de noticias).
Motor determinista: ultima_milla.py · Mapa: mapa.py. Datos de ejemplo y costos SIMULADOS.
"""
import html
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
import ultima_milla as U
import mapa as M

st.set_page_config(page_title="SandOps · Última milla", layout="wide", initial_sidebar_state="collapsed")
esc = html.escape
TZ = "America/Argentina/Buenos_Aires"
AHORA = pd.Timestamp.now(tz=TZ).floor("h")


def reloj(h, dia=False):
    return (AHORA + pd.Timedelta(hours=h)).strftime("%d/%m %H:%M" if dia else "%H:%M")


st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root{--bg:#0a0f1a;--pn:#111827;--pn2:#0f172a;--ln:#1f2a3d;--tx:#e6edf7;--mu:#8b9bb4;--ok:#22c55e;--wa:#f59e0b;--bd:#ef4444;--ac:#38bdf8}
html,body,[data-testid=stAppViewContainer],.stApp{background:var(--bg)!important;color:var(--tx);font-family:Inter,system-ui,sans-serif}
header[data-testid=stHeader],#MainMenu,footer,[data-testid=stToolbar],[data-testid=stDecoration]{display:none!important}
.block-container{padding:.5rem 1rem 0!important;max-width:100%}
[data-testid=stVerticalBlock]{gap:.45rem}
h1,h2,h3,h4,p,label,span,div{color:var(--tx)}
.bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.brand{font-weight:800;font-size:19px}.brand b{color:var(--ac)}
.tag{font:600 11px Inter;padding:3px 9px;border-radius:99px;border:1px solid var(--ln);color:var(--mu);white-space:nowrap}
.tag.in{border-color:#14532d;color:#86efac}.tag.sim{border-color:#7c3aed;color:#c4b5fd}
.h4{font-size:11.5px;letter-spacing:.8px;color:var(--mu);font-weight:700;margin:0 0 6px}
.pn{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:10px 12px}
.ct{background:var(--pn2);border:1px solid var(--ln);border-radius:10px;padding:8px 10px;margin-bottom:7px}
.ct .top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.ct .nm{font-weight:800;font-size:14.5px}.ct .pr{font:700 11px Inter;color:#fcd34d;white-space:nowrap}
.ct .cond{font-size:11.5px;color:var(--mu);margin:1px 0 5px}
.ct .row{display:grid;grid-template-columns:72px 1fr 1fr;gap:8px;align-items:center}
.ct .npt{font-size:22px;font-weight:800;line-height:1}.ct .npt small{font-size:11px;color:var(--mu);font-weight:500;display:block}
.money{border-radius:7px;padding:4px 7px;font-size:11px;line-height:1.25}
.money b{display:block;font-size:14.5px}
.lost{background:rgba(239,68,68,.12);color:#fca5a5}.lost b{color:#fca5a5}
.won{background:rgba(34,197,94,.12);color:#86efac}.won b{color:#86efac}
.ct .hist{font-size:10.5px;color:#64748b;margin-top:4px}
.ch{display:flex;justify-content:space-between;font-size:11.5px;color:var(--mu);padding:1px 0}.ch b{color:var(--tx)}
.pp{background:var(--pn2);border:1px solid var(--ln);border-left:4px solid var(--c);border-radius:10px;padding:7px 10px;margin-bottom:6px}
.pp .t{display:flex;justify-content:space-between;align-items:baseline}.pp .t b{font-size:14px}.pp .t span{font-size:11px;color:var(--mu)}
.pp ul{margin:3px 0 0;padding-left:16px}.pp li{font-size:12px;line-height:1.35}
.pp .lc{font-size:10.5px;color:#7dd3fc;margin-top:3px}
.imp{width:100%;border-collapse:collapse;font-size:11.5px}.imp th{color:var(--mu);font-weight:600;text-align:right;padding:3px 4px;border-bottom:1px solid var(--ln)}
.imp th:first-child,.imp td:first-child{text-align:left}.imp td{padding:4px;text-align:right;border-bottom:1px solid var(--ln);white-space:nowrap}
.imp td.r{color:#fca5a5}.imp td.g{color:#86efac}
.imp,.imp tr,.imp td,.imp th{border-left:0!important;border-right:0!important;border-top:0!important}
[data-testid=stPopover] button{background:var(--pn2)!important;border:1px solid var(--ln)!important;color:var(--tx)!important;min-height:30px;padding:2px 10px}
iframe{border-radius:12px}
</style>""", unsafe_allow_html=True)

# ------------------------------------------------------------------ entradas
top = st.columns([5, 1.1])
with top[1]:
    with st.popover("📂 Fuentes de datos"):
        st.caption("Cargá los archivos reales; sin archivos se usan los ejemplos (simulados).")
        f_plan = st.file_uploader("OpenWells · plan de fractura del pad + NPT contractual", type="csv")
        f_hist = st.file_uploader("OpenWells · NPT de pads cercanos", type="csv")
        f_lecc = st.file_uploader("Lecciones aprendidas", type="csv")
        f_wf = st.file_uploader("Workflow de riesgos (probabilidades)", type="csv")
        bundle = st.slider("Bundle parado (USD/día)", 80_000, 300_000, U.BUNDLE_DIA, 10_000)
        otros = st.slider("Otros servicios 24/7 (% del bundle)", 0, 80, int(U.OTROS_PCT * 100), 5) / 100


@st.cache_data(show_spinner=False)
def cargar(*files):
    plan, hist, lecc, wf = U.leer_entradas(*files)
    prog = U.programa_plan(plan)
    return plan, hist, lecc, wf, prog, U.camiones(prog)


plan, hist, lecc, wf, prog, cams = cargar(f_plan, f_hist, f_lecc, f_wf)
CH = U.costo_h(bundle, otros)


@st.cache_data(show_spinner="Simulando peores condiciones…")
def analizar(wf_json, ch, nplan):
    from io import StringIO
    w = pd.read_json(StringIO(wf_json))
    P = U.peores(prog, cams, w, ch)
    W = U.combinar([v["ev"] for v in P.values()])
    base, props = U.propuestas(prog, cams, W, ch)
    return P, W, base, props


P, W, baseW, props = analizar(wf.to_json(), CH, len(prog))
npt_contrato = float(plan.npt_plan_h.sum())

with top[0]:
    st.markdown(f'<div class="bar"><span class="brand">SAND<b>OPS</b> · Última milla</span>'
                f'<span class="tag in">● OpenWells plan del pad · {len(plan)} etapas</span>'
                f'<span class="tag in">● OpenWells pads cercanos · {len(hist)} NPT</span>'
                f'<span class="tag in">● Lecciones aprendidas · {len(lecc)}</span>'
                f'<span class="tag in">● Workflow de riesgos · {len(wf)} alertas</span>'
                f'<span class="tag sim">EJEMPLO · {U.usd(CH)}/h de NPT</span></div>',
                unsafe_allow_html=True)

c1, c2, c3 = st.columns([1.12, 0.95, 1.25])

# ------------------------------------------------------------------ 1. mapa
with c1:
    tramo_txt = {"S1": "acceso planta / Añelo", "S2": "RP 7", "S3": "RP 17", "S4": "ripio de yacimiento"}
    riesgos = []
    for r in wf.itertuples():
        if r.tipo == "lluvia":
            riesgos.append({"tramo": "S4", "prob": r.probabilidad, "tipo": "clima", "texto": f"Lluvia: ripio cerrado {r.duracion_h:.0f} h"})
        elif r.tipo == "viento":
            riesgos.append({"tramo": "S2", "prob": r.probabilidad, "tipo": "clima", "texto": f"Viento fuerte {r.duracion_h:.0f} h"})
        elif r.tipo == "corte":
            riesgos.append({"tramo": r.tramo, "prob": r.probabilidad, "tipo": "rutas",
                            "texto": f"Corte {tramo_txt.get(r.tramo, r.tramo)} {r.duracion_h:.0f} h"})
        else:
            riesgos.append({"tramo": "ALL", "prob": r.probabilidad, "tipo": "paro", "texto": f"Paro de transporte {r.duracion_h:.0f} h"})
    st.markdown('<div class="h4">CAMINO DE LA ARENA · PLANTA YPF-AESA AÑELO → PAD · CONTINGENCIA ALLEN</div>', unsafe_allow_html=True)
    components.html(M.html_mapa(riesgos, alto=640), height=650)
    st.markdown('<div style="font-size:10.5px;color:#64748b;margin-top:-6px">Trazados aproximados. Color del tramo según la probabilidad '
                'del workflow: verde &lt;15% · ámbar 15–30% · rojo ≥30%. Celeste punteado: ruta desde Allen. Gris: picada alternativa.</div>',
                unsafe_allow_html=True)

# ------------------------------------------------------------------ 2. peor condición por contingencia
with c2:
    st.markdown('<div class="h4">NPT · PEOR CONDICIÓN DE CADA CONTINGENCIA</div>', unsafe_allow_html=True)
    nombres = {"Clima": "🌦 Clima", "Rutas": "🚧 Rutas", "Paro": "✊ Paro de transporte"}
    cards = ""
    for cont, v in P.items():
        r = pd.Series(v["fila"])
        cond = (f'{r.tipo.capitalize()}' + (f' en {tramo_txt.get(r.tramo, "")}' if isinstance(r.tramo, str) and r.tramo else "")
                + f' · {r.duracion_h:.0f} h · desde {reloj(r.inicio_h)} · {esc(str(r.fuente))}')
        h = hist[hist.contingencia == cont]
        htxt = f'Pads cercanos: {len(h)} eventos, máx. {h.npt_h.max():.0f} h de NPT' if len(h) else "Sin antecedentes"
        cards += (f'<div class="ct"><div class="top"><span class="nm">{nombres[cont]}</span><span class="pr">prob. {r.probabilidad:.0%}</span></div>'
                  f'<div class="cond">{cond}</div><div class="row"><div class="npt">{v["npt"]:.1f} h<small>NPT</small></div>'
                  f'<div class="money lost">Pérdida<b>−{U.usd(v["perdida"])}</b></div>'
                  f'<div class="money won">Recuperable<b>+{U.usd(max(0, v["ganado"]))}</b></div></div>'
                  f'<div class="hist">{htxt} · respuesta: {esc(v["resp"])}</div></div>')
    best_tot = min(p["total"] for p in props)
    cards += (f'<div class="ct" style="border-color:#7f1d1d"><div class="top"><span class="nm">Las tres juntas</span>'
              f'<span class="pr">peor caso</span></div><div class="cond">Combinación de las peores condiciones</div>'
              f'<div class="row"><div class="npt">{baseW["npt"]:.1f} h<small>NPT</small></div>'
              f'<div class="money lost">Pérdida<b>−{U.usd(baseW["costo"])}</b></div>'
              f'<div class="money won">Recuperable<b>+{U.usd(max(0, baseW["costo"] - best_tot))}</b></div></div></div>')
    st.markdown(cards, unsafe_allow_html=True)
    st.markdown(f'<div class="pn" style="padding:8px 10px">'
                f'<div class="ch">Bundle parado (wireline + tapones + fractura)<b>{U.usd(bundle)}/día</b></div>'
                f'<div class="ch">Otros servicios 24/7 en locación ({otros:.0%})<b>{U.usd(bundle * otros)}/día</b></div>'
                f'<div class="ch">Costo de 1 h de NPT para la operadora<b>{U.usd(CH)}</b></div>'
                f'<div class="ch">NPT previsto por plan y contrato (OpenWells)<b>{npt_contrato:.1f} h</b></div></div>',
                unsafe_allow_html=True)

# ------------------------------------------------------------------ 3. propuestas e impactos
with c3:
    st.markdown(f'<div class="h4">PROPUESTAS FRENTE AL PEOR ESCENARIO · {baseW["npt"]:.1f} h DE NPT SIN ACTUAR</div>', unsafe_allow_html=True)
    colores = {"Conservadora": "#22c55e", "Normal": "#38bdf8", "Optimista": "#f59e0b"}
    lecc_map = {"Conservadora": "Paro", "Normal": "Clima", "Optimista": "Rutas"}
    html_p = ""
    for p in props:
        lc = lecc[lecc.contingencia == lecc_map[p["nombre"]]]
        lc_txt = f'Lección {esc(lc.iloc[0].pad)}: {esc(lc.iloc[0].accion)}' if len(lc) else ""
        html_p += (f'<div class="pp" style="--c:{colores[p["nombre"]]}"><div class="t"><b>{p["nombre"]} · {esc(p["lema"])}</b>'
                   f'<span>logística {U.usd(p["costo_log"])}</span></div>'
                   f'<ul>{"".join(f"<li>{esc(a)}</li>" for a in p["acciones"][:3])}</ul>'
                   + (f'<div class="lc">{lc_txt}</div>' if lc_txt else "") + '</div>')
    st.markdown(html_p, unsafe_allow_html=True)

    fin_plan = float(prog.inicio.max() + U.ETAPA_H)
    filas = "".join(
        f'<tr><td><b style="color:{colores[p["nombre"]]}">{p["nombre"]}</b></td>'
        f'<td class="r">{p["npt"]:.1f} h</td><td>{p["etapas_afectadas"]}</td><td class="r">+{p["fin_h"] - fin_plan:.1f} h</td>'
        f'<td class="r">−{U.usd(p["total"])}</td><td class="g">+{U.usd(max(0, p["ahorro"]))}</td></tr>' for p in props)
    st.markdown(f'<div class="pn" style="padding:8px 10px"><div class="h4">IMPACTOS · OPERACIÓN Y OPERADORA</div>'
                f'<table class="imp"><tr><th>Propuesta</th><th>NPT</th><th>Etapas demoradas</th><th>Fin del pad</th>'
                f'<th>Costo total</th><th>Ahorro vs. no actuar</th></tr>{filas}</table></div>', unsafe_allow_html=True)

    # programa sintético: plan vs cada propuesta
    fig = go.Figure()
    filas_g = [("Plan OpenWells", None, "#64748b")] + [(p["nombre"], p, colores[p["nombre"]]) for p in props]
    for yi, (nm, p, colr) in enumerate(filas_g):
        y = len(filas_g) - yi
        if p is None:
            ini, npt, et = prog.inicio, [0] * len(prog), prog.etapa
        else:
            d = p["sim"]["etapas"]
            ini, npt, et = d.ini, d.npt, d.etapa
        fig.add_trace(go.Bar(base=list(ini), x=[U.ETAPA_H] * len(ini), y=[y] * len(ini), orientation="h", width=0.6,
                             marker=dict(color=colr, line=dict(width=0.5, color="#0a0f1a")), customdata=list(et),
                             hovertemplate=nm + " · %{customdata}<extra></extra>", showlegend=False))
        if p is not None:
            d = p["sim"]["etapas"]
            w = d[d.npt > 0.01]
            if len(w):
                fig.add_trace(go.Bar(base=w.ini - w.npt, x=w.npt, y=[y] * len(w), orientation="h", width=0.6,
                                     marker=dict(color="#ef4444", pattern=dict(shape="/")),
                                     hovertemplate="NPT %{x:.1f} h<extra></extra>", showlegend=False))
    for k, colr in (("clima", "#f59e0b"), ("corte", "#ef4444")):
        if W.get(k):
            fig.add_vrect(x0=W[k]["ini"], x1=W[k]["fin"], fillcolor=colr, opacity=0.08, line_width=0)
    if W.get("paro"):
        fig.add_vrect(x0=W["paro"][0], x1=W["paro"][1], fillcolor="#7c3aed", opacity=0.12, line_width=0)
    fig.add_vline(x=fin_plan, line=dict(color="#e6edf7", dash="dot", width=1))
    hmax = max(p["fin_h"] for p in props) + 1
    ticks = list(range(0, int(hmax) + 1, 24))
    fig.update_layout(height=205, margin=dict(l=4, r=4, t=4, b=4), barmode="overlay", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="#0f172a", font=dict(color="#cbd5e1", family="Inter", size=11),
                      xaxis=dict(range=[0, hmax], tickvals=ticks, ticktext=[reloj(t, True) for t in ticks], gridcolor="#1f2a3d"),
                      yaxis=dict(tickvals=list(range(len(filas_g), 0, -1)), ticktext=[f[0] for f in filas_g], gridcolor="#1f2a3d"))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.markdown('<div style="font-size:10.5px;color:#64748b;margin-top:-8px">Programa del pad: plan de OpenWells contra cada propuesta '
                'en el peor escenario. Rojo: NPT. Línea punteada: fin según plan. Franjas: ventanas de clima, corte y paro.</div>',
                unsafe_allow_html=True)
