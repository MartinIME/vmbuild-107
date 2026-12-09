"""SandOps · L07 — Plataforma de inteligencia operacional para el abastecimiento de arena por etapa.
Vaca Muerta Build 2026. Todos los datos y costos son SIMULADOS.
Motor determinista: engine.py · Agente IA con herramientas: agent.py
"""
import html
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import engine as E
import agent as A

st.set_page_config(page_title="SandOps · L07", layout="wide", initial_sidebar_state="collapsed")
ss = st.session_state
for k, v in {"cont": [], "view": "Original", "approved": False, "demo": None, "chat": [], "pendiente": None}.items():
    ss.setdefault(k, v)
if ss.pendiente is not None:          # contingencias que activó el agente en la vuelta anterior
    ss.cont, ss.pendiente, ss.view, ss.approved = ss.pendiente, None, "Original", False

# ------------------------------------------------------------------ estilo
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500&display=swap');
:root{--bg:#0a0f1a;--pn:#111827;--pn2:#0f172a;--ln:#1f2a3d;--tx:#e6edf7;--mu:#8b9bb4;--ok:#22c55e;--wa:#f59e0b;--bd:#ef4444;--ac:#38bdf8;--cu:#f97316;--sa:#eab308}
html,body,[data-testid=stAppViewContainer],.stApp{background:var(--bg)!important;color:var(--tx);font-family:Inter,system-ui,sans-serif}
header[data-testid=stHeader],#MainMenu,footer,[data-testid=stToolbar],[data-testid=stDecoration]{display:none!important}
.block-container{padding:0.8rem 1.4rem 1rem!important;max-width:1500px}
h1,h2,h3,h4,p,label,span,div{color:var(--tx)}
[data-testid=stSidebar]{background:var(--pn2)!important;border-right:1px solid var(--ln)}
.bar{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:6px 0 10px;border-bottom:1px solid var(--ln);margin-bottom:10px}
.brand{font-weight:800;font-size:20px;letter-spacing:.5px}.brand b{color:var(--ac)}
.tag{font:600 11px Inter;padding:3px 9px;border-radius:99px;border:1px solid var(--ln);color:var(--mu)}
.tag.sim{border-color:#7c3aed;color:#c4b5fd}.tag.live{border-color:var(--ok);color:var(--ok)}.tag.alert{border-color:var(--bd);color:#fca5a5;animation:pulse 1.6s infinite}
@keyframes pulse{50%{opacity:.45}}
.kp{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin-bottom:10px}
.k{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:10px 12px;position:relative;overflow:hidden}
.k:before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--c,var(--ac))}
.k .l{font-size:11.5px;color:var(--mu);font-weight:500}.k .v{font-size:24px;font-weight:800;line-height:1.2;white-space:nowrap}.k .s{font-size:11.5px;color:var(--mu)}
.chain{display:grid;grid-template-columns:1fr 46px 1fr 46px 1fr 46px 1fr 46px 1fr;align-items:stretch;background:var(--pn2);border:1px solid var(--ln);border-radius:14px;padding:10px;margin-bottom:10px}
.nd{background:var(--pn);border:1px solid var(--ln);border-top:3px solid var(--c,var(--ok));border-radius:10px;padding:8px 10px}
.nd .t{font:700 11px Inter;letter-spacing:.8px;color:var(--mu)}.nd .v{font-size:17px;font-weight:700}.nd .s{font-size:11.5px;color:var(--mu);line-height:1.35}
.cx{position:relative;align-self:center;height:4px;background:var(--ln);border-radius:4px;overflow:hidden;margin:0 4px}
.cx i{position:absolute;top:0;width:12px;height:4px;border-radius:4px;background:var(--c,var(--ac));animation:mv var(--d,2s) linear infinite}
.cx i:nth-child(2){animation-delay:calc(var(--d,2s)/-3)}.cx i:nth-child(3){animation-delay:calc(var(--d,2s)/-1.5)}
@keyframes mv{from{left:-12px}to{left:100%}}
@media (prefers-reduced-motion:reduce){.cx i,.tag.alert{animation:none}}
.pn{background:var(--pn);border:1px solid var(--ln);border-radius:14px;padding:14px 16px;margin-bottom:10px}
.pn h4{margin:0 0 8px;font-size:13px;letter-spacing:.8px;color:var(--mu);font-weight:700}
.dc{border-left:4px solid var(--c,var(--ac))}
.dc .ttl{font-size:21px;font-weight:800;line-height:1.25;margin:2px 0 8px}
.g4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:8px 0}
.g4 div{background:var(--pn2);border:1px solid var(--ln);border-radius:9px;padding:7px 9px}.g4 small{color:var(--mu);font-size:11px;display:block}.g4 b{font-size:15px}
.act{margin:6px 0 0;padding-left:18px}.act li{margin:2px 0;font-size:14px}
.why{font-size:13px;color:var(--mu);margin-top:6px}
.tb{width:100%;border-collapse:collapse;font-size:13px;border:0!important}.tb tr,.tb td,.tb th{border-left:0!important;border-right:0!important;border-top:0!important}.tb th{color:var(--mu);font-weight:600;text-align:left;padding:5px 6px;border-bottom:1px solid var(--ln)}
.tb td{padding:6px;border-bottom:1px solid var(--ln)}.tb td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.tb tr.best td{background:rgba(56,189,248,.08)}
.chip{font:700 11px Inter;padding:2px 8px;border-radius:99px;white-space:nowrap}
.r-Bajo{background:rgba(34,197,94,.15);color:#86efac}.r-Medio{background:rgba(245,158,11,.15);color:#fcd34d}.r-Alto{background:rgba(239,68,68,.15);color:#fca5a5}
.inv{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.tank{display:grid;grid-template-columns:54px 1fr;gap:10px;align-items:end}
.tk{height:150px;border:2px solid var(--ln);border-radius:8px 8px 10px 10px;position:relative;overflow:hidden;background:var(--pn2)}
.tk .f{position:absolute;left:0;right:0;bottom:0;background:linear-gradient(180deg,var(--c),color-mix(in srgb,var(--c) 55%,#000));transition:height .6s}
.tk .cm{position:absolute;left:0;right:0;border-top:2px dashed #e6edf7;opacity:.7}
.iv .h{font-weight:800;font-size:15px}.iv .r{display:flex;justify-content:space-between;font-size:12.5px;color:var(--mu);border-bottom:1px dashed var(--ln);padding:2px 0}.iv .r b{color:var(--tx)}
.demo{background:linear-gradient(90deg,rgba(124,58,237,.25),rgba(56,189,248,.12));border:1px solid #7c3aed;border-radius:12px;padding:10px 14px;margin-bottom:10px}
.demo .st{font:700 11px Inter;letter-spacing:.8px;color:#c4b5fd}.demo .tx{font-size:16px;font-weight:700}
.disp{background:#020617;border:1px solid var(--ok);border-radius:10px;padding:10px 12px;font:500 13px 'JetBrains Mono',monospace;white-space:pre-wrap;color:#bbf7d0}
.stButton>button{background:var(--pn2);border:1px solid var(--ln);color:var(--tx);border-radius:10px;font-weight:600;min-height:40px}
.stButton>button:hover{border-color:var(--ac);color:var(--ac)}
.stButton>button[kind=primary]{background:var(--ac);border-color:var(--ac);color:#04111f}
[data-testid=stButtonGroup] button,button[data-variant],button[kind^=pills],button[kind^=segmented],[data-testid^=stBaseButton-pills],[data-testid^=stBaseButton-segmented]{background:#111827!important;border:1px solid #1f2a3d!important;color:#e6edf7!important}
[data-testid=stButtonGroup] button p,button[kind^=pills] p,button[kind^=segmented] p{color:inherit!important}
button[data-variant=pills][data-selected=true],button[data-variant=pills][aria-pressed=true],button[kind=pillsActive]{background:rgba(239,68,68,.2)!important;border-color:#ef4444!important;color:#fecaca!important}
button[data-variant=segmented_control][data-selected=true],button[data-variant=segmented_control][aria-pressed=true],button[data-selected=true]:not([data-variant=pills]),button[kind=segmented_controlActive]{background:rgba(56,189,248,.2)!important;border-color:#38bdf8!important;color:#bae6fd!important}
[data-testid=stExpander]{background:var(--pn);border:1px solid var(--ln)!important;border-radius:12px}
[data-testid=stChatMessage]{background:var(--pn2)}
@media(max-width:1100px){.kp{grid-template-columns:repeat(3,minmax(0,1fr))}.chain{grid-template-columns:1fr;gap:6px}.cx{height:14px;width:4px;justify-self:center}.cx i{display:none}.g4{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>""", unsafe_allow_html=True)

esc = html.escape
RC = {"Bajo": "var(--ok)", "Medio": "var(--wa)", "Alto": "var(--bd)"}

# ------------------------------------------------------------------ modo DEMO
DEMO = [
    ("Operación normal", "Pad de 3 pozos en zipper. Acopio y cadena logística en verde.", [], "Original", False),
    ("Llega una contingencia", "Despacho 08:30: «Convoy de 40/70 retenido 6 h en control de ruta 7. Llueve en Añelo.»",
     ["Demora de convoy", "Lluvia y barro"], "Original", False),
    ("Detección automática del riesgo", "El motor proyecta faltante de 40/70 y NPT. El centro de decisiones marca la etapa comprometida y el tiempo para actuar.",
     ["Demora de convoy", "Lluvia y barro"], "Original", False),
    ("Comparación inteligente de alternativas", "Se simulan 5+ estrategias y se comparan por NPT, costo, riesgo y restricciones.",
     ["Demora de convoy", "Lluvia y barro"], "Comparar", False),
    ("Aplicación de la mejor recomendación", "El programa se recupera: compará el timeline original contra el optimizado.",
     ["Demora de convoy", "Lluvia y barro"], "Optimizado", False),
    ("Resultado", "Plan aprobado e instrucción de despacho generada. NPT y costo evitados.",
     ["Demora de convoy", "Lluvia y barro"], "Optimizado", True),
]


def ir_demo(i):
    ss.demo = i
    _, _, c, v, a = DEMO[i]
    ss.cont, ss.view, ss.approved = list(c), v, a


# ------------------------------------------------------------------ barra lateral: parámetros
with st.sidebar:
    st.markdown("### Parámetros base")
    ahora = st.slider("Hora de decisión (h desde las 06:00 del día 1)", 0.0, 12.0, 2.5, 0.5)
    dist = st.slider("Distancia planta → locación (km)", 50, 250, E.DIST_BASE_KM, 10)
    carga = st.select_slider("Carga en planta (h)", [0.5, 1.0, 1.5, 2.0], 1.5)
    descarga = st.select_slider("Vuelcos en el pile (camiones/h)", [4, 6, 8, 10], 8)
    pala_th = st.select_slider("Capacidad pala + cinta (t/h)", [150, 180, 220, 260], 220)
    st.markdown("### Datos")
    up = [st.file_uploader(n, type="csv") for n in ("Programa de etapas", "Camiones", "Stock inicial")]
    st.caption("Sin archivos: datos SIMULADOS del kit. Costos ficticios: set parado USD 18.000/h.")


@st.cache_data(show_spinner=False)
def datos(*files):
    return E.cargar(*files)


prog, cam, stock0 = datos(*up)


def params(activas):
    return E.parametros(activas, ahora=ahora, dist=dist, descarga_h=descarga, pala_th=pala_th, carga_h=carga)


# ------------------------------------------------------------------ encabezado + contingencias
c_top = st.columns([3.2, 1.3])
with c_top[1]:
    b1, b2, b3 = st.columns(3)
    if ss.demo is None:
        if b1.button("▶ Modo DEMO", type="primary", width="stretch"):
            ir_demo(0)
            st.rerun()
    else:
        if b1.button("◀", width="stretch", disabled=ss.demo == 0):
            ir_demo(ss.demo - 1)
            st.rerun()
        if b2.button("Siguiente ▶", type="primary", width="stretch", disabled=ss.demo == len(DEMO) - 1):
            ir_demo(ss.demo + 1)
            st.rerun()
        if b3.button("Salir", width="stretch"):
            ss.demo = None
            st.rerun()

p = params(ss.cont)
base, alts = E.comparar(prog, cam, stock0, p)
best = alts[0]
hay_npt = base["npt"] > 0.05
e0 = E.primera_npt(base, p["ahora"])
inv = E.inventario(base, prog, p)

with c_top[0]:
    estado = (f'<span class="tag alert">CONTINGENCIA · {len(ss.cont)} activa(s)</span>' if hay_npt else
              f'<span class="tag live">OPERACIÓN NORMAL</span>')
    st.markdown(f'<div class="bar"><span class="brand">SAND<b>OPS</b> · L07</span>'
                f'<span class="tag">Pad VM-Norte · zipper A-B-C · 24 etapas</span>{estado}'
                f'<span class="tag">Decisión {E.hora(p["ahora"])}</span><span class="tag sim">DATOS SIMULADOS</span></div>',
                unsafe_allow_html=True)

if ss.demo is not None:
    t, d, *_ = DEMO[ss.demo]
    st.markdown(f'<div class="demo"><div class="st">DEMO · PASO {ss.demo + 1}/{len(DEMO)} · {esc(t.upper())}</div>'
                f'<div class="tx">{esc(d)}</div></div>', unsafe_allow_html=True)

st.pills("Simulador de contingencias", list(E.CONTINGENCIAS), selection_mode="multi", key="cont",
         help="Cada evento actualiza indicadores, cronograma y recomendaciones.")

# ------------------------------------------------------------------ KPIs
aut = min(v["autonomia_h"] for v in inv.values())
riesgo_op = "Alto" if base["npt"] > 2 else "Medio" if hay_npt or aut < 4 else "Bajo"
evit = best["npt_evitado"] if hay_npt else 0.0
ahorro = best["ahorro"] if hay_npt else 0.0
kp = [
    ("Autonomía operativa", f"{aut:.1f} h", "pile + en tránsito, sin nuevos despachos", "var(--ok)" if aut > 6 else "var(--wa)" if aut > 3 else "var(--bd)"),
    ("Próxima etapa comprometida", e0.etapa if e0 is not None else "—", f"inicio prog. {E.hhmm(e0.prog_h)}" if e0 is not None else "programa cubierto", "var(--bd)" if e0 is not None else "var(--ok)"),
    ("NPT proyectado", f"{base['npt']:.1f} h", "si no se actúa", "var(--bd)" if base["npt"] > 1 else "var(--wa)" if hay_npt else "var(--ok)"),
    ("NPT evitable", f"{evit:.1f} h", esc(best["nombre"]) if hay_npt else "sin contingencias", "var(--ac)"),
    ("Ahorro estimado", E.usd(ahorro), "neto del costo logístico · simulado", "var(--ac)"),
    ("Riesgo operativo", riesgo_op, "escenario sin acción", RC[riesgo_op]),
]
st.markdown('<div class="kp">' + "".join(
    f'<div class="k" style="--c:{c}"><div class="l">{l}</div><div class="v">{v}</div><div class="s">{s}</div></div>'
    for l, v, s, c in kp) + "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ cadena logística
vista_sim = best["sim"] if ss.view == "Optimizado" else base
via = E.viaje_h(p["dist"], p["clima"])
transito = [c for c in vista_sim["arr"] if p["ahora"] < c["llega"] <= p["ahora"] + via]
demorados = sum(1 for c in vista_sim["arr"] if c["demorado"] and c["llega"] > p["ahora"])
pile_now = E.stock_en(vista_sim, p["ahora"])
pala_ef = p["pala_th"] * E.CLIMA[p["clima"]][1]
prox = vista_sim["etapas"][vista_sim["etapas"].real_h >= p["ahora"]]
_bh = dict(zip(prog.etapa, prog.bombeo_h))
ritmo = float(max(((r.need_100 + r.need_4070) / _bh[r.etapa] for r in prox.itertuples()), default=0))
etapa_act = prox.iloc[0] if len(prox) else None
estado_pala = "var(--bd)" if pala_ef < ritmo else "var(--wa)" if pala_ef < ritmo * 1.25 else "var(--ok)"
estado_tr = "var(--bd)" if "Corte de ruta" in ss.cont or demorados else "var(--wa)" if p["clima"] != "Bueno" else "var(--ok)"
estado_pile = "var(--bd)" if aut < 3 else "var(--wa)" if aut < 6 else "var(--ok)"
estado_fr = "var(--bd)" if (vista_sim["npt"] > 0.05) else "var(--ok)"
dur = 1.6 * E.CLIMA[p["clima"]][0] * (2 if demorados else 1)


def nodo(t, v, s, c):
    return f'<div class="nd" style="--c:{c}"><div class="t">{t}</div><div class="v">{v}</div><div class="s">{s}</div></div>'


def conector(c, d):
    return f'<div class="cx" style="--c:{c};--d:{d:.1f}s"><i></i><i></i><i></i></div>'


st.markdown('<div class="chain">' +
            nodo("PLANTA DE ARENA", f"{p['dist']} km", f"carga {p['carga_h']:.1f} h · lead {E.lead_h(p):.1f} h", "var(--ok)") +
            conector(estado_tr, dur) +
            nodo("CAMIONES EN TRÁNSITO", f"{len(transito)} en ruta", f"viaje {via:.1f} h · {esc(p['clima'].lower())}" + (f" · <b style='color:#fca5a5'>{demorados} demorados</b>" if demorados else ""), estado_tr) +
            conector(estado_tr, dur) +
            nodo("SAND PILE", f"{pile_now['malla100'] + pile_now['malla4070']:.0f} t", f"100 Mesh {pile_now['malla100']:.0f} t · 40/70 {pile_now['malla4070']:.0f} t · vuelco {p['descarga_h']}/h", estado_pile) +
            conector(estado_pala, 1.4) +
            nodo("PALA Y CINTA", f"{pala_ef:.0f} t/h", f"ritmo máx. requerido {ritmo:.0f} t/h" + (" · <b style='color:#fca5a5'>falla</b>" if "Falla de pala" in ss.cont else ""), estado_pala) +
            conector(estado_fr, 1.2) +
            nodo("FRACTURA", etapa_act.etapa if etapa_act is not None else "—", f"inicio {E.hhmm(etapa_act.real_h)} · NPT {vista_sim['npt']:.1f} h" if etapa_act is not None else "", estado_fr) +
            "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ centro de decisiones + inventario
cl, cr = st.columns([1.55, 1])
with cl:
    if hay_npt and e0 is not None:
        causa = ", ".join(E.CONTINGENCIAS[c] for c in ss.cont) or "faltante proyectado"
        accion = best["acciones"][0] if best["acciones"] else "—"
        limite = e0.prog_h - 0.5 - E.lead_h(p)
        t_act = limite - p["ahora"]
        t_txt = f"{t_act:.1f} h (hasta {E.hhmm(limite)})" if t_act > 0 else "vencido: actuar YA"
        st.markdown(
            f'<div class="pn dc" style="--c:var(--bd)"><h4>CENTRO DE DECISIONES · IA</h4>'
            f'<div class="ttl">Contingencia: faltante en {esc(e0.etapa)} → {base["npt"]:.1f} h de NPT si no se actúa</div>'
            f'<div class="g4"><div><small>Causa</small><b style="font-size:12.5px">{esc(causa)}</b></div>'
            f'<div><small>Etapa afectada</small><b>{esc(e0.etapa)} · {E.hhmm(e0.prog_h)}</b></div>'
            f'<div><small>Tiempo para actuar</small><b>{t_txt}</b></div>'
            f'<div><small>Impacto evitado</small><b>{best["npt_evitado"]:.1f} h · {E.usd(best["ahorro"])}</b></div></div>'
            f'<div style="font-size:12px;color:var(--mu)">ACCIÓN RECOMENDADA · {esc(best["nombre"].upper())} · riesgo '
            f'<span class="chip r-{best["riesgo"]}">{best["riesgo"]}</span></div>'
            f'<ul class="act">' + "".join(f"<li>{esc(a)}</li>" for a in best["acciones"][:5]) + "</ul>"
            f'<div class="why">Por qué: {esc(E.explicar(best, alts, base))}</div></div>', unsafe_allow_html=True)
        bc1, bc2, bc3 = st.columns([1, 1, 1.1])
        if bc1.button("⚡ Simular recomendación", type="primary", width="stretch"):
            ss.view = "Optimizado"
            st.rerun()
        if bc2.button("✔ Aprobar plan de acción", width="stretch"):
            ss.approved, ss.view = True, "Optimizado"
            st.rerun()
        bc3.segmented_control("Timeline", ["Original", "Optimizado", "Comparar"], key="view", label_visibility="collapsed")
        if ss.approved:
            lineas = "\n".join(f"  {i + 1}. {a}" for i, a in enumerate(best["acciones"]))
            st.markdown(f'<div class="disp">INSTRUCCIÓN DE DESPACHO (SIMULADA) · {E.hora(p["ahora"])}\n'
                        f'Para: Despacho planta de arena · Supervisor de logística · Company man\n'
                        f'Plan: {esc(best["nombre"])}\n{esc(lineas)}\n'
                        f'Objetivo: sostener programa desde {esc(e0.etapa)} · NPT evitado {best["npt_evitado"]:.1f} h\n'
                        f'Confirmar recepción y ETA por este canal.</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="pn dc" style="--c:var(--ok)"><h4>CENTRO DE DECISIONES · IA</h4>'
                    '<div class="ttl">Sin contingencias: el acopio y los camiones programados cubren las 24 etapas.</div>'
                    '<div class="why">Activá un evento en el simulador o corré el modo DEMO para ver cómo responde la plataforma.</div></div>',
                    unsafe_allow_html=True)

    if hay_npt:
        filas = "".join(
            f'<tr class="{"best" if i == 0 else ""}"><td>{"★ " if i == 0 else ""}{esc(a["nombre"])}</td>'
            f'<td class="n">{a["npt"]:.1f} h</td><td class="n">{E.usd(a["costo"])}</td>'
            f'<td><span class="chip r-{a["riesgo"]}">{a["riesgo"]}</span></td><td class="n">{E.usd(a["ahorro"])}</td>'
            f'<td style="font-size:11.5px;color:var(--mu)">{esc("; ".join(a["restricciones"]) or "—")}</td></tr>'
            for i, a in enumerate(alts))
        st.markdown(f'<div class="pn"><h4>ALTERNATIVAS EVALUADAS · SIN ACCIÓN {base["npt"]:.1f} h DE NPT</h4>'
                    f'<table class="tb"><tr><th>Estrategia</th><th>NPT proy.</th><th>Costo</th><th>Riesgo</th>'
                    f'<th>Ahorro neto</th><th>Restricciones</th></tr>{filas}</table></div>', unsafe_allow_html=True)

with cr:
    tanks = ""
    cap = 700
    for k, col in (("malla100", "var(--sa)"), ("malla4070", "var(--cu)")):
        v = inv[k]
        sem = "var(--ok)" if v["autonomia_h"] > 6 else "var(--wa)" if v["autonomia_h"] > 3 else "var(--bd)"
        h = max(2, min(100, v["disponible"] / cap * 100))
        cm = max(0, min(100, v["comprometido"] / cap * 100))
        tanks += (f'<div class="tank"><div class="tk" style="--c:{col}"><div class="f" style="height:{h:.0f}%"></div>'
                  f'<div class="cm" style="bottom:{cm:.0f}%" title="comprometido 12 h"></div></div>'
                  f'<div class="iv"><div class="h">{E.NOMBRE[k]} <span class="chip" style="background:color-mix(in srgb,{sem} 20%,transparent);color:{sem}">'
                  f'{v["autonomia_h"]:.1f} h</span></div>'
                  f'<div class="r">Disponible<b>{v["disponible"]:.0f} t</b></div>'
                  f'<div class="r">Comprometido 12 h<b>{v["comprometido"]:.0f} t</b></div>'
                  f'<div class="r">En tránsito<b>{v["transito"]:.0f} t</b></div>'
                  f'<div class="r">Agotamiento<b>{E.hhmm(v["agota"])}</b></div></div></div>')
    st.markdown(f'<div class="pn"><h4>INVENTARIO EN SAND PILE · {E.hhmm(p["ahora"])}</h4><div class="inv">{tanks}</div>'
                f'<div style="font-size:11px;color:var(--mu);margin-top:6px">Línea punteada: toneladas comprometidas en las próximas 12 h. '
                f'Autonomía = pile + en tránsito, sin nuevos despachos.</div></div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ timeline
H0, H1 = 0, min(48, float(base["etapas"].fin_h.max()) + 1)
filas_y = {"A": 3, "B": 2, "C": 1}


def barras(sim, fig, nombre, off, alpha, gris=False):
    df = sim["etapas"]
    for pozo, y in filas_y.items():
        d = df[df.pozo == pozo]
        col = "#64748b" if gris else {"A": "#38bdf8", "B": "#a78bfa", "C": "#34d399"}[pozo]
        fig.add_trace(go.Bar(base=d.real_h, x=d.fin_h - d.real_h, y=[y + off] * len(d), orientation="h", width=0.32,
                             marker=dict(color=col, opacity=alpha, line=dict(width=0)), name=f"{nombre} · Pozo {pozo}",
                             customdata=d.etapa, text=d.etapa, textposition="inside", insidetextanchor="middle",
                             textfont=dict(size=10, color="#04111f"),
                             hovertemplate="%{customdata} · " + nombre + "<extra></extra>", showlegend=False))
        w = d[d.espera_h > 0.01]
        if len(w):
            fig.add_trace(go.Bar(base=w.real_h - w.espera_h, x=w.espera_h, y=[y + off] * len(w), orientation="h", width=0.32,
                                 marker=dict(color="#ef4444", opacity=0.9 if not gris else 0.45, pattern=dict(shape="/")),
                                 customdata=w.etapa, hovertemplate="NPT %{x:.1f} h antes de %{customdata}<extra></extra>",
                                 showlegend=False))


fig = go.Figure()
modo = ss.view or "Original"
if modo == "Comparar":
    barras(base, fig, "Original", 0.2, 0.55, gris=True)
    barras(best["sim"], fig, "Optimizado", -0.2, 0.95)
else:
    barras(best["sim"] if modo == "Optimizado" else base, fig, modo, 0, 0.95)
arr_sim = best["sim"] if modo != "Original" else base
for k, col, sym in (("malla100", "#eab308", "circle"), ("malla4070", "#f97316", "circle")):
    a = [c for c in arr_sim["arr"] if c["tipo"] == k and H0 <= c["llega"] <= H1]
    fig.add_trace(go.Scatter(x=[c["llega"] for c in a], y=[0.15 if k == "malla100" else -0.15] * len(a), mode="markers",
                             marker=dict(size=[11 if c["origen"] != "programado" else 6 for c in a], color=col,
                                         symbol=["star" if c["origen"] != "programado" else "x" if c["demorado"] else sym for c in a],
                                         line=dict(width=0)),
                             customdata=[f'{c["id"]} · {c["origen"]}{" · demorado" if c["demorado"] else ""}' for c in a],
                             hovertemplate="%{customdata}<br>llega %{x:.1f} h<extra>" + E.NOMBRE[k] + "</extra>", showlegend=False))
    fig.add_trace(go.Scatter(x=[c["ini_desc"] for c in a], y=[-0.45] * len(a), mode="markers",
                             marker=dict(size=4, color=col, symbol="line-ns", line=dict(width=1, color=col)),
                             hoverinfo="skip", showlegend=False))
fig.add_vline(x=p["ahora"], line=dict(color="#e6edf7", dash="dot", width=1))
ticks = list(range(0, int(H1) + 1, 3))
fig.update_layout(height=290, margin=dict(l=10, r=10, t=8, b=8), barmode="overlay", bargap=0,
                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0f172a", font=dict(color="#cbd5e1", family="Inter"),
                  xaxis=dict(range=[H0, H1], tickvals=ticks, ticktext=[E.hhmm(t) for t in ticks], gridcolor="#1f2a3d", zeroline=False),
                  yaxis=dict(tickvals=[3, 2, 1, 0, -0.45], ticktext=["Pozo A", "Pozo B", "Pozo C", "Camiones", "Vuelcos"],
                             gridcolor="#1f2a3d", range=[-0.75, 3.55], zeroline=False))
st.markdown(f'<div style="margin:4px 0 -6px"><h4 style="font-size:13px;letter-spacing:.8px;color:#8b9bb4;margin:0">TIMELINE OPERATIVO · {esc(modo.upper())} · '
            f'etapas por pozo, llegadas (★ extra/reasignado, ✕ demorado), vuelcos y NPT (rojo)</h4>', unsafe_allow_html=True)
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

# ------------------------------------------------------------------ agente IA
estado_dict = {"contingencias": ss.cont, "npt_sin_accion_h": round(base["npt"], 1),
               "proxima_etapa_comprometida": None if e0 is None else e0.etapa,
               "inventario": {E.NOMBRE[k]: {kk: round(vv, 1) for kk, vv in v.items()} for k, v in inv.items()},
               "recomendada": A.resumen_alts(alts, 1)[0], "hora_decision": E.hora(p["ahora"])}


def cliente():
    try:
        import anthropic
        return anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
    except Exception:
        return None


with st.expander("🤖 Agente de inteligencia logística · pegá un mensaje de despacho o hacé una pregunta", expanded=False):
    ia = cliente()
    st.caption("Conectado al motor de simulación (no inventa datos)." if ia else "Sin clave de IA: intérprete simple de mensajes.")
    for m in ss.chat[-8:]:
        with st.chat_message(m["role"]):
            st.write(m["content"])
    q = st.chat_input("Ej.: «Convoy 40/70 parado 6 h, llueve en Añelo» o «¿qué pasa si además falla la pala?»")
    if q:
        ss.chat.append({"role": "user", "content": q})
        ctx = {"prog": prog, "cam": cam, "stock0": stock0, "params": params, "activas": ss.cont, "estado": estado_dict}
        if ia:
            try:
                hist = [{"role": m["role"], "content": m["content"]} for m in ss.chat[-6:]]
                resp, usadas = A.correr(ia, hist, ctx)
                if usadas:
                    resp += f"\n\n_Herramientas usadas: {', '.join(dict.fromkeys(usadas))}_"
            except Exception as ex:
                resp = f"No pude consultar la IA ({type(ex).__name__}). Uso el intérprete simple."
                ia = None
        if not ia:
            det = A.interpretar_simple(q)
            if det:
                ctx["pendiente"] = det
                pp = params(det)
                b2, al2 = E.comparar(prog, cam, stock0, pp)
                resp = (f"Detecté: {', '.join(det)}. Sin actuar: {b2['npt']:.1f} h de NPT. "
                        f"Recomiendo «{al2[0]['nombre']}»: evita {al2[0]['npt_evitado']:.1f} h a {E.usd(al2[0]['costo'])} (simulado).")
            else:
                resp = (f"Estado: NPT proyectado {base['npt']:.1f} h; próxima etapa comprometida "
                        f"{'ninguna' if e0 is None else e0.etapa}. Activá la IA con ANTHROPIC_API_KEY para consultas libres.")
        ss.chat.append({"role": "assistant", "content": resp})
        if ctx.get("pendiente") is not None:
            ss.pendiente = ctx["pendiente"]
        st.rerun()

st.markdown('<div style="font-size:11px;color:#64748b;margin-top:6px">SandOps · Vaca Muerta Build 2026 · Desafío L07 · '
            'Todos los datos, camiones y costos son SIMULADOS para la demostración.</div>', unsafe_allow_html=True)
