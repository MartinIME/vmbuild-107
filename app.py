"""SandOps · L07 — del camión en Entre Ríos al pozo en Añelo, sin NPT.
Contingencias: clima en el camino (Open-Meteo en vivo), rutas (Vialidad Nacional, simulado) y paros (simulado).
Motor determinista: ruta.py. Costos y operación SIMULADOS para la demo.
"""
import html, json, re
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import ruta as R

st.set_page_config(page_title="SandOps · L07", layout="wide", initial_sidebar_state="collapsed")
esc = html.escape
TZ = "America/Argentina/Buenos_Aires"
AHORA = pd.Timestamp.now(tz=TZ).floor("h")


def reloj(h, dia=False):
    t = AHORA + pd.Timedelta(hours=h)
    return t.strftime("%d/%m %H:%M" if dia else "%H:%M")


st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root{--bg:#0a0f1a;--pn:#111827;--pn2:#0f172a;--ln:#1f2a3d;--tx:#e6edf7;--mu:#8b9bb4;--ok:#22c55e;--wa:#f59e0b;--bd:#ef4444;--ac:#38bdf8}
html,body,[data-testid=stAppViewContainer],.stApp{background:var(--bg)!important;color:var(--tx);font-family:Inter,system-ui,sans-serif}
header[data-testid=stHeader],#MainMenu,footer,[data-testid=stToolbar],[data-testid=stDecoration]{display:none!important}
.block-container{padding:.8rem 1.4rem 1rem!important;max-width:1500px}
h1,h2,h3,h4,p,label,span,div{color:var(--tx)}
.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:4px 0 10px;border-bottom:1px solid var(--ln);margin-bottom:10px}
.brand{font-weight:800;font-size:20px}.brand b{color:var(--ac)}
.tag{font:600 11px Inter;padding:3px 9px;border-radius:99px;border:1px solid var(--ln);color:var(--mu)}
.tag.sim{border-color:#7c3aed;color:#c4b5fd}
.big{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:0 0 10px}
.bg{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:10px 14px;border-left:4px solid var(--c)}
.bg small{color:var(--mu);font-size:12px}.bg b{display:block;font-size:26px;font-weight:800;line-height:1.15}
.pn{background:var(--pn);border:1px solid var(--ln);border-radius:14px;padding:12px 14px;margin-bottom:10px}
.pn h4{margin:0 0 8px;font-size:12.5px;letter-spacing:.8px;color:var(--mu);font-weight:700}
.wx{display:grid;grid-template-columns:1fr auto;gap:2px 8px;padding:7px 0;border-bottom:1px dashed var(--ln)}
.wx .n{font-weight:600;font-size:14px}.wx .d{grid-column:1/3;font-size:12px;color:var(--mu)}
.chip{font:700 11px Inter;padding:2px 9px;border-radius:99px;white-space:nowrap;align-self:center}
.Normal{background:rgba(34,197,94,.15);color:#86efac}.Adverso{background:rgba(245,158,11,.18);color:#fcd34d}.Severo{background:rgba(239,68,68,.18);color:#fca5a5}
.sol{background:var(--pn2);border:1px solid var(--ln);border-radius:12px;padding:10px 12px;margin-bottom:8px;border-left:4px solid var(--c,var(--ac))}
.sol .t{font-weight:800;font-size:15.5px;line-height:1.25}.sol .r{font-size:12.5px;color:var(--mu);margin-top:4px}
.sol ul{margin:6px 0 0;padding-left:18px}.sol li{font-size:13.5px;margin:2px 0}
.stButton>button{background:var(--pn2);border:1px solid var(--ln);color:var(--tx);border-radius:10px;font-weight:600}
.stButton>button[kind=primary]{background:var(--ac);border-color:var(--ac);color:#04111f}
[data-testid=stButtonGroup] button,button[data-variant]{background:#111827!important;border:1px solid #1f2a3d!important;color:#e6edf7!important}
button[data-variant][data-selected=true],button[data-variant][aria-pressed=true]{background:rgba(56,189,248,.2)!important;border-color:#38bdf8!important;color:#bae6fd!important}
[data-testid=stExpander]{background:var(--pn);border:1px solid var(--ln)!important;border-radius:12px}
@keyframes blink{50%{opacity:.35}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ clima en vivo
@st.cache_data(ttl=1800, show_spinner=False)
def clima_api(ahora_iso):
    ahora = pd.Timestamp(ahora_iso)
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
        "latitude": ",".join(str(p[2]) for p in R.PUNTOS), "longitude": ",".join(str(p[3]) for p in R.PUNTOS),
        "hourly": "temperature_2m,precipitation,snowfall,wind_speed_10m", "forecast_days": 3, "timezone": TZ})
    r.raise_for_status()
    data = r.json()
    data = data if isinstance(data, list) else [data]
    out = []
    for d in data:
        h = pd.DataFrame(d["hourly"])
        h["time"] = pd.to_datetime(h["time"]).dt.tz_localize(TZ)
        v = h[(h.time >= ahora) & (h.time <= ahora + pd.Timedelta(hours=36))]
        out.append({"temp": float(v.temperature_2m.iloc[0]), "lluvia": float(v.precipitation.max()),
                    "nieve": float(v.snowfall.max()), "viento": float(v.wind_speed_10m.max())})
    return out, pd.Timestamp.now(tz=TZ).strftime("%H:%M")


def estado_wx(w):
    if w["nieve"] > 0.5 or w["lluvia"] >= 6 or w["viento"] >= 65:
        return "Severo"
    if w["lluvia"] >= 1.5 or w["viento"] >= 45:
        return "Adverso"
    return "Normal"


TORMENTA = [  # escenario SIMULADO: tormenta sobre La Pampa
    {"temp": 24, "lluvia": 0.0, "nieve": 0, "viento": 18}, {"temp": 25, "lluvia": 0.2, "nieve": 0, "viento": 22},
    {"temp": 23, "lluvia": 1.0, "nieve": 0, "viento": 30}, {"temp": 21, "lluvia": 3.5, "nieve": 0, "viento": 48},
    {"temp": 17, "lluvia": 14.0, "nieve": 0, "viento": 72}, {"temp": 16, "lluvia": 11.0, "nieve": 0, "viento": 66},
    {"temp": 19, "lluvia": 2.0, "nieve": 0, "viento": 50}, {"temp": 27, "lluvia": 0.0, "nieve": 0, "viento": 35},
    {"temp": 28, "lluvia": 0.0, "nieve": 0, "viento": 30}, {"temp": 27, "lluvia": 0.0, "nieve": 0, "viento": 41},
]
SIN_DATO = [{"temp": 0, "lluvia": 0, "nieve": 0, "viento": 0}] * len(R.PUNTOS)

# ------------------------------------------------------------------ encabezado y contingencias
st.markdown(f'<div class="bar"><span class="brand">SAND<b>OPS</b> · L07</span>'
            f'<span class="tag">Entre Ríos → Añelo · {R.KM_TOTAL} km · viaje base {R.VIAJE_BASE_H:.0f} h</span>'
            f'<span class="tag">Zipper A-B-C · etapas de 2 h + 15 min de mantenimiento</span>'
            f'<span class="tag">Ahora {AHORA.strftime("%d/%m %H:%M")}</span><span class="tag sim">OPERACIÓN SIMULADA</span></div>',
            unsafe_allow_html=True)

k1, k2, k3 = st.columns(3)
with k1:
    st.markdown("**🌦 Clima en el camino**")
    modo_wx = st.radio("Fuente del clima", ["En vivo (Open-Meteo)", "Escenario: tormenta en La Pampa", "Sin efecto"],
                       horizontal=True, label_visibility="collapsed")
with k2:
    corte_on = st.toggle("🚧 Condición de rutas · Vialidad Nacional (simulado)")
    if corte_on:
        a, b, c = st.columns([1.6, 1, 1])
        tramos_n = [f"{R.PUNTOS[i][0].split(' ·')[0]} → {R.PUNTOS[i + 1][0].split(' ·')[0]}" for i in range(len(R.PUNTOS) - 1)]
        tr = a.selectbox("Tramo cortado", list(range(len(tramos_n))), index=5,
                         format_func=lambda i: f"{tramos_n[i]} ({R.RUTAS[i]})")
        c_ini = b.select_slider("Desde (h)", [0, 2, 4, 6, 8, 12, 18, 24], 0)
        c_dur = c.select_slider("Dura (h)", [4, 6, 8, 12, 18, 24], 12)
with k3:
    paro_on = st.toggle("✊ Paro de transporte (simulado)")
    if paro_on:
        a, b = st.columns(2)
        p_ini = a.select_slider("Empieza en (h)", [0, 2, 4, 6, 8, 12, 18, 24, 36], 6)
        p_dur = b.select_slider("Dura (h)", [12, 24, 36, 48], 24)
        p_loc = st.checkbox("También frena la logística local (paro total)", value=False)

fuente_wx, con_datos = "simulado", True
if modo_wx.startswith("En vivo"):
    try:
        wx, hora_wx = clima_api(AHORA.isoformat())
        fuente_wx = f"Open-Meteo en vivo · consultado {hora_wx}"
    except Exception:
        wx, fuente_wx, con_datos = SIN_DATO, "sin conexión a la API de clima (sin efecto)", False
elif modo_wx.startswith("Escenario"):
    wx, fuente_wx = TORMENTA, "escenario simulado"
else:
    wx, fuente_wx, con_datos = SIN_DATO, "clima desactivado", False
est_pts = [estado_wx(w) for w in wx]

ev = {"clima_tramos": R.clima_tramos(est_pts) if any(e != "Normal" for e in est_pts) else None}
if corte_on:
    ev["corte"] = (int(tr), float(c_ini), float(c_ini + c_dur))
if paro_on:
    ev["paro"] = (float(p_ini), float(p_ini + p_dur))
    ev["paro_local"] = bool(p_loc)


@st.cache_data(show_spinner=False)
def modelo():
    prog = R.programa()
    return prog, R.camiones(prog), R.stock_inicial(prog)


prog, cams, stock0 = modelo()


def _ev(ev_json):
    e = json.loads(ev_json)
    for k in ("corte", "paro"):
        if e.get(k):
            e[k] = tuple(e[k])
    return e


@st.cache_data(show_spinner=False)
def evaluar(ev_json):
    e = _ev(ev_json)
    base, alts = R.soluciones(prog, stock0, cams, e)
    prev = R.simular(prog, R.stock_inicial(prog, 8), cams, e)    # política: pile con 8 etapas de autonomía
    return base, alts, prev


base, alts, prev = evaluar(json.dumps(ev, sort_keys=True))
best = alts[0] if alts else None
hay = base["npt"] > 0.05

st.markdown('<div class="big">' +
            f'<div class="bg" style="--c:{"var(--bd)" if hay else "var(--ok)"}"><small>NPT proyectado si no se actúa</small><b>{base["npt"]:.1f} h</b></div>'
            f'<div class="bg" style="--c:{"var(--bd)" if hay else "var(--ok)"}"><small>Costo de ese NPT para la operadora</small><b>{R.usd(base["costo_npt"])}</b></div>'
            f'<div class="bg" style="--c:var(--ac)"><small>Con la mejor respuesta (NPT · costo total)</small>'
            f'<b>{(best["npt"] if best else base["npt"]):.1f} h · {R.usd(best["total"] if best else base["costo_npt"])}</b></div></div>',
            unsafe_allow_html=True)

# ------------------------------------------------------------------ tres columnas
ver = st.session_state.get("ver") or "Sin actuar"
sim_v = best["sim"] if (ver == "Con la respuesta" and best) else base
tramos = ev["clima_tramos"] or ["Normal"] * (len(R.PUNTOS) - 1)
c1, c2, c3 = st.columns([1.05, 0.9, 1.25])

with c1:  # camino vertical
    W, H, top, bot, x = 380, 640, 26, 30, 120
    y = lambda km: top + (H - top - bot) * km / R.KM_TOTAL
    colr = {"Normal": "#22c55e", "Adverso": "#f59e0b", "Severo": "#ef4444"}
    paro_ya = paro_on and ev["paro"][0] <= 0 < ev["paro"][1]
    g = ""
    for i in range(len(R.PUNTOS) - 1):
        y1, y2 = y(R.PUNTOS[i][4]), y(R.PUNTOS[i + 1][4])
        cortado = corte_on and ev["corte"][0] == i
        c = "#ef4444" if cortado else colr[tramos[i]]
        dash = 'stroke-dasharray="6 5"' if cortado else ""
        g += f'<line x1="{x}" y1="{y1:.1f}" x2="{x}" y2="{y2:.1f}" stroke="{c}" stroke-width="7" stroke-linecap="round" {dash}/>'
        g += f'<text x="{x + 12}" y="{(y1 + y2) / 2 + 4:.1f}" font-size="10" fill="#64748b">{R.RUTAS[i]}</text>'
        if cortado:
            ym = (y1 + y2) / 2
            g += (f'<g style="animation:blink 1.4s infinite"><circle cx="{x}" cy="{ym:.1f}" r="11" fill="#ef4444"/>'
                  f'<text x="{x}" y="{ym + 4:.1f}" text-anchor="middle" font-size="12" font-weight="800" fill="#fff">✕</text></g>'
                  f'<text x="{x + 18}" y="{ym + 30:.1f}" font-size="11" fill="#fca5a5">corte {reloj(ev["corte"][1])}–{reloj(ev["corte"][2])}</text>')
    prev_y = -99
    for i, pt in enumerate(R.PUNTOS):
        nm, prov, km = pt[0], pt[1], pt[4]
        yy = y(km)
        ext = i in (0, len(R.PUNTOS) - 1)
        ty = max(yy + 4, prev_y + 15)
        prev_y = ty
        g += f'<circle cx="{x}" cy="{yy:.1f}" r="{9 if ext else 5}" fill="{"#38bdf8" if ext else "#0a0f1a"}" stroke="#e6edf7" stroke-width="2"/>'
        g += (f'<text x="{x + 16}" y="{ty:.1f}" font-size="{13 if ext else 12}" font-weight="{700 if ext else 500}" fill="#e6edf7">{esc(nm)}'
              f'<tspan font-size="10.5" font-weight="400" fill="#8b9bb4"> · {esc(prov)} · km {km}</tspan></text>')
    en_ruta = [c for c in sim_v["arr"] if c["origen"] == "Entre Ríos" and c["sale"] < 0 < c["llega"]]
    por_tramo = [[] for _ in range(len(R.PUNTOS) - 1)]
    for c in en_ruta:
        km = R.KM_TOTAL * (0 - c["sale"]) / (c["llega"] - c["sale"])
        i = max(0, min(len(por_tramo) - 1, sum(1 for p in R.PUNTOS[1:] if p[4] <= km)))
        por_tramo[i].append(c)
    for i, lst in enumerate(por_tramo):
        if not lst:
            continue
        ym = (y(R.PUNTOS[i][4]) + y(R.PUNTOS[i + 1][4])) / 2
        for j, c in enumerate(lst[:6]):
            fill = "#64748b" if paro_ya else ("#eab308" if c["tipo"] == "100 Mesh" else "#f97316")
            g += f'<rect x="{x - 30 - j * 11}" y="{ym - 4:.1f}" width="9" height="8" rx="2" fill="{fill}"/>'
        g += f'<text x="{x - 30 - min(6, len(lst)) * 11 - 2}" y="{ym + 4:.1f}" text-anchor="end" font-size="11" font-weight="700" fill="#e6edf7">{len(lst)}</text>'
    st.markdown(f'<div class="pn"><h4>CAMINO DE LA ARENA · {len(en_ruta)} CAMIONES EN RUTA AHORA</h4>'
                f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-height:640px">{g}</svg>'
                f'<div style="font-size:11px;color:#8b9bb4">■ amarillo 100 Mesh · ■ naranja 40/70 · '
                f'{"■ gris: detenidos por paro · " if paro_ya else ""}color del tramo = clima · ✕ = corte</div></div>',
                unsafe_allow_html=True)

with c2:  # clima por punto del camino
    filas = ""
    for pt, w, e in zip(R.PUNTOS, wx, est_pts):
        det = (f'{w["temp"]:.0f} °C · lluvia máx {w["lluvia"]:.1f} mm/h · viento {w["viento"]:.0f} km/h'
               + (f' · nieve {w["nieve"]:.1f} cm' if w["nieve"] > 0 else "")) if con_datos else "sin datos"
        filas += f'<div class="wx"><span class="n">{esc(pt[0].split(" ·")[0])}</span><span class="chip {e}">{e}</span><span class="d">{det}</span></div>'
    extra_h = sum((R.PUNTOS[i + 1][4] - R.PUNTOS[i][4]) / R.VEL * (R.CLIMA_F[t] - 1) for i, t in enumerate(tramos))
    st.markdown(f'<div class="pn"><h4>CLIMA EN EL CAMINO · PRÓXIMAS 36 H</h4>'
                f'<div style="font-size:12px;color:#8b9bb4;margin-bottom:4px">Fuente: {esc(fuente_wx)}. '
                f'Demora por clima: <b style="color:#e6edf7">+{extra_h:.1f} h</b> por viaje.</div>{filas}</div>',
                unsafe_allow_html=True)

with c3:  # soluciones
    if not hay:
        st.markdown('<div class="sol" style="--c:var(--ok)"><div class="t">Sin NPT proyectado</div>'
                    '<div class="r">Los camiones en ruta y el pile cubren las 24 etapas. Activá una contingencia para ver la respuesta.</div></div>',
                    unsafe_allow_html=True)
    else:
        e0 = base["etapas"][base["etapas"].npt > 0.01].iloc[0]
        causas = (["clima"] if ev["clima_tramos"] else []) + (["corte de ruta"] if corte_on else []) + (["paro"] if paro_on else [])
        st.markdown(f'<div class="sol" style="--c:var(--bd)"><div class="t">Problema: {base["npt"]:.1f} h de NPT desde la etapa {e0.etapa}</div>'
                    f'<div class="r">Causa: {esc(", ".join(causas))}. Primera etapa frenada a las {reloj(e0.prog, True)} · '
                    f'costo para la operadora {R.usd(base["costo_npt"])}.</div></div>', unsafe_allow_html=True)
        for i, a in enumerate(alts[:3]):
            acc = []
            for nm, n in a["cant"].items():
                if nm.startswith("Despacho"):
                    acc.append(f"Pedir {n} camiones extra a Entre Ríos: salen {reloj(2)}, llegan ~{reloj(2 + R.VIAJE_BASE_H, True)}")
                elif nm.startswith("Arena"):
                    acc.append(f"Contratar {n} camiones de cantera local ({R.LOCAL_KM} km), {R.LOCAL_MAX_H} por hora desde {reloj(1)}")
                else:
                    acc.append(f"Desviar los camiones por ruta alternativa (+{R.DESVIO_KM} km) mientras dure el corte")
            st.markdown(f'<div class="sol" style="--c:{"var(--ac)" if i == 0 else "#334155"}">'
                        f'<div class="t">{"★ Recomendada: " if i == 0 else f"Opción {i + 1}: "}{esc(a["nombre"])}</div>'
                        f'<ul>{"".join(f"<li>{esc(t)}</li>" for t in acc)}</ul>'
                        f'<div class="r">NPT {a["npt"]:.1f} h · logística {R.usd(a["costo_log"])} · NPT {R.usd(a["costo_npt"])} · '
                        f'<b style="color:#e6edf7">total {R.usd(a["total"])}</b> (ahorra {R.usd(base["costo_npt"] - a["total"])})</div></div>',
                        unsafe_allow_html=True)
        if not alts:
            st.markdown('<div class="sol"><div class="t">Ninguna palanca cuesta menos que el NPT</div></div>', unsafe_allow_html=True)
        st.markdown(f'<div class="sol" style="--c:#7c3aed"><div class="t">Prevención: autonomía de 8 etapas en el pile</div>'
                    f'<div class="r">Con +{sum(R.NEED.values()) * 4} t de stock de seguridad, este mismo escenario daría '
                    f'<b style="color:#e6edf7">{prev["npt"]:.1f} h de NPT</b> ({R.usd(prev["costo_npt"])}).</div></div>',
                    unsafe_allow_html=True)

# ------------------------------------------------------------------ timeline de etapas
st.segmented_control("Ver programa", ["Sin actuar", "Con la respuesta"], key="ver", default="Sin actuar")
df = sim_v["etapas"]
fig = go.Figure()
cols = {"A": "#38bdf8", "B": "#a78bfa", "C": "#34d399"}
for pozo, yv in (("A", 3), ("B", 2), ("C", 1)):
    d = df[df.pozo == pozo]
    fig.add_trace(go.Bar(base=d.ini, x=[R.ETAPA_H] * len(d), y=[yv] * len(d), orientation="h", width=0.55,
                         marker_color=cols[pozo], text=d.etapa, textposition="inside", insidetextanchor="middle",
                         textfont=dict(size=10, color="#04111f"), customdata=[reloj(t, True) for t in d.ini],
                         hovertemplate="%{text} · inicio %{customdata}<extra></extra>", showlegend=False))
    w = d[d.npt > 0.01]
    if len(w):
        fig.add_trace(go.Bar(base=w.ini - w.npt, x=w.npt, y=[yv] * len(w), orientation="h", width=0.55,
                             marker=dict(color="#ef4444", pattern=dict(shape="/")), customdata=w.etapa,
                             hovertemplate="NPT %{x:.1f} h antes de %{customdata}<extra></extra>", showlegend=False))
if paro_on:
    fig.add_vrect(x0=ev["paro"][0], x1=ev["paro"][1], fillcolor="#7c3aed", opacity=0.12, line_width=0,
                  annotation_text="paro", annotation_font_color="#c4b5fd")
if corte_on:
    fig.add_vrect(x0=ev["corte"][1], x1=ev["corte"][2], fillcolor="#ef4444", opacity=0.08, line_width=0,
                  annotation_text="corte", annotation_position="bottom left", annotation_font_color="#fca5a5")
H1 = float(df.fin.max()) + 1
ticks = list(range(0, int(H1) + 1, 6))
fig.update_layout(height=230, margin=dict(l=10, r=10, t=10, b=10), barmode="overlay",
                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0f172a", font=dict(color="#cbd5e1", family="Inter"),
                  xaxis=dict(range=[0, H1], tickvals=ticks, ticktext=[reloj(t, True) for t in ticks], gridcolor="#1f2a3d"),
                  yaxis=dict(tickvals=[3, 2, 1], ticktext=["Pozo A", "Pozo B", "Pozo C"], gridcolor="#1f2a3d", range=[0.4, 3.6]))
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


# ------------------------------------------------------------------ combinaciones de los tres
@st.cache_data(show_spinner="Simulando las combinaciones…")
def combos(ev_json):
    e = _ev(ev_json)
    if not e.get("clima_tramos"):
        e["clima_tramos"] = R.clima_tramos([estado_wx(w) for w in TORMENTA])
    e.setdefault("corte", (5, 0.0, 12.0))
    e.setdefault("paro", (6.0, 30.0))
    return R.combinaciones(prog, stock0, cams, e)


with st.expander("¿Qué puede pasar entre los tres? NPT y costo para la operadora en cada combinación", expanded=False):
    tabla = combos(json.dumps(ev, sort_keys=True))
    st.caption("Usa los parámetros activos; lo que esté apagado toma un caso típico (tormenta en La Pampa, corte de 12 h, paro de 24 h).")
    t = tabla.copy()
    for c in ("Costo NPT operadora", "Costo total con respuesta"):
        t[c] = t[c].map(R.usd)
    st.dataframe(t, hide_index=True, width="stretch")

# ------------------------------------------------------------------ IA: leer noticias o mensajes
with st.expander("🤖 Leer un mensaje o una noticia (paros, cortes) con IA", expanded=False):
    txt = st.text_area("Texto", "Camioneros anuncian paro de 24 horas desde mañana a las 6. "
                       "Vialidad informa corte total en RN 152 por 12 horas.", label_visibility="collapsed")
    if st.button("Interpretar", type="primary"):
        res, via = None, "intérprete simple"
        try:
            import anthropic
            cli = anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
            r = cli.messages.create(model="claude-sonnet-5-5", max_tokens=300, system=(
                f"Ahora son las {AHORA.strftime('%d/%m %H:%M')}. Extraé de noticias o mensajes logísticos de Argentina "
                "eventos que afecten camiones de arena por las rutas RN 33, RN 35, RN 152, RN 22 y RP 7. Respondé solo JSON: "
                '{"paro": {"empieza_en_h": n, "dura_h": n} | null, "corte": {"ruta": "RN xx", "empieza_en_h": n, "dura_h": n} | null}'),
                messages=[{"role": "user", "content": txt}])
            res, via = json.loads(r.content[0].text.strip().strip("`").removeprefix("json").strip()), "IA (Claude)"
        except Exception:
            t2 = txt.lower()
            hs = [float(v) for v in re.findall(r"(\d+)\s*(?:h\b|hs\b|horas)", t2)]
            ruta_m = re.search(r"r[np]\s*\d+", t2)
            res = {"paro": {"dura_h": hs[0] if hs else 24} if "paro" in t2 else None,
                   "corte": {"ruta": ruta_m.group(0).upper() if ruta_m else None, "dura_h": hs[-1] if hs else 12} if "corte" in t2 else None}
        st.success(f"Detectado ({via}):")
        st.json(res)
        st.caption("Cargá estos valores en los controles de Rutas y Paro de arriba para simularlos.")

st.markdown('<div style="font-size:11px;color:#64748b;margin-top:6px">SandOps · Vaca Muerta Build 2026 · L07 · '
            'Clima: Open-Meteo. Rutas (Vialidad Nacional) y paros: conectores simulados. Programa, camiones y costos: SIMULADOS.</div>',
            unsafe_allow_html=True)
