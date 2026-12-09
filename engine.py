"""Motor determinista de SandOps (L07). Simulación de arena por etapa + evaluación de estrategias.

Cadena: planta de arena -> camiones -> sand pile (acopio a granel) -> pala + cinta -> fractura.
Regla: una etapa arranca solo si toda su arena (por malla) está en el pile.
Si la pala + cinta no llega al ritmo de la etapa, el bombeo se estira (NPT por alimentación).
Todos los datos y costos son SIMULADOS para la demo.
"""
from __future__ import annotations
import math
from pathlib import Path
import pandas as pd

DATA = Path(__file__).parent / "data"
T0 = pd.Timestamp("2026-12-10 06:00")
TIPOS = {"malla100": "malla100_t", "malla4070": "malla4070_t"}
NOMBRE = {"malla100": "100 Mesh", "malla4070": "40/70"}
CAMION_T = 30
DIST_BASE_KM = 110
VEL_KMH = 50
CLIMA = {  # factor viaje, factor pala
    "Bueno": (1.0, 1.0),
    "Lluvia / barro": (1.6, 0.85),
    "Nieve / corte parcial": (2.2, 0.8),
}
# Contingencias activables -> cómo modifican los parámetros
CONTINGENCIAS = {
    "Demora de convoy": "Convoy de 40/70 retenido 6 h en control de ruta",
    "Lluvia y barro": "Viaje 60% más lento y pala al 85%",
    "Corte de ruta": "Desvío de +90 km por ruta alternativa",
    "Falla de pala": "Pala mecánica al 50% (una unidad fuera de servicio)",
    "Congestión de descarga": "Solo 3 vuelcos por hora en el pile",
    "Más consumo de arena": "Rediseño: +15% de arena por etapa",
}
# Costos SIMULADOS (USD)
COSTO_HORA_SET = 18_000          # set de fractura parado
FLETE_BASE, FLETE_KM = 1_200, 6  # pedido extra por camión
COSTO_ADELANTO = 250             # reprogramar carga / horas extra
COSTO_REASIGNAR = 2_600          # camión de otro pad / acopio intermedio
COSTO_PRIORIDAD = 300            # coordinación con planta
POOL = {"malla4070": 6, "malla100": 4}   # camiones cargados disponibles en acopio intermedio
POOL_KM = 45


def hora(h: float) -> str:
    return (T0 + pd.Timedelta(hours=h)).strftime("%d/%m %H:%M")


def hhmm(h: float) -> str:
    return (T0 + pd.Timedelta(hours=h)).strftime("%H:%M")


def cargar(prog_file=None, cam_file=None, stock_file=None):
    prog = pd.read_csv(prog_file or DATA / "l07_programa_etapas.csv", parse_dates=["inicio_programado"])
    cam = pd.read_csv(cam_file or DATA / "l07_camiones.csv", parse_dates=["eta_original"])
    stock = pd.read_csv(stock_file or DATA / "l07_stock_inicial.csv")
    prog["inicio_h"] = (prog["inicio_programado"] - T0).dt.total_seconds() / 3600
    cam["eta_h"] = (cam["eta_original"] - T0).dt.total_seconds() / 3600
    cam = cam.reset_index(drop=True)
    return prog, cam, dict(zip(stock["tipo_arena"], stock["stock_t"]))


def parametros(activas: list[str], ahora=2.5, dist=DIST_BASE_KM, clima="Bueno", descarga_h=8, pala_th=220,
               carga_h=1.5, demora_h=6.0) -> dict:
    p = {"ahora": ahora, "dist": dist, "clima": clima, "demora": 0.0, "descarga_h": descarga_h,
         "pala_th": pala_th, "carga_h": carga_h, "consumo": 1.0, "activas": list(activas)}
    if "Demora de convoy" in activas:
        p["demora"] = demora_h
    if "Lluvia y barro" in activas:
        p["clima"] = "Lluvia / barro"
    if "Corte de ruta" in activas:
        p["dist"] = dist + 90
    if "Falla de pala" in activas:
        p["pala_th"] = pala_th * 0.5
    if "Congestión de descarga" in activas:
        p["descarga_h"] = 3
    if "Más consumo de arena" in activas:
        p["consumo"] = 1.15
    return p


def viaje_h(dist, clima):
    return dist / VEL_KMH * CLIMA[clima][0]


def lead_h(p):
    return p["carga_h"] + viaje_h(p["dist"], p["clima"])


def llegadas(cam, p, mods=None, estres=0.0):
    """Lista de camiones con hora de llegada efectiva. mods: {'extra', 'adelantar', 'retipo'}."""
    mods = mods or {}
    dv = viaje_h(p["dist"], p["clima"]) - viaje_h(DIST_BASE_KM, "Bueno")
    adel, ret = mods.get("adelantar", {}), mods.get("retipo", {})
    out = []
    for i, r in enumerate(cam.itertuples()):
        llega = r.eta_h
        if llega > p["ahora"]:
            llega += dv + (p["demora"] if r.demora_h > 0 else 0) + estres
        origen = "programado"
        if i in adel:
            llega, origen = min(llega, adel[i]), "adelantado"
        out.append({"id": r.camion, "idx": i, "tipo": ret.get(i, r.tipo_arena), "t": r.toneladas, "llega": llega,
                    "origen": origen, "demorado": bool(r.demora_h > 0 and p["demora"] > 0)})
    for x in mods.get("extra", []):
        out.append({**x, "llega": x["llega"] + estres})
    out.sort(key=lambda x: x["llega"])
    libre = 0.0
    desde = mods.get("descarga_desde")  # (hora, vuelcos/h) por segunda posición de vuelco
    for c in out:
        c["ini_desc"] = max(c["llega"], libre)
        rate = desde[1] if desde and c["ini_desc"] >= desde[0] else p["descarga_h"]
        c["disp"] = c["ini_desc"] + 1 / rate
        libre = c["disp"]
    return out


def simular(prog, cam, stock0, p, mods=None, estres=0.0):
    arr = llegadas(cam, p, mods, estres)
    pala0 = p["pala_th"] * CLIMA[p["clima"]][1]
    pdesde = (mods or {}).get("pala_desde")  # (hora, t/h) por pala de respaldo
    stock, i, reloj, corr = dict(stock0), 0, 0.0, 0.0
    serie, etapas = [(0.0, dict(stock))], []

    def absorber(t):
        nonlocal i
        while i < len(arr) and arr[i]["disp"] <= t:
            stock[arr[i]["tipo"]] += arr[i]["t"]
            serie.append((arr[i]["disp"], dict(stock)))
            i += 1

    for e in prog.itertuples():
        need = {k: getattr(e, c) * p["consumo"] for k, c in TIPOS.items()}
        inicio = max(e.inicio_h + corr, reloj)
        absorber(inicio)
        margen = {k: stock[k] - need[k] for k in TIPOS}
        while any(stock[k] < need[k] for k in TIPOS) and i < len(arr):
            inicio = max(inicio, arr[i]["disp"])
            absorber(inicio)
        espera = inicio - (e.inicio_h + corr)
        tot = sum(need.values())
        pala = pdesde[1] * CLIMA[p["clima"]][1] if pdesde and inicio >= pdesde[0] else pala0
        bombeo = max(e.bombeo_h, tot / pala)
        alim = bombeo - e.bombeo_h
        corr += espera + alim
        for k in TIPOS:
            stock[k] -= need[k]
        serie.append((inicio, dict(stock)))
        reloj = inicio + bombeo
        etapas.append({"etapa": e.etapa, "pozo": e.pozo, "prog_h": e.inicio_h, "real_h": inicio, "fin_h": reloj,
                       "espera_h": espera, "alim_h": alim, "need_100": need["malla100"], "need_4070": need["malla4070"],
                       "margen_100": margen["malla100"], "margen_4070": margen["malla4070"]})
    absorber(1e9)
    df = pd.DataFrame(etapas)
    return {"etapas": df, "serie": serie, "arr": arr, "npt": float(df.espera_h.sum() + df.alim_h.sum()),
            "npt_arena": float(df.espera_h.sum()), "npt_alim": float(df.alim_h.sum())}


# ----------------------------------------------------------------- lectura del estado
def primera_npt(sim, ahora):
    df = sim["etapas"]
    f = df[(df.real_h >= ahora - 0.01) & ((df.espera_h > 0.01) | (df.alim_h > 0.01))]
    return None if f.empty else f.iloc[0]


def stock_en(sim, t):
    s = sim["serie"][0][1]
    for tt, v in sim["serie"]:
        if tt <= t:
            s = v
        else:
            break
    return s


def inventario(sim, prog, p):
    """Por malla: disponible, comprometido (próx. 12 h), en tránsito, autonomía y hora de agotamiento."""
    now = p["ahora"]
    disp = stock_en(sim, now)
    via = viaje_h(p["dist"], p["clima"])
    out = {}
    df = sim["etapas"]
    for k, col in (("malla100", "need_100"), ("malla4070", "need_4070")):
        trans = sum(c["t"] for c in sim["arr"] if c["tipo"] == k and now < c["llega"] <= now + via)
        prox = df[(df.real_h >= now) & (df.real_h <= now + 12)]
        comp = float(prox[col].sum())
        # autonomía: horas que cubre el pile + lo que ya está en ruta, sin nuevos despachos
        s, aut = disp[k] + trans, None
        for e in df[df.real_h >= now].itertuples():
            if s < getattr(e, col):
                aut = e.real_h - now
                break
            s -= getattr(e, col)
        aut = aut if aut is not None else df.fin_h.max() - now
        out[k] = {"disponible": disp[k], "comprometido": comp, "transito": trans, "autonomia_h": max(0.0, aut),
                  "agota": now + max(0.0, aut)}
    return out


# ----------------------------------------------------------------- estrategias
def flete(p):
    return FLETE_BASE + FLETE_KM * p["dist"]


def _faltante(sim, now, vistas):
    df = sim["etapas"]
    f = df[(df.real_h >= now - 0.01) & (df.espera_h > 0.01) & ~df.etapa.isin(vistas)]
    if f.empty:
        return None
    e = f.iloc[0]
    k = "malla100" if e.margen_100 < e.margen_4070 else "malla4070"
    falta = max(CAMION_T, -min(e.margen_100, e.margen_4070))
    return e, k, falta, math.ceil(falta / CAMION_T) + 1


def _iterar(prog, cam, stock0, p, paso, mods=None):
    """Aplica 'paso' sobre cada etapa con faltante hasta limpiar el programa o agotar la estrategia."""
    mods = {"extra": [], "adelantar": {}, "retipo": {}, **(mods or {})}
    mods = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in mods.items()}
    cur, acc, costo, vistas = simular(prog, cam, stock0, p, mods), [], 0.0, set()
    for _ in range(14):
        r = _faltante(cur, p["ahora"], vistas)
        if r is None:
            break
        e, k, falta, n = r
        vistas.add(e.etapa)
        trial = {kk: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for kk, v in mods.items()}
        res = paso(trial, e, k, falta, n, cur)
        if not res:
            continue
        texto, c = res
        sim2 = simular(prog, cam, stock0, p, trial)
        if sim2["npt"] < cur["npt"] - 0.01:
            mods, cur = trial, sim2
            acc.append(texto)
            costo += c
    return mods, cur, acc, costo


def est_pedir(prog, cam, stock0, p, mods=None):
    L = lead_h(p)

    def paso(m, e, k, falta, n, cur):
        llegar = e.prog_h - 0.5
        t0 = max(p["ahora"] + L, llegar - 2.5)
        for j in range(n):
            m["extra"].append({"id": f"X{len(m['extra']) + 1:02d}", "tipo": k, "t": CAMION_T, "llega": t0 + j * 0.3,
                               "origen": "extra", "demorado": False})
        tarde = p["ahora"] + L > llegar
        return (f"Pedir {n} camiones de {NOMBRE[k]} a planta {'YA' if tarde else 'antes de ' + hhmm(llegar - L)} "
                f"para {e.etapa}", n * flete(p))
    return _iterar(prog, cam, stock0, p, paso, mods)


def est_adelantar(prog, cam, stock0, p, mods=None):
    L = lead_h(p)

    def paso(m, e, k, falta, n, cur):
        llegar = e.prog_h - 0.5
        usados = set(m["adelantar"])
        cands = [c for c in cur["arr"] if c["origen"] == "programado" and c["tipo"] == k and not c["demorado"]
                 and c["idx"] not in usados and c["llega"] - viaje_h(p["dist"], p["clima"]) - p["carga_h"] > p["ahora"]
                 and c["llega"] > e.prog_h + 3][:n]
        if not cands:
            return None
        t0 = max(p["ahora"] + L, llegar - 1.5)
        for j, c in enumerate(cands):
            m["adelantar"][c["idx"]] = t0 + j * 0.3
        return (f"Adelantar {len(cands)} cargas de {NOMBRE[k]} ({', '.join(c['id'] for c in cands[:4])}"
                f"{'…' if len(cands) > 4 else ''}) para {e.etapa}", len(cands) * COSTO_ADELANTO)
    return _iterar(prog, cam, stock0, p, paso, mods)


def est_reasignar(prog, cam, stock0, p, mods=None):
    pool = dict(POOL)
    via = viaje_h(POOL_KM, p["clima"])

    def paso(m, e, k, falta, n, cur):
        usar = min(n, pool[k])
        if usar <= 0:
            return None
        pool[k] -= usar
        t0 = p["ahora"] + 0.3 + via
        for j in range(usar):
            m["extra"].append({"id": f"R{len(m['extra']) + 1:02d}", "tipo": k, "t": CAMION_T, "llega": t0 + j * 0.25,
                               "origen": "reasignado", "demorado": False})
        return (f"Reasignar {usar} camiones cargados de {NOMBRE[k]} desde acopio intermedio ({POOL_KM} km) "
                f"para {e.etapa}", usar * COSTO_REASIGNAR)
    return _iterar(prog, cam, stock0, p, paso, mods)


def est_prioridad(prog, cam, stock0, p, mods=None):
    L = lead_h(p)

    def paso(m, e, k, falta, n, cur):
        otra = "malla100" if k == "malla4070" else "malla4070"
        cands = [c for c in cur["arr"] if c["origen"] == "programado" and c["tipo"] == otra and not c["demorado"]
                 and c["idx"] not in m["retipo"] and c["llega"] >= p["ahora"] + L][:n]
        if not cands:
            return None
        for c in cands:
            m["retipo"][c["idx"]] = k
        return (f"Priorizar {NOMBRE[k]} en planta: los próximos {len(cands)} despachos de {NOMBRE[otra]} "
                f"salen con {NOMBRE[k]} ({e.etapa})", COSTO_PRIORIDAD)
    return _iterar(prog, cam, stock0, p, paso, mods)


COSTO_PALA_RESPALDO = 4_500
COSTO_POSICION_VUELCO = 2_000


def recursos_locacion(p):
    """Acciones sobre la propia locación cuando el cuello de botella no es la arena en ruta."""
    mods, acc, costo = {"extra": [], "adelantar": {}, "retipo": {}}, [], 0.0
    if "Falla de pala" in p["activas"]:
        mods["pala_desde"] = (p["ahora"] + 4, p["pala_th"] * 2)
        acc.append(f"Movilizar pala de respaldo: operativa a las {hhmm(p['ahora'] + 4)}")
        costo += COSTO_PALA_RESPALDO
    if "Congestión de descarga" in p["activas"]:
        mods["descarga_desde"] = (p["ahora"] + 1, 7)
        acc.append(f"Habilitar segunda posición de vuelco en el pile a las {hhmm(p['ahora'] + 1)}")
        costo += COSTO_POSICION_VUELCO
    return mods, acc, costo


def evaluar(prog, cam, stock0, p, base, nombre, mods, cur, acc, costo):
    npt_ev = max(0.0, base["npt"] - cur["npt"])
    estres = simular(prog, cam, stock0, p, mods, estres=2.0)
    df = cur["etapas"]
    fut = df[df.real_h >= p["ahora"]]
    mmin = float(min(fut.margen_100.min(), fut.margen_4070.min())) if len(fut) else 0.0
    # restricciones operativas
    restr = []
    llegadas_h = pd.Series([c["llega"] for c in cur["arr"] if c["llega"] > p["ahora"]]).floordiv(1).value_counts()
    if len(llegadas_h) and llegadas_h.max() > p["descarga_h"]:
        restr.append(f"Picos de {int(llegadas_h.max())} camiones/h contra {p['descarga_h']} vuelcos/h")
    n_extra = sum(1 for x in mods.get("extra", []) if x["origen"] == "extra")
    if n_extra > 12:
        restr.append("Supera la capacidad de carga extra de planta (12 camiones)")
    if cur["npt_alim"] > 0.01:
        restr.append(f"Pala + cinta limita: {cur['npt_alim']:.1f} h por alimentación")
    if cur["npt"] > 0.5 or estres["npt"] > 3:
        riesgo = "Alto"
    elif estres["npt"] > 0.5 or mmin < 20 or restr:
        riesgo = "Medio"
    else:
        riesgo = "Bajo"
    ahorro = npt_ev * COSTO_HORA_SET - costo
    puntaje = ahorro - {"Bajo": 0, "Medio": 8_000, "Alto": 25_000}[riesgo]
    return {"nombre": nombre, "acciones": acc, "costo": costo, "npt": cur["npt"], "npt_evitado": npt_ev,
            "npt_estres": estres["npt"], "riesgo": riesgo, "restricciones": restr, "ahorro": ahorro,
            "puntaje": puntaje, "mods": mods, "sim": cur}


def comparar(prog, cam, stock0, p):
    base = simular(prog, cam, stock0, p)
    alts = []
    for nombre, f in (("Pedir camiones extra", est_pedir), ("Adelantar cargas programadas", est_adelantar),
                      ("Reasignar camiones disponibles", est_reasignar), ("Prioridad a la malla crítica", est_prioridad)):
        mods, cur, acc, costo = f(prog, cam, stock0, p)
        alts.append(evaluar(prog, cam, stock0, p, base, nombre, mods, cur, acc, costo))
    # combinadas: una estrategia barata primero y el remanente con pedido extra
    for nombre, f in (("Combinada: prioridad + pedido extra", est_prioridad),
                      ("Combinada: reasignar + adelantar", est_reasignar)):
        mods, cur, acc, costo = f(prog, cam, stock0, p)
        g = est_pedir if "pedido" in nombre else est_adelantar
        mods2, cur2, acc2, costo2 = g(prog, cam, stock0, p, mods)
        alts.append(evaluar(prog, cam, stock0, p, base, nombre, mods2, cur2, acc + acc2, costo + costo2))
    rm, racc, rc = recursos_locacion(p)
    if racc:
        cur = simular(prog, cam, stock0, p, rm)
        alts.append(evaluar(prog, cam, stock0, p, base, "Recursos en locación", rm, cur, racc, rc))
        mods2, cur2, acc2, c2 = est_adelantar(prog, cam, stock0, p, rm)
        mods3, cur3, acc3, c3 = est_pedir(prog, cam, stock0, p, mods2)
        alts.append(evaluar(prog, cam, stock0, p, base, "Combinada: locación + adelantar + pedido", mods3, cur3,
                            racc + acc2 + acc3, rc + c2 + c3))
    alts = [a for a in alts if a["acciones"]] or alts[:1]
    alts.sort(key=lambda a: (-a["puntaje"], a["costo"], len(a["acciones"])))
    vistos, unicos = set(), []
    for a in alts:  # una combinada que da lo mismo que una simple no suma
        k = (round(a["npt"], 2), round(a["costo"]))
        if k not in vistos:
            vistos.add(k)
            unicos.append(a)
    return base, unicos


def usd(x):
    return "USD " + f"{x:,.0f}".replace(",", ".")


def explicar(best, alts, base):
    if not best["acciones"]:
        return "No hay faltantes proyectados: no hace falta actuar."
    txt = (f"Evita {best['npt_evitado']:.1f} h de NPT con un costo logístico de {usd(best['costo'])} "
           f"y riesgo {best['riesgo'].lower()} (con 2 h extra de demora quedarían {best['npt_estres']:.1f} h).")
    otras = [a for a in alts if a is not best]
    if otras:
        o = otras[0]
        txt += (f" La siguiente opción, «{o['nombre']}», evita {o['npt_evitado']:.1f} h a {usd(o['costo'])} "
                f"con riesgo {o['riesgo'].lower()}.")
    return txt
