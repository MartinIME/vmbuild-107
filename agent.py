"""Agente de inteligencia logística: interpreta mensajes y responde SOLO con datos del motor (tool use)."""
from __future__ import annotations
import json, re
import engine as E

MODELO = "claude-sonnet-5-5"
SYSTEM = (
    "Sos el agente de inteligencia logística de SandOps, para un set de fractura en Vaca Muerta. "
    "La arena va de planta a locación en camiones de 30 t, se acopia a granel (sand pile) y una pala mecánica "
    "la carga a una cinta que alimenta los equipos. Una etapa arranca solo si toda su arena está en el pile. "
    "REGLAS: nunca inventes datos ni hagas cálculos operativos por tu cuenta; usá siempre las herramientas, "
    "que corren el simulador determinista. Si un mensaje de despacho describe un evento, activá la contingencia "
    "que corresponda. Respondé corto (máx. 6 líneas), en español rioplatense, con números de las herramientas, "
    "y aclarando que los datos son simulados cuando des cifras de costo."
)
TOOLS = [
    {"name": "estado_operacion", "description": "Estado actual: contingencias activas, NPT proyectado, próxima etapa comprometida, inventario y autonomía por malla.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "comparar_estrategias", "description": "Corre el motor de decisiones con las contingencias indicadas (o las activas) y devuelve las alternativas ordenadas con NPT, costo, riesgo y acciones.",
     "input_schema": {"type": "object", "properties": {"contingencias": {"type": "array", "items": {"type": "string", "enum": list(E.CONTINGENCIAS)}}}}},
    {"name": "activar_contingencias", "description": "Activa en la plataforma las contingencias detectadas en un mensaje de despacho o pedidas por el usuario (reemplaza las activas).",
     "input_schema": {"type": "object", "properties": {"contingencias": {"type": "array", "items": {"type": "string", "enum": list(E.CONTINGENCIAS)}}},
                      "required": ["contingencias"]}},
]


def resumen_alts(alts, n=4):
    return [{"estrategia": a["nombre"], "npt_h": round(a["npt"], 1), "npt_evitado_h": round(a["npt_evitado"], 1),
             "costo_usd": round(a["costo"]), "riesgo": a["riesgo"], "acciones": a["acciones"][:4],
             "restricciones": a["restricciones"]} for a in alts[:n]]


def ejecutar(nombre, args, ctx):
    """ctx: prog, cam, stock0, params(fn activas->p), activas, estado(dict)."""
    if nombre == "estado_operacion":
        return ctx["estado"]
    if nombre == "comparar_estrategias":
        act = args.get("contingencias") or ctx["activas"]
        p = ctx["params"](act)
        base, alts = E.comparar(ctx["prog"], ctx["cam"], ctx["stock0"], p)
        e = E.primera_npt(base, p["ahora"])
        return {"contingencias": act, "npt_sin_accion_h": round(base["npt"], 1),
                "primera_etapa_con_npt": None if e is None else e.etapa, "alternativas": resumen_alts(alts)}
    if nombre == "activar_contingencias":
        ok = [c for c in args.get("contingencias", []) if c in E.CONTINGENCIAS]
        ctx["pendiente"] = ok
        return {"activadas": ok}
    return {"error": "herramienta desconocida"}


def correr(cliente, historial, ctx, max_iter=6):
    """historial: lista de mensajes {role, content}. Devuelve (texto, herramientas_usadas)."""
    msgs = list(historial)
    usadas = []
    for _ in range(max_iter):
        r = cliente.messages.create(model=MODELO, max_tokens=700, system=SYSTEM, tools=TOOLS, messages=msgs)
        if r.stop_reason != "tool_use":
            return "".join(b.text for b in r.content if b.type == "text").strip(), usadas
        msgs.append({"role": "assistant", "content": r.content})
        res = []
        for b in r.content:
            if b.type == "tool_use":
                usadas.append(b.name)
                out = ejecutar(b.name, b.input or {}, ctx)
                res.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, ensure_ascii=False)})
        msgs.append({"role": "user", "content": res})
    return "No pude cerrar la consulta en pocas iteraciones; probá reformularla.", usadas


# ------------------------------------------------------------ sin clave: intérprete simple
PATRONES = {
    "Demora de convoy": r"demor|retenid|parad|atras",
    "Lluvia y barro": r"lluv|llueve|barro",
    "Corte de ruta": r"corte|cortad|desv[ií]o|piquete",
    "Falla de pala": r"pala",
    "Congestión de descarga": r"congesti|cola|vuelco",
    "Más consumo de arena": r"consumo|redise|m[aá]s arena",
}


def interpretar_simple(texto):
    t = texto.lower()
    return [c for c, pat in PATRONES.items() if re.search(pat, t)]
