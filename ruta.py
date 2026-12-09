"""Motor de SandOps v2: camiones de arena Entre Ríos -> locación en Vaca Muerta.

Tres contingencias: clima en el camino (API Open-Meteo en vivo, con respaldo simulado),
condición de rutas (Vialidad Nacional: conector simulado) y paros de transporte (simulado).
Programa: zipper de 3 pozos, etapas de 2 h de bombeo + 15 min de mantenimiento.
Todo lo que no viene de la API de clima es SIMULADO.
"""
from __future__ import annotations
import itertools, math
import pandas as pd

# ---------------------------------------------------------------- camino (de arriba hacia abajo)
PUNTOS = [  # nombre, provincia, lat, lon, km acumulado
    ("Diamante · planta de arena", "Entre Ríos", -32.07, -60.64, 0),
    ("Rosario", "Santa Fe", -32.95, -60.66, 230),
    ("Venado Tuerto", "Santa Fe", -33.75, -61.97, 400),
    ("Rufino", "Santa Fe", -34.26, -62.71, 510),
    ("Santa Rosa", "La Pampa", -36.62, -64.29, 810),
    ("General Acha", "La Pampa", -37.38, -64.60, 915),
    ("Chelforó", "Río Negro", -39.08, -66.52, 1195),
    ("General Roca", "Río Negro", -39.03, -67.58, 1305),
    ("Neuquén", "Neuquén", -38.95, -68.06, 1355),
    ("Añelo · locación", "Neuquén", -38.35, -68.79, 1455),
]
RUTAS = ["RN 174 / A008", "RN 33", "RN 33", "RN 35", "RN 35", "RN 152", "RN 22", "RN 22", "RP 7"]
KM_TOTAL = PUNTOS[-1][4]
VEL = 62                         # km/h en marcha
DESCANSO_H = 6.5                 # descansos obligatorios del chofer en el viaje
VIAJE_BASE_H = KM_TOTAL / VEL + DESCANSO_H   # ~30 h
CAMION_T = 30
ETAPA_H, MTTO_H = 2.0, 0.25
NEED = {"100 Mesh": 130, "40/70": 180}
N_ETAPAS = 24
CLIMA_F = {"Normal": 1.0, "Adverso": 1.3, "Severo": 1.7}

# costos SIMULADOS (USD)
COSTO_NPT_H = 25_000            # costo para la operadora por hora de set parado
FLETE_ER = 2_400                # camión Entre Ríos -> locación
FLETE_LOCAL = 3_600             # camión de cantera local (arena más cara, viaje corto)
LOCAL_KM, LOCAL_MAX_H = 150, 4  # cantera local: distancia y camiones/h disponibles
DESVIO_KM = 190                 # ruta alternativa ante un corte


def programa(n=N_ETAPAS):
    pozos = "ABC"
    return pd.DataFrame([{"etapa": f"{pozos[i % 3]}-{i // 3 + 1}", "pozo": pozos[i % 3],
                          "inicio": i * (ETAPA_H + MTTO_H), **NEED} for i in range(n)])


def camiones(prog, stock_etapas=4):
    """Despachos programados: el pile arranca con 'stock_etapas' etapas cubiertas y los camiones de cada
    etapa siguiente llegan entre 4,5 h y 1 h antes de su inicio (justo a tiempo)."""
    out, n = [], 0
    for e in prog.itertuples():
        if e.Index < stock_etapas:
            continue
        for tipo in NEED:
            k = math.ceil(NEED[tipo] / CAMION_T)
            for j in range(k):
                llega = e.inicio - 4.5 + 3.5 * (j + 0.5) / k
                n += 1
                out.append({"id": f"C{n:03d}", "tipo": tipo, "t": CAMION_T, "sale": llega - VIAJE_BASE_H,
                            "origen": "Entre Ríos"})
    return out


def stock_inicial(prog, stock_etapas=4):
    return {t: float(prog.head(stock_etapas)[t].sum()) for t in NEED}


# ---------------------------------------------------------------- contingencias
def clima_tramos(clima_pts):
    """clima_pts: lista de estados por punto (Normal/Adverso/Severo). El tramo toma el peor de sus extremos."""
    orden = list(CLIMA_F)
    return [orden[max(orden.index(clima_pts[i]), orden.index(clima_pts[i + 1]))] for i in range(len(PUNTOS) - 1)]


def viaje(sale, ev, desvio=False):
    """Hora de llegada de un camión que sale de Entre Ríos en 'sale' (h, 0 = ahora). Recorre tramo a tramo
    aplicando clima, corte de ruta (espera la reapertura o toma el desvío) y paro (se detiene mientras dura)."""
    t = sale
    paro = ev.get("paro")                         # (inicio, fin)
    tramos = ev.get("clima_tramos") or ["Normal"] * (len(PUNTOS) - 1)
    corte = ev.get("corte")                       # (tramo_idx, inicio, fin)
    for i in range(len(PUNTOS) - 1):
        if paro and paro[0] <= t < paro[1]:
            t = paro[1]                           # detenido mientras dura el paro
        km = PUNTOS[i + 1][4] - PUNTOS[i][4]
        if corte and corte[0] == i and corte[1] <= t < corte[2]:
            if desvio:
                km += DESVIO_KM
            else:
                t = corte[2]                      # espera la reapertura
        dur = km / VEL * CLIMA_F[tramos[i]] + DESCANSO_H * km / KM_TOTAL
        if paro and t < paro[0] < t + dur:
            dur += paro[1] - paro[0]              # el paro lo agarra en este tramo
        t += dur
    return t


def posicion_km(c, ahora, ev):
    """Km recorridos por el camión a la hora 'ahora' (aprox. lineal entre salida y llegada)."""
    if c["origen"] != "Entre Ríos" or ahora <= c["sale"] or ahora >= c["llega"]:
        return None
    return KM_TOTAL * (ahora - c["sale"]) / (c["llega"] - c["sale"])


def simular(prog, stock0, cams, ev, extra=(), desvio=False):
    arr = []
    for c in list(cams) + list(extra):
        c = dict(c)
        if c["origen"] == "Entre Ríos":
            c["llega"] = viaje(c["sale"], ev, desvio)
        else:  # cantera local: el paro la frena solo si es de alcance total
            t = c["sale"]
            p = ev.get("paro")
            if p and ev.get("paro_local") and p[0] <= t < p[1]:
                t = p[1]
            c["llega"] = t + LOCAL_KM / VEL + 0.3
        arr.append(c)
    arr.sort(key=lambda c: c["llega"])
    stock, i, corr, reloj, filas = dict(stock0), 0, 0.0, -1e9, []
    for e in prog.itertuples():
        ini = max(e.inicio + corr, reloj)
        while i < len(arr) and arr[i]["llega"] <= ini:
            stock[arr[i]["tipo"]] += arr[i]["t"]; i += 1
        while any(stock[t] < NEED[t] for t in NEED) and i < len(arr):
            ini = max(ini, arr[i]["llega"])
            while i < len(arr) and arr[i]["llega"] <= ini:
                stock[arr[i]["tipo"]] += arr[i]["t"]; i += 1
        espera = ini - (e.inicio + corr)
        corr += espera
        for t in NEED:
            stock[t] -= NEED[t]
        reloj = ini + ETAPA_H + MTTO_H
        filas.append({"etapa": e.etapa, "pozo": e.pozo, "prog": e.inicio, "ini": ini, "fin": ini + ETAPA_H,
                      "npt": espera})
    df = pd.DataFrame(filas)
    npt = float(df.npt.sum())
    return {"etapas": df, "arr": arr, "npt": npt, "costo_npt": npt * COSTO_NPT_H}


# ---------------------------------------------------------------- soluciones
def soluciones(prog, stock0, cams, ev):
    """Evalúa palancas y sus combinaciones; devuelve alternativas ordenadas por costo total para la operadora."""
    base = simular(prog, stock0, cams, ev)
    falt = base["etapas"][base["etapas"].npt > 0.01]
    if falt.empty:
        return base, []
    # camiones que llegan tarde respecto de lo planificado = arena a reponer
    plan = {c["id"]: c["sale"] + VIAJE_BASE_H for c in cams}
    n_cam = max(4, math.ceil(1.1 * sum(1 for c in base["arr"] if c["llega"] > plan.get(c["id"], 1e9) + 0.5)))

    def ext_er(n):  # despacho anticipado: salen ya (carga 2 h)
        return [{"id": f"X{j + 1:02d}", "tipo": list(NEED)[j % 2], "t": CAMION_T, "sale": 2 + j * 0.2,
                 "origen": "Entre Ríos", "extra": True} for j in range(n)]

    def ext_local(n):
        return [{"id": f"L{j + 1:02d}", "tipo": list(NEED)[j % 2], "t": CAMION_T, "sale": 1 + j / LOCAL_MAX_H,
                 "origen": "Cantera local", "extra": True} for j in range(n)]

    pasos = sorted({n for n in (2, 4, 6, 9, 12, 16, 22, 30, 40, 55, 75, 100, 130) if n < n_cam} | {n_cam})
    opciones = {
        "Despacho anticipado desde Entre Ríos": [(ext_er(n), False, n * FLETE_ER, n) for n in pasos],
        "Arena de cantera local (150 km)": [(ext_local(n), False, n * FLETE_LOCAL, n) for n in pasos],
    }
    if ev.get("corte"):
        en_corte = sum(1 for c in cams if ev["corte"][1] - VIAJE_BASE_H <= c["sale"] <= ev["corte"][2])
        opciones["Desvío por ruta alternativa"] = [([], True, en_corte * DESVIO_KM / VEL * 90, 0)]
    alts = []
    nombres = list(opciones)
    for r in range(1, len(nombres) + 1):
        for combo in itertools.combinations(nombres, r):
            mejor = None
            for elec in itertools.product(*(opciones[nm] for nm in combo)):
                extra, desvio, costo, cant = [], False, 0.0, {}
                for nm, (x, d, c, n) in zip(combo, elec):
                    extra += x; desvio |= d; costo += c; cant[nm] = n
                sim = simular(prog, stock0, cams, ev, extra, desvio)
                a = {"nombre": " + ".join(combo), "palancas": combo, "cant": cant, "npt": sim["npt"],
                     "costo_log": costo, "costo_npt": sim["costo_npt"], "total": costo + sim["costo_npt"], "sim": sim}
                if mejor is None or a["total"] < mejor["total"]:
                    mejor = a
            alts.append(mejor)
    alts = [a for a in alts if a["total"] < base["costo_npt"] - 1]      # solo lo que conviene vs. no actuar
    alts.sort(key=lambda a: (a["total"], len(a["palancas"])))
    return base, alts


def combinaciones(prog, stock0, cams, ev_full):
    """NPT y costo para la operadora en cada combinación de las tres contingencias (con su parametrización actual)."""
    filas = []
    claves = [("Clima", "clima_tramos"), ("Rutas", "corte"), ("Paro", "paro")]
    for r in range(0, 4):
        for combo in itertools.combinations(claves, r):
            ev = {"paro_local": ev_full.get("paro_local")}
            for _, k in combo:
                ev[k] = ev_full.get(k)
            if any(ev.get(k) is None for _, k in combo):
                continue
            base, alts = soluciones(prog, stock0, cams, ev)
            b = alts[0] if alts else None
            filas.append({"Escenario": " + ".join(n for n, _ in combo) or "Sin contingencias",
                          "NPT sin acción (h)": round(base["npt"], 1), "Costo NPT operadora": base["costo_npt"],
                          "Mejor respuesta": b["nombre"] if b else "—",
                          "NPT con respuesta (h)": round(b["npt"], 1) if b else 0.0,
                          "Costo total con respuesta": b["total"] if b else 0.0})
    return pd.DataFrame(filas)


def usd(x):
    return "USD " + f"{x:,.0f}".replace(",", ".")
