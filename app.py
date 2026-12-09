"""Vaca Muerta Build · L07 Abastecimiento de arena por etapa — Streamlit + IA.

Logística modelada:
  planta de arena --(camión, distancia y clima)--> acopio a granel (sand pile) en locación
  --(pala mecánica + cinta)--> equipos de fractura.
Regla: una etapa arranca solo si toda su arena (de cada malla) está en el pile.
Si la pala + cinta no alcanza el ritmo de la etapa, el bombeo se estira (NPT por alimentación).

Correr local:   pip install -r requirements.txt  ->  streamlit run app.py
IA (opcional):  secret ANTHROPIC_API_KEY. Sin clave funciona con un intérprete simple.
Datos ficticios del kit (carpeta data/) o CSV propios desde la barra lateral.
"""
import json, math, re
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="L07 · Arena por etapa", layout="wide")
DATA = Path(__file__).parent / "data"
T0 = pd.Timestamp("2026-12-10 06:00")
TIPOS = {"malla100": "malla100_t", "malla4070": "malla4070_t"}
NOMBRE = {"malla100": "malla 100", "malla4070": "malla 40/70"}
CAMION_T = 30
DIST_BASE_KM = 110          # distancia con la que se programaron los ETA del archivo
VEL_KMH = 50                # velocidad media efectiva del camión cargado
CLIMA = {                   # factor sobre el tiempo de viaje, factor sobre la capacidad de pala + cinta
    "Bueno": (1.0, 1.0),
    "Viento / polvo (visibilidad reducida)": (1.25, 0.95),
    "Lluvia / barro en caminos internos": (1.6, 0.85),
    "Nieve o ruta con corte parcial": (2.2, 0.8),
}


# ----------------------------------------------------------------- datos
@st.cache_data
def cargar(prog_file=None, cam_file=None, stock_file=None):
    prog = pd.read_csv(prog_file or DATA / "l07_programa_etapas.csv", parse_dates=["inicio_programado"])
    cam = pd.read_csv(cam_file or DATA / "l07_camiones.csv", parse_dates=["eta_original"])
    stock = pd.read_csv(stock_file or DATA / "l07_stock_inicial.csv")
    prog["inicio_h"] = (prog["inicio_programado"] - T0).dt.total_seconds() / 3600
    cam["eta_h"] = (cam["eta_original"] - T0).dt.total_seconds() / 3600
    return prog, cam, dict(zip(stock["tipo_arena"], stock["stock_t"]))


def hora(h):
    return (T0 + pd.Timedelta(hours=h)).strftime("%d/%m %H:%M")


def viaje_h(dist_km, clima):
    return dist_km / VEL_KMH * CLIMA[clima][0]


# ----------------------------------------------------------------- simulación
def simular(prog, cam, stock0, p, extra=()):
    """p: ahora, dist, clima, demora, descarga_h (camiones/h que vuelcan en el pile), pala_th (t/h).
    Los cambios de distancia, clima y demora afectan a los camiones que todavía no llegaron a la hora de decisión."""
    dv = viaje_h(p["dist"], p["clima"]) - viaje_h(DIST_BASE_KM, "Bueno")
    llegadas = []
    for r in cam.itertuples():
        llega = r.eta_h
        if llega > p["ahora"]:
            llega += dv + (p["demora"] if r.demora_h > 0 else 0)
        llegadas.append({"tipo": r.tipo_arena, "t": r.toneladas, "llega": llega})
    llegadas += list(extra)
    llegadas.sort(key=lambda x: x["llega"])
    libre = 0.0
    for c in llegadas:  # cola de vuelco en el pile
        c["disp"] = max(c["llega"], libre) + 1 / p["descarga_h"]
        libre = c["disp"]
    pala = p["pala_th"] * CLIMA[p["clima"]][1]
    stock, i, reloj, corr = dict(stock0), 0, 0.0, 0.0
    serie, etapas = [(0.0, dict(stock))], []

    def absorber(t):
        nonlocal i
        while i < len(llegadas) and llegadas[i]["disp"] <= t:
            stock[llegadas[i]["tipo"]] += llegadas[i]["t"]
            serie.append((llegadas[i]["disp"], dict(stock)))
            i += 1

    for e in prog.itertuples():
        inicio = max(e.inicio_h + corr, reloj)
        absorber(inicio)
        margen = {k: stock[k] - getattr(e, col) for k, col in TIPOS.items()}
        while any(stock[k] < getattr(e, col) for k, col in TIPOS.items()) and i < len(llegadas):
            inicio = max(inicio, llegadas[i]["disp"])
            absorber(inicio)
        espera = inicio - (e.inicio_h + corr)
        total_t = e.malla100_t + e.malla4070_t
        bombeo = max(e.bombeo_h, total_t / pala)          # la pala + cinta limita el ritmo
        npt_alim = bombeo - e.bombeo_h
        corr += espera + npt_alim
        for k, col in TIPOS.items():
            stock[k] -= getattr(e, col)
        serie.append((inicio, dict(stock)))
        reloj = inicio + bombeo
        etapas.append({"etapa": e.etapa, "prog_h": e.inicio_h, "real_h": inicio, "espera_h": espera,
                       "npt_alim_h": npt_alim, "margen_100": margen["malla100"], "margen_4070": margen["malla4070"],
                       "ritmo_th": total_t / e.bombeo_h})
    df = pd.DataFrame(etapas)
    return df, serie, float(df.espera_h.sum() + df.npt_alim_h.sum())


def primera_npt(df, ahora=0.0):
    f = df[(df.real_h >= ahora) & ((df.espera_h > 0.01) | (df.npt_alim_h > 0.01))]
    return None if f.empty else f.iloc[0]


def recomendar(prog, cam, stock0, p, carga_h):
    """Primera etapa con espera por arena: pedir camiones (+1 de margen); repetir hasta limpiar el programa."""
    lead = carga_h + viaje_h(p["dist"], p["clima"])
    base = simular(prog, cam, stock0, p)
    extra, acciones, cur, vistas = [], [], base, set()
    for _ in range(8):
        df = cur[0]
        f = df[(df.real_h >= p["ahora"]) & (df.espera_h > 0.01) & ~df.etapa.isin(vistas)]
        if f.empty:
            break
        e = f.iloc[0]
        vistas.add(e.etapa)
        k = "malla100" if e.margen_100 < e.margen_4070 else "malla4070"
        falta = max(CAMION_T, -min(e.margen_100, e.margen_4070))
        n = math.ceil(falta / CAMION_T) + 1
        llegar = e.prog_h - 0.5
        pedir = llegar - lead
        t0 = max(p["ahora"] + lead, llegar - 2.5)
        extra += [{"tipo": k, "t": CAMION_T, "llega": t0 + j * 0.3} for j in range(n)]
        acciones.append({"etapa": e.etapa, "tipo": NOMBRE[k], "falta_t": round(falta), "camiones": n,
                         "a_tiempo": p["ahora"] <= pedir, "pedir_antes": hora(pedir),
                         "llegan": hora(t0), "en_locacion_antes": hora(llegar)})
        prueba = simular(prog, cam, stock0, p, extra)
        if prueba[2] > cur[2] + 0.01:          # si el pedido no mejora (llega tarde y congestiona), se descarta
            extra = extra[:-n]
            acciones[-1]["sin_efecto"] = True
        else:
            cur = prueba
    acciones = [a for a in acciones if not a.get("sin_efecto")] or acciones[:1]
    return base, cur, acciones, lead


@st.cache_data
def sensibilidad(_prog, _cam, stock0, p_items, clave):
    """NPT sin acción al variar la distancia, para cada clima."""
    p = dict(p_items)
    filas = []
    for clima in CLIMA:
        for d in range(50, 310, 10):
            df, _, npt = simular(_prog, _cam, stock0, {**p, "dist": d, "clima": clima})
            e = primera_npt(df, p["ahora"])
            filas.append({"clima": clima, "dist": d, "npt": npt, "etapa": None if e is None else e.etapa})
    return pd.DataFrame(filas)


# ----------------------------------------------------------------- IA
def cliente_ia():
    try:
        import anthropic
        return anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
    except Exception:
        return None


def interpretar_mensaje(texto, ia):
    """Mensaje libre de despacho -> {tipo, demora_h, hora, distancia_km, clima}. LLM si hay clave; si no, regex."""
    if ia:
        try:
            r = ia.messages.create(
                model="claude-sonnet-5-5", max_tokens=250,
                system="Extraés datos de mensajes de despacho de arena para fractura en Vaca Muerta. "
                       "Respondé solo JSON, sin texto extra: {\"tipo\": \"malla100\"|\"malla4070\"|null, "
                       "\"demora_h\": número|null, \"hora\": \"HH:MM\"|null, \"distancia_km\": número|null, "
                       f"\"clima\": uno de {list(CLIMA)} o null}}",
                messages=[{"role": "user", "content": texto}])
            txt = r.content[0].text.strip().strip("`").removeprefix("json").strip()
            return json.loads(txt), "LLM"
        except Exception as ex:
            st.warning(f"La IA no respondió ({type(ex).__name__}); uso el intérprete simple.")
    t = texto.lower()
    h = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:h\b|hs\b|horas?)", t)
    km = re.search(r"(\d+)\s*km", t)
    c = re.search(r"\b(\d{1,2}:\d{2})\b", t)
    tipo = "malla4070" if re.search(r"40\s*/\s*70", t) else "malla100" if re.search(r"\b100\b", t) else None
    clima = ("Nieve o ruta con corte parcial" if re.search(r"nieve|corte", t) else
             "Lluvia / barro en caminos internos" if re.search(r"lluvia|llueve|barro", t) else
             "Viento / polvo (visibilidad reducida)" if re.search(r"viento|polvo", t) else None)
    return {"tipo": tipo, "demora_h": float(h.group(1).replace(",", ".")) if h else None,
            "hora": c.group(1) if c else None, "distancia_km": int(km.group(1)) if km else None,
            "clima": clima}, "regex"


def preguntar(pregunta, contexto, ia):
    if not ia:
        return "Configurá ANTHROPIC_API_KEY en los secrets para activar el asistente."
    r = ia.messages.create(
        model="claude-sonnet-5-5", max_tokens=400,
        system="Sos asistente de un supervisor de fractura en Vaca Muerta. La arena llega en camiones a un "
               "acopio a granel (sand pile) y se carga con pala mecánica a una cinta que alimenta los equipos. "
               "Respondé corto, en español rioplatense, solo con los datos del contexto. Si falta un dato, decilo.",
        messages=[{"role": "user", "content": f"Contexto:\n{contexto}\n\nPregunta: {pregunta}"}])
    return r.content[0].text


# ----------------------------------------------------------------- interfaz
ia = cliente_ia()
ss = st.session_state
for k, v in {"demora": 0.0, "ahora": 2.5, "dist": DIST_BASE_KM, "clima": "Bueno"}.items():
    ss.setdefault(k, v)

with st.sidebar:
    st.header("Datos")
    up = [st.file_uploader(n, type="csv") for n in ("Programa de etapas", "Camiones", "Stock inicial en pile")]
    prog, cam, stock0 = cargar(*up)
    st.caption("Sin archivos se usan los datos ficticios del kit.")
    st.header("Logística")
    carga = st.select_slider("Carga en planta para un pedido nuevo (h)", [0.5, 1.0, 1.5, 2.0, 3.0], 1.5)
    descarga = st.select_slider("Vuelcos en el pile (camiones/h)", [4, 6, 8, 10], 8)
    pala = st.select_slider("Capacidad pala + cinta (t/h)", [120, 150, 180, 220, 260], 220)
    st.caption("IA: " + ("conectada" if ia else "sin clave, modo simple"))

st.title("¿Qué arena pedir o adelantar para que no frene el bombeo?")
st.caption("Planta de arena → camión → acopio a granel en locación → pala mecánica → cinta → equipos.")

c1, c2 = st.columns([1.3, 1])
with c2:
    msg = st.text_area("Mensaje de despacho (WhatsApp, mail)",
                       "Despacho 08:30 — el convoy de 40/70 quedó parado en el control de ruta 7, "
                       "estiman 6 h de demora. Desvío por ruta alternativa, 160 km. Llueve en Añelo.")
    if st.button("Interpretar con IA", type="primary"):
        d, via = interpretar_mensaje(msg, ia)
        if d.get("demora_h") is not None:
            ss.demora = float(d["demora_h"])
        if d.get("distancia_km"):
            ss.dist = int(min(300, max(50, round(d["distancia_km"] / 10) * 10)))
        if d.get("clima") in CLIMA:
            ss.clima = d["clima"]
        if d.get("hora"):
            hh, mm = map(int, d["hora"].split(":"))
            ss.ahora = max(0.0, min(12.0, round((hh + mm / 60 - 6) * 2) / 2))
        st.success(f"Detectado ({via}): {d}")
    st.slider("Hora de decisión (h desde las 06:00)", 0.0, 12.0, step=0.5, key="ahora")
    st.slider("Distancia planta → locación (km)", 50, 300, step=10, key="dist")
    st.selectbox("Clima en ruta y locación", list(CLIMA), key="clima")
    st.slider("Demora informada del convoy (h)", 0.0, 12.0, step=0.5, key="demora")

p = {"ahora": ss.ahora, "dist": ss.dist, "clima": ss.clima, "demora": ss.demora,
     "descarga_h": descarga, "pala_th": pala}
base, despues, acciones, lead = recomendar(prog, cam, stock0, p, carga)
with c1:
    st.subheader(f"Recomendación a las {hora(ss.ahora)}")
    st.caption(f"Viaje actual: {viaje_h(ss.dist, ss.clima):.1f} h · un pedido nuevo tarda {lead:.1f} h en llegar.")
    if acciones:
        for a in acciones:
            if a["a_tiempo"]:
                st.markdown(f"**Pedí {a['camiones']} camiones de {a['tipo']} antes de las {a['pedir_antes']}** "
                            f"para la etapa {a['etapa']} (faltan {a['falta_t']} t).")
            else:
                st.markdown(f"**Pedí YA {a['camiones']} camiones de {a['tipo']}** para la etapa {a['etapa']} "
                            f"(faltan {a['falta_t']} t): llegan {a['llegan']}, tarde para las {a['en_locacion_antes']}. "
                            "Avisar al cliente y evaluar reordenar etapas.")
    else:
        st.markdown("**El acopio cubre el programa.** No hace falta pedir nada extra.")
    e0 = primera_npt(base[0], ss.ahora)
    alim = float(base[0].npt_alim_h.sum())
    if alim > 0.01:
        st.warning(f"La pala + cinta no alcanza el ritmo de algunas etapas: {alim:.1f} h de NPT por alimentación. "
                   "Sumar una pala o subir la capacidad de cinta.")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("NPT sin acción", f"{base[2]:.1f} h")
    m2.metric("NPT con la recomendación", f"{despues[2]:.1f} h", delta=f"{despues[2] - base[2]:.1f} h", delta_color="inverse")
    m3.metric("Primera etapa con NPT", "—" if e0 is None else e0.etapa)
    m4.metric("Camiones extra", sum(a["camiones"] for a in acciones))

tab1, tab2, tab3 = st.tabs(["Acopio en el tiempo", "¿A qué distancia empiezo a perder?", "Programa de etapas"])
with tab1:
    escenario = st.radio("Escenario", ["Sin acción", "Con recomendación"], horizontal=True)
    etapas, serie, _ = base if escenario == "Sin acción" else despues
    fig = go.Figure()
    for k, color in (("malla4070", "#c8743f"), ("malla100", "#a8822e")):
        fig.add_trace(go.Scatter(x=[T0 + pd.Timedelta(hours=t) for t, _ in serie], y=[s[k] for _, s in serie],
                                 name=f"{NOMBRE[k]} en pile (t)", line_shape="hv", line_color=color))
    for e in etapas.itertuples():
        if e.espera_h > 0.01:
            fig.add_vrect(x0=T0 + pd.Timedelta(hours=e.real_h - e.espera_h), x1=T0 + pd.Timedelta(hours=e.real_h),
                          fillcolor="red", opacity=0.15, line_width=0, annotation_text=f"{e.etapa}")
    fig.add_vline(x=T0 + pd.Timedelta(hours=ss.ahora), line_dash="dash", line_color="gray")
    fig.update_layout(height=380, yaxis_title="t en el pile", margin=dict(l=10, r=10, t=10, b=10),
                      legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(fig, width="stretch")
with tab2:
    sens = sensibilidad(prog, cam, stock0, tuple({k: v for k, v in p.items() if k not in ("dist", "clima")}.items()),
                        (len(prog), len(cam)))
    fig2 = go.Figure()
    for clima, color in zip(CLIMA, ("#2f7d4f", "#a8822e", "#c8743f", "#c0362c")):
        s = sens[sens.clima == clima]
        fig2.add_trace(go.Scatter(x=s.dist, y=s.npt, name=clima, line_color=color, mode="lines+markers",
                                  customdata=s.etapa.fillna("—"),
                                  hovertemplate="%{x} km: %{y:.1f} h de NPT<br>primera etapa: %{customdata}<extra></extra>"))
    fig2.add_vline(x=ss.dist, line_dash="dash", line_color="gray", annotation_text="hoy")
    fig2.update_layout(height=380, xaxis_title="Distancia planta → locación (km)", yaxis_title="NPT sin acción (h)",
                       margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.25))
    st.plotly_chart(fig2, width="stretch")
    cur = sens[sens.clima == ss.clima]
    umbral = cur[cur.npt > 0.01]
    st.markdown(f"Con clima **{ss.clima.lower()}** y sin actuar, el NPT aparece a partir de "
                f"**{int(umbral.dist.min())} km** (primera etapa afectada: {umbral.iloc[0].etapa})."
                if not umbral.empty else f"Con clima **{ss.clima.lower()}** no hay NPT en todo el rango de 50 a 300 km.")
with tab3:
    vista = base[0].assign(inicio_prog=base[0].prog_h.map(hora), inicio_real=base[0].real_h.map(hora)).round(1)
    st.dataframe(vista[["etapa", "inicio_prog", "inicio_real", "espera_h", "npt_alim_h", "margen_100", "margen_4070", "ritmo_th"]],
                 width="stretch", hide_index=True)

st.subheader("Preguntale al asistente")
if q := st.chat_input("Ej.: ¿si se corta la ruta, qué etapa frena primero?"):
    ctx = (f"Hora de decisión {hora(ss.ahora)}; distancia {ss.dist} km; clima {ss.clima}; demora convoy {ss.demora} h; "
           f"pala+cinta {pala} t/h.\nAcciones: {acciones}\nEtapas sin acción:\n{vista.head(12).to_csv(index=False)}")
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        st.write(preguntar(q, ctx, ia))
st.caption("Datos ficticios para la demo.")
