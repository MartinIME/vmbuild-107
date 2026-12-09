"""Motor de última milla de SandOps: planta de arena -> pad, con NPT y costo para la operadora.

Planta principal: planta de arenas YPF/AESA en Añelo. Contingencia: planta de Allen (Río Negro).
Contingencias: clima (lluvia que corta el ripio / viento fuerte), rutas (cortes) y paro de transporte.
Programa: zipper de 3 pozos, etapas de 2 h + 15 min de mantenimiento.
Distancias aproximadas; operación, camiones y costos SIMULADOS.
"""
from __future__ import annotations
import itertools, math
import pandas as pd

# ---------------------------------------------------------------- red de caminos
# tramo: (nombre corto, descripción, km, km/h)
TRAMOS = {
    "S1": ("Acceso planta / Añelo", "Planta YPF-AESA → RP 7 (zona urbana Añelo)", 4, 30),
    "S2": ("RP 7", "RP 7 Añelo → rotonda RP 17", 10, 60),
    "S3": ("RP 17", "RP 17 hacia el norte → desvío a yacimiento", 18, 60),
    "S4": ("Ripio de yacimiento", "Camino interno de ripio → locación", 14, 35),
    "ALT": ("Picada alternativa", "Picada petrolera de ripio (evita RP 7 y RP 17)", 30, 35),
    "A1": ("RN 22", "Planta Allen → Cipolletti", 22, 60),
    "A2": ("RP 7 sur", "Cipolletti → Centenario", 23, 50),
    "A3": ("RP 7", "Centenario → Añelo", 85, 70),
}
CAMINO = {
    "principal": ["S1", "S2", "S3", "S4"],
    "picada": ["S1", "ALT", "S4"],
    "allen": ["A1", "A2", "A3", "S2", "S3", "S4"],
}
NODOS_PRINCIPAL = [("Planta de arenas YPF-AESA", "Añelo", 0), ("RP 7 · Añelo", "salida urbana", 4),
                   ("Rotonda RP 7 / RP 17", "", 14), ("Desvío a yacimiento", "RP 17", 32), ("Locación · Pad VM-Norte", "sand pile", 46)]
NODOS_ALLEN = [("Planta de arena Allen", "Río Negro · contingencia", 0), ("Cipolletti", "RN 22", 22),
               ("Centenario", "RP 7", 45), ("Añelo", "se une a RP 7", 130)]
PUNTOS_CLIMA = [("Planta Añelo", -38.35, -68.79), ("Locación (pad)", -38.20, -68.70), ("Allen", -38.98, -67.83),
                ("Centenario", -38.83, -68.13)]

CARGA_H = 0.3
CAMION_T = 30
ETAPA_H, MTTO_H = 2.0, 0.25
TON_ETAPA = 260                  # 100 Mesh + 40/70
N_ETAPAS = 24
STOCK_ETAPAS = 4                 # pile inicial: 4 etapas (~9 h de bombeo)
PILE_MAX_T = 2_600               # capacidad del acopio en locación
VUELCOS_H = 8                    # camiones/h que se descargan en el pile
DESPACHO_EXTRA_H = 6             # camiones/h extra que puede despachar la planta principal
ALLEN_H = 4                      # camiones/h disponibles en Allen

# costos SIMULADOS (USD)
BUNDLE_DIA = 150_000             # wireline + tapones + fractura parados
OTROS_PCT = 0.30                 # otros servicios 24/7 en locación, como % del bundle
OTROS_DETALLE = ["Transferencia y almacenaje de agua", "Flowback / well testing en standby", "Seguridad, HSE y ambulancia",
                 "Generación, iluminación y comunicaciones", "Grúa, autoelevador y manipuleo", "Campamento y catering"]
COSTO_ADELANTO = 350             # por camión extra desde Añelo (horas extra de planta y choferes)
COSTO_ALLEN = 1_900              # por camión desde Allen (flete más largo + arena de otro proveedor)
COSTO_PICADA = 180               # por camión desviado por ripio (desgaste, tiempo)


def costo_h(bundle_dia=BUNDLE_DIA, otros_pct=OTROS_PCT):
    return bundle_dia / 24 * (1 + otros_pct)


def programa():
    return pd.DataFrame([{"etapa": f"{'ABC'[i % 3]}-{i // 3 + 1}", "pozo": "ABC"[i % 3],
                          "inicio": i * (ETAPA_H + MTTO_H)} for i in range(N_ETAPAS)])


def viaje_base(camino="principal"):
    return CARGA_H + sum(TRAMOS[s][2] / TRAMOS[s][3] for s in CAMINO[camino])


def camiones(prog):
    """Despacho programado justo a tiempo desde Añelo: los 9 camiones de cada etapa llegan entre 4 h y 1 h antes."""
    out, n, k = [], 0, math.ceil(TON_ETAPA / CAMION_T)
    vb = viaje_base()
    for e in prog.itertuples():
        if e.Index < STOCK_ETAPAS:
            continue
        for j in range(k):
            n += 1
            llega = e.inicio - 4 + 3 * (j + 0.5) / k
            out.append({"id": f"C{n:03d}", "sale": llega - vb, "planta": "principal"})
    return out


# ---------------------------------------------------------------- contingencias
def ventanas(ev):
    """Traduce las contingencias a: tramos cerrados (ventanas), lentitud y paro."""
    cerr, lento, vuelco = [], [], []
    c = ev.get("clima")
    if c and c["tipo"] == "lluvia":            # el ripio queda intransitable
        cerr += [("S4", c["ini"], c["fin"]), ("ALT", c["ini"], c["fin"])]
    if c and c["tipo"] == "viento":            # circulación restringida y descarga limitada por voladura
        lento.append((c["ini"], c["fin"], 2.0))
        vuelco.append((c["ini"], c["fin"], 2))
    r = ev.get("corte")
    if r:
        cerr.append((r["tramo"], r["ini"], r["fin"]))
    return cerr, lento, vuelco, ev.get("paro")


def recorrer(sale, camino, ev, picada=False):
    """Devuelve (hora de llegada, si tomó la picada)."""
    cerr, lento, _, paro = ventanas(ev)
    t = sale + CARGA_H
    tramos, desvio = list(CAMINO[camino]), False
    if picada and camino == "principal":
        bloq = any(s in ("S2", "S3") and a <= t + 0.5 < b for s, a, b in cerr)
        alt_ok = not any(s == "ALT" and a <= t + 0.5 < b for s, a, b in cerr)
        if bloq and alt_ok:
            tramos, desvio = list(CAMINO["picada"]), True
    for s in tramos:
        if paro and paro[0] <= t < paro[1]:
            t = paro[1]
        for ss, a, b in cerr:
            if ss == s and a <= t < b:
                t = b                                  # espera la reapertura
        f = max([x for a, b, x in lento if a <= t < b], default=1.0)
        dur = TRAMOS[s][2] / TRAMOS[s][3] * f
        if paro and t < paro[0] < t + dur:
            dur += paro[1] - paro[0]
        t += dur
    return t, desvio


def simular(prog, cams, ev, extra=(), picada=False, stock_etapas=STOCK_ETAPAS):
    _, _, vuelco, paro = ventanas(ev)
    arr = []
    for c in list(cams) + list(extra):
        c = dict(c)
        sale = c["sale"]
        if paro and paro[0] <= sale < paro[1]:
            sale = paro[1]
        c["llega"], c["picada"] = recorrer(sale, c["planta"], ev, picada)
        arr.append(c)
    arr.sort(key=lambda c: c["llega"])
    libre = -1e9
    for c in arr:                                  # cola de vuelco en el pile
        c["ini"] = max(c["llega"], libre)
        rate = min([x for a, b, x in vuelco if a <= c["ini"] < b], default=VUELCOS_H)
        c["disp"] = c["ini"] + 1 / rate
        libre = c["disp"]
    stock = TON_ETAPA * stock_etapas
    i, corr, reloj, filas = 0, 0.0, -1e9, []
    for e in prog.itertuples():
        ini = max(e.inicio + corr, reloj)
        while i < len(arr) and arr[i]["disp"] <= ini:
            stock += arr[i].get("t", CAMION_T); i += 1
        while stock < TON_ETAPA and i < len(arr):
            ini = max(ini, arr[i]["disp"])
            while i < len(arr) and arr[i]["disp"] <= ini:
                stock += arr[i].get("t", CAMION_T); i += 1
        npt = ini - (e.inicio + corr)
        corr += npt
        stock -= TON_ETAPA
        reloj = ini + ETAPA_H + MTTO_H
        filas.append({"etapa": e.etapa, "pozo": e.pozo, "prog": e.inicio, "ini": ini, "fin": ini + ETAPA_H, "npt": npt})
    df = pd.DataFrame(filas)
    return {"etapas": df, "arr": arr, "npt": float(df.npt.sum())}


# ---------------------------------------------------------------- respuestas
def _extra(planta, n, desde, ritmo):
    return [{"id": f"{'X' if planta == 'principal' else 'L'}{j + 1:02d}", "sale": desde + j / ritmo, "planta": planta,
             "extra": True} for j in range(n)]


def respuestas(prog, cams, ev, ch):
    """Evalúa: despacho anticipado (Añelo), planta de contingencia (Allen), picada alternativa y combinaciones."""
    base = simular(prog, cams, ev)
    base["costo"] = base["npt"] * ch
    if base["npt"] < 0.05:
        return base, []
    n_max = int(PILE_MAX_T / CAMION_T)
    grilla = [n for n in (3, 6, 9, 12, 18, 27, 36, 45, 54, 72) if n <= n_max]
    ops = {"Despacho anticipado desde Añelo": [("adel", n) for n in grilla],
           "Planta de contingencia Allen": [("allen", n) for n in grilla]}
    cerr, *_ = ventanas(ev)
    if any(s in ("S2", "S3") for s, *_ in cerr):
        ops["Desvío por picada alternativa"] = [("picada", 0)]
    alts = []
    for r in range(1, len(ops) + 1):
        for combo in itertools.combinations(ops, r):
            mejor = None
            for elec in itertools.product(*(ops[k] for k in combo)):
                extra, pic, costo, cant = [], False, 0.0, {}
                for k, (tipo, n) in zip(combo, elec):
                    if tipo == "adel":
                        extra += _extra("principal", n, 0.25, DESPACHO_EXTRA_H); costo += n * COSTO_ADELANTO
                    elif tipo == "allen":
                        extra += _extra("allen", n, 0.5, ALLEN_H); costo += n * COSTO_ALLEN
                    else:
                        pic = True
                    cant[k] = n
                sim = simular(prog, cams, ev, extra, pic)
                if pic:
                    costo += COSTO_PICADA * sum(1 for c in sim["arr"] if c.get("picada"))
                tot = costo + sim["npt"] * ch
                a = {"nombre": " + ".join(combo), "cant": cant, "npt": sim["npt"], "costo_log": costo, "extra": extra, "pic": pic,
                     "costo_npt": sim["npt"] * ch, "total": tot, "sim": sim}
                if mejor is None or tot < mejor["total"] - 1:
                    mejor = a
            alts.append(mejor)
    alts = [a for a in alts if a["total"] < base["costo"] - 1]
    alts.sort(key=lambda a: (a["total"], len(a["cant"])))
    return base, alts


TIPICO = {  # casos típicos para completar la matriz cuando una contingencia está apagada
    "clima": {"tipo": "lluvia", "ini": 2.0, "fin": 12.0},
    "corte": {"tramo": "S3", "ini": 1.0, "fin": 9.0},
    "paro": (4.0, 28.0),
}


def matriz(prog, cams, ev, ch):
    filas = []
    for r in range(1, 4):
        for combo in itertools.combinations(["clima", "corte", "paro"], r):
            e = {k: (ev.get(k) or TIPICO[k]) for k in combo}
            base, alts = respuestas(prog, cams, e, ch)
            b = alts[0] if alts else None
            nombre = " + ".join({"clima": "Clima", "corte": "Rutas", "paro": "Paro"}[k] for k in combo)
            filas.append({"escenario": nombre, "claves": combo, "npt": base["npt"], "costo": base["costo"],
                          "npt_resp": b["npt"] if b else base["npt"], "total_resp": b["total"] if b else base["costo"],
                          "resp": b["nombre"] if b else "—", "usa_tipico": [k for k in combo if not ev.get(k)]})
    return filas


def anticipar(ev, horas):
    """Mismo evento, pero detectado 'horas' antes (el evento queda más lejos en el tiempo)."""
    e = {}
    for k, v in ev.items():
        if k == "paro":
            e[k] = (v[0] + horas, v[1] + horas)
        elif isinstance(v, dict):
            e[k] = {**v, "ini": v["ini"] + horas, "fin": v["fin"] + horas}
    return e


def usd(x):
    return "USD " + f"{x:,.0f}".replace(",", ".")


# ---------------------------------------------------------------- entradas (OpenWells, lecciones, workflow)
def leer_entradas(plan=None, hist=None, lecc=None, wf=None):
    from pathlib import Path
    d = Path(__file__).parent / "data"
    return (pd.read_csv(plan or d / "openwells_plan_pad.csv"), pd.read_csv(hist or d / "openwells_historico.csv"),
            pd.read_csv(lecc or d / "lecciones_aprendidas.csv"), pd.read_csv(wf or d / "workflow_riesgos.csv"))


def programa_plan(plan):
    return pd.DataFrame({"etapa": plan.etapa, "pozo": plan.pozo, "inicio": plan.inicio_plan_h.astype(float)})


def evento(row):
    ini, fin = float(row.inicio_h), float(row.inicio_h + row.duracion_h)
    if row.tipo in ("lluvia", "viento"):
        return {"clima": {"tipo": row.tipo, "ini": ini, "fin": fin}}
    if row.tipo == "corte":
        return {"corte": {"tramo": row.tramo, "ini": ini, "fin": fin}}
    return {"paro": (ini, fin)}


def peores(prog, cams, wf, ch):
    """Peor condición de cada contingencia según el workflow de riesgos."""
    out = {}
    for cont in ("Clima", "Rutas", "Paro"):
        cand = []
        for r in wf[wf.contingencia == cont].itertuples():
            e = evento(r)
            base, alts = respuestas(prog, cams, e, ch)
            cand.append((base["npt"], r, e, base, alts))
        if not cand:
            continue
        npt, r, e, base, alts = max(cand, key=lambda x: x[0])
        b = alts[0] if alts else None
        out[cont] = {"fila": r._asdict(), "ev": e, "npt": npt, "perdida": base["costo"],
                     "npt_resp": b["npt"] if b else npt, "ganado": (base["costo"] - b["total"]) if b else 0.0,
                     "resp": b["nombre"] if b else "—"}
    return out


def combinar(evs):
    e = {}
    for x in evs:
        e.update(x)
    return e


COSTO_STANDBY_ALLEN = 15_000      # contrato marco de planta de contingencia en standby (por pad)


def propuestas(prog, cams, W, ch):
    """Tres respuestas al peor escenario combinado: conservadora, normal y optimista."""
    base, alts = respuestas(prog, cams, W, ch)
    pic_ok = bool(W.get("corte") and W["corte"]["tramo"] in ("S2", "S3"))
    # optimista: monitoreo y reacción mínima (solo desvío si hay corte en RP 7/RP 17)
    so = simular(prog, cams, W, picada=pic_ok)
    co = COSTO_PICADA * sum(1 for c in so["arr"] if c.get("picada"))
    opt = {"nombre": "Optimista", "lema": "Monitorear y reaccionar", "npt": so["npt"], "costo_log": co, "sim": so,
           "acciones": ["Seguir el workflow de riesgos y reaccionar cuando el evento ocurre"] +
                       (["Desviar por la picada alternativa si se corta RP 7 / RP 17"] if pic_ok else []) +
                       ["Absorber el NPT dentro del margen contractual"]}
    # normal: la mejor respuesta del motor
    b = alts[0] if alts else None
    if b:
        acc = []
        for k, n in b["cant"].items():
            acc.append(f"Despacho anticipado de {n} camiones desde Añelo" if k.startswith("Despacho") else
                       f"Activar planta Allen: {n} camiones" if k.startswith("Planta") else "Desvío por picada alternativa")
        nor = {"nombre": "Normal", "lema": "Respuesta optimizada", "npt": b["npt"], "costo_log": b["costo_log"], "sim": b["sim"],
               "acciones": acc}
        extra, pic = b["extra"], b["pic"]
    else:
        nor = {**opt, "nombre": "Normal", "lema": "Respuesta optimizada"}
        extra, pic = [], pic_ok
    # conservadora: blindar el pad -> 8 etapas de pile + Allen en standby + la respuesta normal
    allen_sb = _extra("allen", 12, 0.5, ALLEN_H)
    sc = simular(prog, cams, W, list(extra) + allen_sb, pic, stock_etapas=8)
    cc = nor["costo_log"] + 4 * math.ceil(TON_ETAPA / CAMION_T) * COSTO_ADELANTO + COSTO_STANDBY_ALLEN + 12 * COSTO_ALLEN
    con = {"nombre": "Conservadora", "lema": "Blindar el pad", "npt": sc["npt"], "costo_log": cc, "sim": sc,
           "acciones": ["Llevar el pile a 8 etapas de autonomía (+1.040 t)", "Planta Allen en standby con 12 camiones",
                        *nor["acciones"][:2]]}
    for p in (con, nor, opt):
        p["costo_npt"] = p["npt"] * ch
        p["total"] = p["costo_npt"] + p["costo_log"]
        p["ahorro"] = base["costo"] - p["total"]
        p["etapas_afectadas"] = int((p["sim"]["etapas"].npt > 0.01).sum())
        p["fin_h"] = float(p["sim"]["etapas"].fin.max())
    return base, [con, nor, opt]


def riesgo_esperado(prog, cams, wf, ch):
    """Suma de probabilidad x costo de NPT de cada alerta del workflow (sin actuar)."""
    filas = []
    for r in wf.itertuples():
        b = simular(prog, cams, evento(r))
        filas.append({"contingencia": r.contingencia, "prob": float(r.probabilidad), "npt": b["npt"],
                      "esperado": float(r.probabilidad) * b["npt"] * ch})
    return pd.DataFrame(filas)
