"""Vaca Muerta Build · L07 Abastecimiento de arena por etapa — esqueleto Streamlit + IA.

Correr local:   pip install streamlit pandas plotly anthropic
                streamlit run app.py
IA (opcional):  crear .streamlit/secrets.toml con  ANTHROPIC_API_KEY = "sk-..."
Sin clave, la app funciona igual con un intérprete simple (regex) en lugar del LLM.
Datos: CSV ficticios del kit (carpeta data/) o los que suban desde la barra lateral.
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


# ----------------------------------------------------------------- simulación
def simular(prog, cam, stock0, descarga_h, demora_h, extra=()):
    """La etapa arranca solo si toda su arena está en silos. Devuelve etapas, serie de stock y NPT."""
    llegadas = [
        {"tipo": r.tipo_arena, "t": r.toneladas, "llega": r.eta_h + (demora_h if r.demora_h > 0 else 0)}
        for r in cam.itertuples()
    ] + list(extra)
    llegadas.sort(key=lambda x: x["llega"])
    libre = 0.0
    for c in llegadas:  # cola de descarga
        c["disp"] = max(c["llega"], libre) + 1 / descarga_h
        libre = c["disp"]
    stock, i, reloj, corrimiento = dict(stock0), 0, 0.0, 0.0
    serie, etapas = [(0.0, dict(stock))], []

    def absorber(t):
        nonlocal i
        while i < len(llegadas) and llegadas[i]["disp"] <= t:
            stock[llegadas[i]["tipo"]] += llegadas[i]["t"]
            serie.append((llegadas[i]["disp"], dict(stock)))
            i += 1

    for e in prog.itertuples():
        inicio = max(e.inicio_h + corrimiento, reloj)
        absorber(inicio)
        margen = {k: stock[k] - getattr(e, col) for k, col in TIPOS.items()}
        while any(stock[k] < getattr(e, col) for k, col in TIPOS.items()) and i < len(llegadas):
            inicio = max(inicio, llegadas[i]["disp"])
            absorber(inicio)
        espera = inicio - (e.inicio_h + corrimiento)
        corrimiento += espera
        for k, col in TIPOS.items():
            stock[k] -= getattr(e, col)
        serie.append((inicio, dict(stock)))
        reloj = inicio + e.bombeo_h
        etapas.append({"etapa": e.etapa, "prog_h": e.inicio_h, "real_h": inicio, "espera_h": espera,
                       "margen_100": margen["malla100"], "margen_4070": margen["malla4070"]})
    return pd.DataFrame(etapas), serie, sum(x["espera_h"] for x in etapas)


def recomendar(prog, cam, stock0, ahora, lead_h, descarga_h, demora_h):
    """Busca la primera etapa con espera, pide camiones (+1 de margen) y repite."""
    base = simular(prog, cam, stock0, descarga_h, demora_h)
    extra, acciones, cur = [], [], base
    for _ in range(6):
        df = cur[0]
        fila = df[(df.real_h >= ahora) & (df.espera_h > 0.01)]
        if fila.empty:
            break
        e = fila.iloc[0]
        k = "malla100" if e.margen_100 < e.margen_4070 else "malla4070"
        falta = max(CAMION_T, -min(e.margen_100, e.margen_4070))
        n = math.ceil(falta / CAMION_T) + 1
        llegar = e.prog_h - 0.5
        pedir = llegar - lead_h
        t0 = max(ahora + lead_h, llegar - 2.5)
        extra += [{"tipo": k, "t": CAMION_T, "llega": t0 + j * 0.3} for j in range(n)]
        acciones.append({"etapa": e.etapa, "tipo": NOMBRE[k], "falta_t": round(falta), "camiones": n,
                         "pedir_antes": hora(pedir) if ahora <= pedir else "YA (tarde: adelantar camiones)",
                         "en_locacion_antes": hora(llegar)})
        cur = simular(prog, cam, stock0, descarga_h, demora_h, extra)
    return base, cur, acciones


# ----------------------------------------------------------------- IA
def cliente_ia():
    try:
        import anthropic
        return anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
    except Exception:
        return None


def interpretar_mensaje(texto, ia):
    """Mensaje libre de despacho -> {tipo, demora_h, hora}. Usa LLM si hay clave; si no, regex."""
    if ia:
        r = ia.messages.create(
            model="claude-sonnet-5-5", max_tokens=200,
            system="Extraés datos de mensajes de despacho de arena para fractura. Respondé solo JSON: "
                   '{"tipo": "malla100"|"malla4070"|null, "demora_h": número|null, "hora": "HH:MM"|null}',
            messages=[{"role": "user", "content": texto}])
        try:
            return json.loads(r.content[0].text), "LLM"
        except Exception:
            pass
    h = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:h\b|hs\b|horas?)", texto.lower())
    c = re.search(r"\b(\d{1,2}:\d{2})\b", texto)
    tipo = "malla4070" if re.search(r"40\s*/\s*70", texto) else "malla100" if re.search(r"\b100\b", texto) else None
    return {"tipo": tipo, "demora_h": float(h.group(1).replace(",", ".")) if h else None,
            "hora": c.group(1) if c else None}, "regex"


def preguntar(pregunta, contexto, ia):
    if not ia:
        return "Configurá ANTHROPIC_API_KEY en los secrets para activar el asistente."
    r = ia.messages.create(
        model="claude-sonnet-5-5", max_tokens=400,
        system="Sos asistente de un supervisor de fractura en Vaca Muerta. Respondé corto, en español "
               "rioplatense, solo con los datos del contexto. Si falta un dato, decilo.",
        messages=[{"role": "user", "content": f"Contexto:\n{contexto}\n\nPregunta: {pregunta}"}])
    return r.content[0].text


# ----------------------------------------------------------------- interfaz
ia = cliente_ia()
with st.sidebar:
    st.header("Datos")
    up = [st.file_uploader(n, type="csv") for n in ("Programa de etapas", "Camiones", "Stock inicial")]
    prog, cam, stock0 = cargar(*up)
    st.caption("Sin archivos se usan los datos ficticios del kit.")
    st.header("Parámetros")
    lead = st.select_slider("Tiempo para que llegue un pedido nuevo (h)", [3, 4, 5, 6], 4)
    descarga = st.select_slider("Capacidad de descarga (camiones/h)", [4, 6, 8], 6)
    st.caption("IA: " + ("conectada" if ia else "sin clave, modo regex"))

st.title("¿Qué arena pedir o adelantar para que no frene el bombeo?")
if "demora" not in st.session_state:
    st.session_state.update(demora=0.0, ahora=2.5)

c1, c2 = st.columns([1.3, 1])
with c2:
    msg = st.text_area("Mensaje de despacho (WhatsApp, mail)",
                       "Despacho 08:30 — el convoy de 40/70 quedó parado en el control de ruta 7, estiman 6 h de demora.")
    if st.button("Interpretar con IA", type="primary"):
        d, via = interpretar_mensaje(msg, ia)
        st.session_state.demora = d.get("demora_h") or 0.0
        if d.get("hora"):
            hh, mm = map(int, d["hora"].split(":"))
            st.session_state.ahora = max(0.0, min(12.0, hh + mm / 60 - 6))
        st.success(f"Detectado ({via}): {d}")
    st.session_state.ahora = st.slider("Hora de decisión (h desde las 06:00)", 0.0, 12.0, st.session_state.ahora, 0.5)

base, despues, acciones = recomendar(prog, cam, stock0, st.session_state.ahora, lead, descarga, st.session_state.demora)
with c1:
    st.subheader(f"Recomendación a las {hora(st.session_state.ahora)}")
    if acciones:
        for a in acciones:
            st.markdown(f"**Pedí {a['camiones']} camiones de {a['tipo']} antes de las {a['pedir_antes']}** "
                        f"para la etapa {a['etapa']} (faltan {a['falta_t']} t).")
    else:
        st.markdown("**El stock cubre el programa.**")
    m1, m2, m3 = st.columns(3)
    m1.metric("NPT por arena sin acción", f"{base[2]:.1f} h")
    m2.metric("NPT con la recomendación", f"{despues[2]:.1f} h", delta=f"{despues[2] - base[2]:.1f} h", delta_color="inverse")
    m3.metric("Camiones extra", sum(a["camiones"] for a in acciones))

escenario = st.radio("Escenario", ["Sin acción", "Con recomendación"], horizontal=True)
etapas, serie, _ = base if escenario == "Sin acción" else despues
fig = go.Figure()
for k, color in (("malla4070", "#c8743f"), ("malla100", "#a8822e")):
    fig.add_trace(go.Scatter(x=[T0 + pd.Timedelta(hours=t) for t, _ in serie], y=[s[k] for _, s in serie],
                             name=NOMBRE[k], line_shape="hv", line_color=color))
for e in etapas.itertuples():
    if e.espera_h > 0.01:
        fig.add_vrect(x0=T0 + pd.Timedelta(hours=e.real_h - e.espera_h), x1=T0 + pd.Timedelta(hours=e.real_h),
                      fillcolor="red", opacity=0.15, line_width=0, annotation_text=f"{e.etapa} espera")
fig.update_layout(height=380, yaxis_title="t en silos", margin=dict(l=10, r=10, t=10, b=10))
st.plotly_chart(fig, width="stretch")

vista = etapas.assign(inicio_prog=etapas.prog_h.map(hora), inicio_real=etapas.real_h.map(hora)).round(1)
st.dataframe(vista[["etapa", "inicio_prog", "inicio_real", "espera_h", "margen_100", "margen_4070"]],
             width="stretch", hide_index=True)

st.subheader("Preguntale al asistente")
if q := st.chat_input("Ej.: ¿qué etapa está más justa de malla 100 mañana?"):
    ctx = f"Acciones: {acciones}\nEtapas:\n{vista.head(12).to_csv(index=False)}"
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        st.write(preguntar(q, ctx, ia))
st.caption("Datos ficticios para la demo.")
