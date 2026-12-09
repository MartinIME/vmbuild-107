"""SandOps · L07 — Última milla: planta de arena → pad, sin NPT.
Planta principal YPF-AESA (Añelo) y planta de contingencia (Allen). Contingencias: clima, rutas y paros.
Motor determinista: ultima_milla.py. Clima: Open-Meteo en vivo. Rutas y paros: simulados. Costos: SIMULADOS.
"""
import html, json
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import ultima_milla as U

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
.block-container{padding:.8rem 1.4rem 1rem!important;max-width:1500px}
h1,h2,h3,h4,p,label,span,div{color:var(--tx)}
.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:4px 0 10px;border-bottom:1px solid var(--ln);margin-bottom:10px}
.brand{font-weight:800;font-size:20px}.brand b{color:var(--ac)}
.tag{font:600 11px Inter;padding:3px 9px;border-radius:99px;border:1px solid var(--ln);color:var(--mu)}.tag.sim{border-color:#7c3aed;color:#c4b5fd}
.pn{background:var(--pn);border:1px solid var(--ln);border-radius:14px;padding:12px 14px;margin-bottom:10px}
.pn h4{margin:0 0 8px;font-size:12.5px;letter-spacing:.8px;color:var(--mu);font-weight:700}
.hero{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px}
.hero div{background:var(--pn2);border:1px solid var(--ln);border-left:4px solid var(--c);border-radius:10px;padding:8px 12px}
.hero small{color:var(--mu);font-size:11.5px}.hero b{display:block;font-size:28px;font-weight:800;line-height:1.1}
.cb{display:flex;justify-content:space-between;gap:8px;font-size:12.5px;color:var(--mu);padding:2px 0}.cb b{color:var(--tx);white-space:nowrap}
.mx{display:grid;grid-template-columns:118px 1fr 96px;gap:4px 10px;align-items:center;padding:6px 6px;border-radius:8px}
.mx.on{background:rgba(56,189,248,.10);outline:1px solid rgba(56,189,248,.45)}
.mx .n{font-size:13px;font-weight:600}.mx .n i{font-style:normal;font-size:10.5px;color:var(--mu);display:block;font-weight:400}
.mx .u{text-align:right;font-weight:800;font-size:13.5px;white-space:nowrap}.mx .u i{display:block;font-style:normal;font-weight:500;font-size:11px;color:#7dd3fc}
.bars{display:flex;flex-direction:column;gap:3px}.bars span{display:block;height:9px;border-radius:5px;min-width:2px}
.bars em{font-style:normal;font-size:11px;color:var(--mu)}
.sol{background:var(--pn2);border:1px solid var(--ln);border-radius:12px;padding:10px 12px;margin-bottom:8px;border-left:4px solid var(--c,var(--ac))}
.sol .t{font-weight:800;font-size:15px;line-height:1.25}.sol .r{font-size:12.5px;color:var(--mu);margin-top:4px}
.sol ul{margin:6px 0 0;padding-left:18px}.sol li{font-size:13.5px;margin:2px 0}
[data-testid=stButtonGroup] button,button[data-variant]{background:#111827!important;border:1px solid #1f2a3d!important;color:#e6edf7!important}
button[data-variant][data-selected=true],button[data-variant][aria-pressed=true]{background:rgba(56,189,248,.2)!important;border-color:#38bdf8!important;color:#bae6fd!important}
[data-testid=stExpander]{background:var(--pn);border:1px solid var(--ln)!important;border-radius:12px}
@keyframes blink{50%{opacity:.35}}@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ clima en vivo (Open-Meteo)
@st.cache_data(ttl=1800, show_spinner=False)
def clima_api(ahora_iso):
    ahora = pd.Timestamp(ahora_iso)
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
        "latitude": ",".join(str(p[1]) for p in U.PUNTOS_CLIMA), "longitude": ",".join(str(p[2]) for p in U.PUNTOS_CLIMA),
        "hourly": "temperature_2m,precipitation,wind_gusts_10m", "forecast_days": 3, "timezone": TZ})
    r.raise_for_status()
    data = r.json()
    data = data if isinstance(data, list) else [data]
    out = []
    for d in data:
        h = pd.DataFrame(d["hourly"])
        h["time"] = pd.to_datetime(h["time"]).dt.tz_localize(TZ)
        h["h"] = (h.time - ahora).dt.total_seconds() / 3600
        out.append(h[(h.h >= 0) & (h.h <= 36)][["h", "temperature_2m", "precipitation", "wind_gusts_10m"]].to_dict("list"))
    return out, pd.Timestamp.now(tz=TZ).strftime("%H:%M")


def evento_clima_vivo(series):
    """Lluvia acumulada >= 8 mm en 12 h en el pad corta el ripio 10 h; ráfagas >= 70 km/h restringen la circulación."""
    pad = pd.DataFrame(series[1])
    acc = pad.precipitation.rolling(12, min_periods=1).sum()
    if (acc >= 8).any():
        ini = float(pad.h[acc >= 8].iloc[0])
        return {"tipo": "lluvia", "ini": ini, "fin": ini + 10}, f"lluvia de {acc.max():.0f} mm en 12 h en el pad"
    rf = pd.concat([pd.DataFrame(s) for s in series[:2]])
    fuerte = rf[rf.wind_gusts_10m >= 70]
    if len(fuerte):
        return ({"tipo": "viento", "ini": float(fuerte.h.min()), "fin": float(fuerte.h.max()) + 1},
                f"ráfagas de hasta {rf.wind_gusts_10m.max():.0f} km/h")
    return None, "sin eventos que afecten la última milla"


# ------------------------------------------------------------------ encabezado y contingencias
st.markdown(f'<div class="bar"><span class="brand">SAND<b>OPS</b> · Última milla</span>'
            f'<span class="tag">Planta YPF-AESA Añelo → Pad VM-Norte · {U.viaje_base():.1f} h de viaje</span>'
            f'<span class="tag">Contingencia: planta Allen ({U.viaje_base("allen"):.1f} h)</span>'
            f'<span class="tag">Zipper A-B-C · 2 h + 15 min de mtto</span><span class="tag">Ahora {AHORA.strftime("%d/%m %H:%M")}</span>'
            f'<span class="tag sim">OPERACIÓN SIMULADA</span></div>', unsafe_allow_html=True)

k1, k2, k3 = st.columns(3)
with k1:
    st.markdown("**🌦 Clima**")
    modo = st.radio("Clima", ["En vivo (Open-Meteo)", "Lluvia: ripio intransitable", "Viento fuerte", "Sin efecto"],
                    horizontal=True, label_visibility="collapsed")
    clima_ev, clima_txt, wx = None, "", None
    if modo.startswith("En vivo"):
        try:
            wx, hwx = clima_api(AHORA.isoformat())
            clima_ev, clima_txt = evento_clima_vivo(wx)
            clima_txt = f"Open-Meteo {hwx}: {clima_txt}"
        except Exception:
            clima_txt = "Sin conexión con la API de clima: sin efecto"
    elif modo != "Sin efecto":
        a, b = st.columns(2)
        ini = a.select_slider("Empieza en (h)", [0, 1, 2, 4, 6, 8, 12], 2, key="c_ini")
        dur = b.select_slider("Dura (h)", [4, 6, 8, 10, 12, 18], 10, key="c_dur")
        clima_ev = {"tipo": "lluvia" if modo.startswith("Lluvia") else "viento", "ini": float(ini), "fin": float(ini + dur)}
        clima_txt = "Escenario simulado"
    if clima_txt:
        st.caption(clima_txt)
with k2:
    corte_on = st.toggle("🚧 Rutas · corte (Vialidad / piquete, simulado)")
    corte_ev = None
    if corte_on:
        a, b, c = st.columns([1.5, 1, 1])
        tr = a.selectbox("Tramo", ["S1", "S2", "S3", "S4", "A3"], index=2,
                         format_func=lambda s: f"{U.TRAMOS[s][0]} · {U.TRAMOS[s][1]}")
        ci = b.select_slider("Desde (h)", [0, 1, 2, 4, 6, 8, 12], 1)
        cd = c.select_slider("Dura (h)", [2, 4, 6, 8, 12, 24], 8)
        corte_ev = {"tramo": tr, "ini": float(ci), "fin": float(ci + cd)}
with k3:
    paro_on = st.toggle("✊ Paro de transporte (simulado)")
    paro_ev = None
    if paro_on:
        a, b = st.columns(2)
        pi = a.select_slider("Empieza en (h)", [0, 2, 4, 6, 8, 12, 18, 24], 4)
        pdur = b.select_slider("Dura (h)", [8, 12, 24, 36, 48], 24)
        paro_ev = (float(pi), float(pi + pdur))

ev = {k: v for k, v in (("clima", clima_ev), ("corte", corte_ev), ("paro", paro_ev)) if v}

with st.sidebar:
    st.markdown("### Costo de NPT para la operadora")
    bundle = st.slider("Bundle parado: wireline + tapones + fractura (USD/día)", 80_000, 300_000, U.BUNDLE_DIA, 10_000)
    otros = st.slider("Otros servicios 24/7 en locación (% del bundle)", 0, 80, int(U.OTROS_PCT * 100), 5) / 100
    antic = st.select_slider("Anticipación posible con pronóstico y alertas (h)", [4, 6, 8, 10, 12, 18, 24], 10)


@st.cache_data(show_spinner=False)
def modelo():
    prog = U.programa()
    return prog, U.camiones(prog)


prog, cams = modelo()


def _ev(j):
    e = json.loads(j)
    if e.get("paro"):
        e["paro"] = tuple(e["paro"])
    return e


@st.cache_data(show_spinner=False)
def evaluar(j, ch, antic):
    e = _ev(j)
    base, alts = U.respuestas(prog, cams, e, ch)
    if e:
        b2, a2 = U.respuestas(prog, cams, U.anticipar(e, antic), ch)
        ant = a2[0] if a2 else {"nombre": "sin acción", "npt": b2["npt"], "total": b2["costo"]}
    else:
        ant = {"nombre": "sin acción", "npt": 0.0, "total": 0.0}
    prev = U.simular(prog, cams, e, stock_etapas=8)
    return base, alts, ant, prev


@st.cache_data(show_spinner="Calculando las combinaciones…")
def mat(j, ch):
    return U.matriz(prog, cams, _ev(j), ch)


CH = U.costo_h(bundle, otros)
J = json.dumps(ev, sort_keys=True)
base, alts, ant, prev = evaluar(J, CH, antic)
best = alts[0] if alts else None
filas = mat(J, CH)
activo = tuple(k for k in ("clima", "corte", "paro") if k in ev)
hay = base["npt"] > 0.05

# ------------------------------------------------------------------ tres columnas
ver = st.session_state.get("ver") or "Sin actuar"
sim_v = best["sim"] if (ver == "Con la respuesta" and best) else base
c1, c2, c3 = st.columns([1.0, 1.15, 1.15])

with c1:  # caminos
    cerr, lento, _, paro = U.ventanas(ev)
    paro_ya = bool(paro and paro[0] <= 0 < paro[1])
    usa_picada = any(c.get("picada") for c in sim_v["arr"])

    def estado(seg):
        if paro_ya:
            return "#64748b", ""
        if any(s == seg and a <= 0 < b for s, a, b in cerr):
            return "#ef4444", 'stroke-dasharray="7 5"'
        if any(s == seg for s, a, b in cerr):
            return "#f97316", 'stroke-dasharray="2 4"'
        if lento:
            return "#f59e0b", ""
        return "#22c55e", ""

    X, XA = 120, 345
    YM = {"P": 50, "A": 250, "R": 330, "D": 420, "L": 545}          # esquema, no a escala
    YA = {"AL": 50, "CI": 120, "CE": 190}
    g = ""
    for seg, (y1, y2) in {"S1": (YM["P"], YM["A"]), "S2": (YM["A"], YM["R"]), "S3": (YM["R"], YM["D"]), "S4": (YM["D"], YM["L"])}.items():
        col, dash = estado(seg)
        g += f'<line x1="{X}" y1="{y1}" x2="{X}" y2="{y2}" stroke="{col}" stroke-width="8" stroke-linecap="round" {dash}/>'
        g += f'<text x="{X + 14}" y="{(y1 + y2) / 2 + 4}" font-size="10.5" fill="#64748b">{U.TRAMOS[seg][0]} · {U.TRAMOS[seg][2]} km</text>'
    col, dash = estado("ALT")
    ym = (YM["A"] + YM["D"]) / 2
    g += (f'<path d="M{X},{YM["A"]} C{X - 90},{YM["A"] + 20} {X - 90},{YM["D"] - 20} {X},{YM["D"]}" fill="none" stroke="{col}" '
          f'stroke-width="{5 if usa_picada else 3}" stroke-dasharray="4 5" opacity="{1 if usa_picada else .55}"/>'
          f'<text x="{X - 76}" y="{ym}" font-size="10" fill="#8b9bb4" transform="rotate(-90 {X - 76} {ym})" text-anchor="middle">'
          f'picada alternativa · {U.TRAMOS["ALT"][2]} km ripio</text>')
    for seg, (y1, y2) in {"A1": (YA["AL"], YA["CI"]), "A2": (YA["CI"], YA["CE"])}.items():
        c_, d_ = estado(seg)
        g += f'<line x1="{XA}" y1="{y1}" x2="{XA}" y2="{y2}" stroke="{c_}" stroke-width="5" opacity=".8" {d_}/>'
    c_, d_ = estado("A3")
    g += (f'<path d="M{XA},{YA["CE"]} L{XA},{YM["A"] - 30} Q{XA},{YM["A"]} {XA - 30},{YM["A"]} L{X + 10},{YM["A"]}" fill="none" '
          f'stroke="{c_}" stroke-width="5" opacity=".8" {d_}/>'
          f'<text x="{XA + 8}" y="{(YA["CE"] + YM["A"]) / 2}" font-size="10" fill="#64748b">RP 7 · 85 km</text>')
    nodos = [(X, YM["P"], "Planta arenas YPF-AESA", "Añelo · principal", True), (X, YM["A"], "RP 7 · Añelo", "km 4", False),
             (X, YM["R"], "Rotonda RP 7 / RP 17", "km 14", False), (X, YM["D"], "Desvío a yacimiento", "km 32", False),
             (X, YM["L"], "Locación · Pad VM-Norte", "km 46 · sand pile", True),
             (XA, YA["AL"], "Planta Allen", "Río Negro · contingencia", True), (XA, YA["CI"], "Cipolletti", "RN 22 · km 22", False),
             (XA, YA["CE"], "Centenario", "RP 7 · km 45", False)]
    for x, y, n, s, big in nodos:
        tx, anc = x + 16, "start"
        g += f'<circle cx="{x}" cy="{y}" r="{9 if big else 5}" fill="{"#38bdf8" if big else "#0a0f1a"}" stroke="#e6edf7" stroke-width="2"/>'
        g += (f'<text x="{tx}" y="{y - 2}" text-anchor="{anc}" font-size="{12.5 if big else 11.5}" font-weight="{700 if big else 500}" fill="#e6edf7">{esc(n)}</text>'
              f'<text x="{tx}" y="{y + 12}" text-anchor="{anc}" font-size="10" fill="#8b9bb4">{esc(s)}</text>')
    pos = {"S1": (X, (YM["P"] + YM["A"]) / 2), "S2": (X, (YM["A"] + YM["R"]) / 2), "S3": (X, (YM["R"] + YM["D"]) / 2),
           "S4": (X, (YM["D"] + YM["L"]) / 2), "A3": (XA, (YA["CE"] + YM["A"]) / 2), "ALT": (X - 68, ym)}
    for s, a, b in cerr:
        if s in pos:
            px, py = pos[s]
            g += (f'<g style="animation:blink 1.4s infinite"><circle cx="{px}" cy="{py}" r="11" fill="#ef4444"/>'
                  f'<text x="{px}" y="{py + 4}" text-anchor="middle" font-size="12" font-weight="800" fill="#fff">✕</text></g>'
                  f'<text x="{px + 16}" y="{py + 22}" font-size="10.5" fill="#fca5a5">{reloj(a)}–{reloj(b)}</text>')
    en_ruta = [c for c in sim_v["arr"] if c["sale"] < 0 < c["llega"]]
    prox = min((c["sale"] for c in sim_v["arr"] if c["sale"] >= 0), default=None)
    sub = f"{len(en_ruta)} CAMIONES EN RUTA" if en_ruta else (f"PRÓXIMO DESPACHO {reloj(prox)}" if prox is not None else "")
    st.markdown(f'<div class="pn"><h4>CAMINOS DE LA ARENA · {sub}</h4>'
                f'<svg viewBox="0 0 490 580" width="100%" style="max-height:600px">{g}</svg>'
                f'<div style="font-size:11px;color:#8b9bb4">Esquema, no a escala. Verde libre · ámbar viento · naranja corte programado · '
                f'rojo cortado ahora · gris paro. Distancias aproximadas.</div></div>', unsafe_allow_html=True)
    if wx:
        lin = []
        for (nm, *_), s in zip(U.PUNTOS_CLIMA, wx):
            d = pd.DataFrame(s)
            lin.append(f'<div class="cb">{esc(nm)}<b>{d.temperature_2m.iloc[0]:.0f} °C · {d.precipitation.sum():.0f} mm · '
                       f'ráfagas {d.wind_gusts_10m.max():.0f} km/h</b></div>')
        st.markdown('<div class="pn"><h4>CLIMA EN VIVO · PRÓXIMAS 36 H</h4>' + "".join(lin) + "</div>", unsafe_allow_html=True)

with c2:  # panel de NPT
    st.markdown('<div class="pn"><h4>NPT · ESCENARIO ACTUAL</h4><div class="hero">'
                f'<div style="--c:{"var(--bd)" if hay else "var(--ok)"}"><small>NPT si no se actúa</small><b>{base["npt"]:.1f} h</b></div>'
                f'<div style="--c:{"var(--bd)" if hay else "var(--ok)"}"><small>Costo para la operadora</small><b>{U.usd(base["costo"])}</b></div></div>'
                f'<div class="cb">Bundle parado (wireline + tapones + fractura)<b>{U.usd(bundle / 24)}/h</b></div>'
                f'<div class="cb">Otros servicios 24/7 en locación ({otros:.0%} del bundle)<b>{U.usd(bundle / 24 * otros)}/h</b></div>'
                f'<div class="cb" style="border-top:1px solid #1f2a3d;margin-top:3px;padding-top:4px">Costo por hora de NPT'
                f'<b>{U.usd(CH)}/h · {U.usd(CH * 24)}/día</b></div></div>', unsafe_allow_html=True)
    mx_npt = max(max(f["npt"] for f in filas), 1)
    nom = {"clima": "clima", "corte": "rutas", "paro": "paro"}
    rows = ""
    for f in filas:
        on = "on" if f["claves"] == activo else ""
        tip = (f'<i>caso típico: {", ".join(nom[k] for k in f["usa_tipico"])}</i>' if f["usa_tipico"] else "<i>valores cargados</i>")
        rows += (f'<div class="mx {on}"><div class="n">{esc(f["escenario"])}{tip}</div>'
                 f'<div class="bars"><span style="width:{f["npt"] / mx_npt * 100:.0f}%;background:#ef4444"></span>'
                 f'<span style="width:{f["npt_resp"] / mx_npt * 100:.0f}%;background:#38bdf8"></span>'
                 f'<em>{f["npt"]:.1f} h sin actuar · {f["npt_resp"]:.1f} h con respuesta</em></div>'
                 f'<div class="u">{U.usd(f["costo"])}<i>→ {U.usd(f["total_resp"])}</i></div></div>')
    st.markdown(f'<div class="pn"><h4>NPT Y COSTO POR CONTINGENCIA Y COMBINACIÓN</h4>'
                f'<div style="font-size:11.5px;color:#8b9bb4;margin-bottom:4px"><span style="color:#fca5a5">■</span> sin actuar · '
                f'<span style="color:#7dd3fc">■</span> con la mejor respuesta (costo total = logística + NPT residual)</div>{rows}</div>',
                unsafe_allow_html=True)

with c3:  # soluciones
    if not hay:
        st.markdown('<div class="sol" style="--c:var(--ok)"><div class="t">Sin NPT proyectado</div><div class="r">'
                    'El pile y los despachos programados cubren las 24 etapas. Activá una contingencia para simularla.</div></div>',
                    unsafe_allow_html=True)
    else:
        e0 = base["etapas"][base["etapas"].npt > 0.01].iloc[0]
        causas = ", ".join({"clima": "clima", "corte": "corte de ruta", "paro": "paro"}[k] for k in activo)
        st.markdown(f'<div class="sol" style="--c:var(--bd)"><div class="t">Problema: {base["npt"]:.1f} h de NPT desde la etapa {e0.etapa}</div>'
                    f'<div class="r">Causa: {esc(causas)} · primera etapa frenada {reloj(e0.prog, True)} · '
                    f'{U.usd(base["costo"])} para la operadora.</div></div>', unsafe_allow_html=True)

        def acciones(a):
            out = []
            for k, n in a["cant"].items():
                if k.startswith("Despacho"):
                    out.append(f"Despachar {n} camiones extra desde Añelo ya ({U.DESPACHO_EXTRA_H}/h) para subir el pile antes del evento")
                elif k.startswith("Planta"):
                    out.append(f"Activar la planta de Allen: {n} camiones ({U.ALLEN_H}/h) por RN 22 y RP 7, {U.viaje_base('allen'):.1f} h de viaje")
                else:
                    out.append(f"Desviar por la picada alternativa ({U.TRAMOS['ALT'][2]} km de ripio) mientras dure el corte")
            return out
        for i, a in enumerate(alts[:3]):
            st.markdown(f'<div class="sol" style="--c:{"var(--ac)" if i == 0 else "#334155"}">'
                        f'<div class="t">{"★ Recomendada: " if i == 0 else f"Opción {i + 1}: "}{esc(a["nombre"])}</div>'
                        f'<ul>{"".join(f"<li>{esc(t)}</li>" for t in acciones(a))}</ul>'
                        f'<div class="r">NPT {a["npt"]:.1f} h · logística {U.usd(a["costo_log"])} · '
                        f'<b style="color:#e6edf7">total {U.usd(a["total"])}</b> (ahorra {U.usd(base["costo"] - a["total"])})</div></div>',
                        unsafe_allow_html=True)
        if not alts:
            st.markdown('<div class="sol"><div class="t">Con el evento tan cerca, ninguna palanca reduce el NPT a tiempo</div>'
                        '<div class="r">Ver anticipación y prevención.</div></div>', unsafe_allow_html=True)
        st.markdown(f'<div class="sol" style="--c:#22c55e"><div class="t">Anticipación: detectar el evento {antic} h antes</div>'
                    f'<div class="r">Con pronóstico, alertas de Vialidad y anuncios gremiales, se resuelve con «{esc(ant["nombre"])}»: '
                    f'<b style="color:#e6edf7">{ant["npt"]:.1f} h de NPT</b> · total {U.usd(ant["total"])}.</div></div>'
                    f'<div class="sol" style="--c:#7c3aed"><div class="t">Prevención: 8 etapas de autonomía en el pile</div>'
                    f'<div class="r">Con +{U.TON_ETAPA * 4} t de stock de seguridad: <b style="color:#e6edf7">{prev["npt"]:.1f} h de NPT</b> '
                    f'({U.usd(prev["npt"] * CH)}).</div></div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ programa de etapas
st.segmented_control("Ver programa", ["Sin actuar", "Con la respuesta"], key="ver", default="Sin actuar")
df = sim_v["etapas"]
fig = go.Figure()
for pozo, yv, col in (("A", 3, "#38bdf8"), ("B", 2, "#a78bfa"), ("C", 1, "#34d399")):
    d = df[df.pozo == pozo]
    fig.add_trace(go.Bar(base=d.ini, x=[U.ETAPA_H] * len(d), y=[yv] * len(d), orientation="h", width=0.55, marker_color=col,
                         text=d.etapa, textposition="inside", insidetextanchor="middle", textfont=dict(size=10, color="#04111f"),
                         customdata=[reloj(t, True) for t in d.ini], hovertemplate="%{text} · %{customdata}<extra></extra>", showlegend=False))
    w = d[d.npt > 0.01]
    if len(w):
        fig.add_trace(go.Bar(base=w.ini - w.npt, x=w.npt, y=[yv] * len(w), orientation="h", width=0.55,
                             marker=dict(color="#ef4444", pattern=dict(shape="/")), customdata=w.etapa,
                             hovertemplate="NPT %{x:.1f} h antes de %{customdata}<extra></extra>", showlegend=False))
for k, colr, lab in (("clima", "#f59e0b", "clima"), ("corte", "#ef4444", "corte")):
    if ev.get(k):
        fig.add_vrect(x0=ev[k]["ini"], x1=ev[k]["fin"], fillcolor=colr, opacity=0.08, line_width=0,
                      annotation_text=lab, annotation_font_color=colr)
if ev.get("paro"):
    fig.add_vrect(x0=ev["paro"][0], x1=ev["paro"][1], fillcolor="#7c3aed", opacity=0.12, line_width=0,
                  annotation_text="paro", annotation_position="bottom left", annotation_font_color="#c4b5fd")
H1 = float(df.fin.max()) + 1
ticks = list(range(0, int(H1) + 1, 6))
fig.update_layout(height=230, margin=dict(l=10, r=10, t=10, b=10), barmode="overlay", paper_bgcolor="rgba(0,0,0,0)",
                  plot_bgcolor="#0f172a", font=dict(color="#cbd5e1", family="Inter"),
                  xaxis=dict(range=[0, H1], tickvals=ticks, ticktext=[reloj(t, True) for t in ticks], gridcolor="#1f2a3d"),
                  yaxis=dict(tickvals=[3, 2, 1], ticktext=["Pozo A", "Pozo B", "Pozo C"], gridcolor="#1f2a3d", range=[0.4, 3.6]))
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

with st.expander("Supuestos del modelo"):
    st.markdown(
        f"- Planta principal: planta de arenas de YPF-AESA en Añelo. Contingencia: planta de arena en Allen (Río Negro). Distancias aproximadas.\n"
        f"- Etapa: {U.TON_ETAPA} t de arena, {U.ETAPA_H:.0f} h de bombeo + {U.MTTO_H * 60:.0f} min de mantenimiento. Camiones de {U.CAMION_T} t.\n"
        f"- Pile inicial: {U.STOCK_ETAPAS} etapas; capacidad {U.PILE_MAX_T} t; {U.VUELCOS_H} vuelcos/h. Despacho justo a tiempo desde Añelo.\n"
        f"- Lluvia: el ripio de yacimiento y la picada quedan intransitables. Viento: circulación a la mitad de velocidad y 2 vuelcos/h.\n"
        f"- Paro: no salen camiones y los que están en ruta se detienen.\n"
        f"- Costo de NPT para la operadora = bundle parado (wireline + tapones + fractura) + otros servicios 24/7 "
        f"({', '.join(U.OTROS_DETALLE).lower()}).\n"
        f"- Costos logísticos: camión extra Añelo USD {U.COSTO_ADELANTO}, camión Allen USD {U.COSTO_ALLEN}, "
        f"desvío por picada USD {U.COSTO_PICADA}/camión. Todo SIMULADO.")

st.markdown('<div style="font-size:11px;color:#64748b;margin-top:6px">SandOps · Vaca Muerta Build 2026 · L07 · Clima: Open-Meteo. '
            'Rutas y paros: simulados. Operación y costos: SIMULADOS.</div>', unsafe_allow_html=True)
