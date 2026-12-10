"""Conversación con todo lo que muestra la página: tiempos, fallas que se repiten, confiabilidad e incidentes.

Se responde con reglas locales: cada pregunta va al tema que nombra y, si no nombra ninguno, al historial de
incidentes. La respuesta dice siempre qué entendió.
"""

import re
import unicodedata

from .incidentes import EMPRESAS, lugar as nombre_lugar, responder
from .linea import ESTACIONES

# El orden importa: los temas más específicos van primero («qué tan creíbles son los tiempos» es confianza).
TEMAS = {
    "confianza": ("confi", "creib", "2 minutos", "dos minutos", "calidad de los datos", "hallazgo", "sospech",
                  "no coincide", "verific", "raro", "raros", "anomal", "inflad"),
    "modelo": ("acierta", "aciertos", "brier", "backtest", "que tan bueno", "precision", "el modelo", "la prediccion sirve",
               "se equivoca"),
    "prediccion": ("predic", "probab", "proxima semana", "siguiente semana", "pronost", "riesgo", "volvera",
                   "va a pasar", "esperad"),
    "repetidas": ("se repite", "repetid", "mas avisos", "mas comun", "frecuente", "franja", "a que hora", "horario"),
    "tiempos": ("tiempo", "tarda", "demora", "rapid", "lent", "respuesta", "responde", "atiende", "atencion", "peor", "mejor",
                "ejecucion", "mediana", "minutos en", "horas en"),
    "ayuda": ("ayuda", "que puedo", "que sabes", "que puedes", "hola", "buenas", "como funciona", "gracias", "saludos"),
}

AYUDA = "Puedo responder sobre estos temas, con los datos cargados:"
TEMAS_AYUDA = [
    "Tiempos: cuánto tarda cada mantenedor en responder y en terminar.",
    "Fallas que se repiten: cuáles, dónde y a qué hora.",
    "Predicción: qué falla es más probable la próxima semana y cuánto acierta.",
    "Confiabilidad: qué tan creíbles son los tiempos registrados.",
    "Incidentes: por tren, estación, empresa, mes, atraso o vueltas canceladas.",
]
SALUDOS = {"hola", "buenas", "buenos dias", "buenas tardes", "buenas noches", "hey", "saludos", "gracias"}

SUGERENCIAS = [
    "¿Qué mantenedor responde más rápido?",
    "¿Qué falla se repite más?",
    "¿Qué fallas tienen más probabilidad la próxima semana?",
    "¿Qué tan creíbles son los tiempos?",
    "¿Qué fallas causaron más minutos de atraso?",
    "¿Qué trenes tienen fallas recurrentes?",
]


def plano(texto):
    t = unicodedata.normalize("NFKD", texto.lower())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c)))


def tema(pregunta):
    t = plano(pregunta)
    for nombre, claves in TEMAS.items():
        if any(c in t for c in claves):
            return nombre
    return "incidentes"


def mantenedor_en(pregunta, por_defecto="TODOS"):
    t = plano(pregunta).upper()
    return next((e for e in EMPRESAS if re.search(rf"\b{e}\b", t)), por_defecto)


def sem(codigo):
    """«2026_45» → «45», como en el resto de la página."""
    return str(int(str(codigo).split("_")[1])) if "_" in str(codigo) else str(codigo)


def estacion_en(pregunta):
    """«¿Qué va a fallar en la estación iñaquito?» → «Estación Iñaquito»; None si no nombra una estación."""
    t = f" {plano(pregunta)} "
    for nombre in ESTACIONES[1:]:
        # «La Carolina» también se dice «Carolina»; el artículo es opcional
        clave = re.sub(r"^(el|la) ", "", plano(nombre))
        if re.search(rf"\b{re.escape(clave)}\b", t):
            return f"Estación {nombre}"
    return None


def duracion(minutos):
    """Como la página: «1 h 12 min», no «1,2 h», que se lee como 1 h 20 min."""
    if minutos is None:
        return "sin dato"
    if minutos < 1:
        return f"{round(minutos * 60)} s"
    m = round(minutos)
    if m < 60:
        return f"{m} min"
    base, grande, chica = (60, "h", "min") if m < 1440 else (1440, "d", "h")
    entero, resto = divmod(m, base)
    resto = resto if base == 60 else round(resto / 60)
    if base == 1440 and resto == 24:
        return f"{entero + 1} d"
    return f"{entero} {grande}" + (f" {resto} {chica}" if resto else "")


def dec(v):
    return f"{v:.2f}".replace(".", ",")


def pct(v):
    return "sin dato" if v is None else f"{v * 100:.0f} %"


def ultima_total(datos):
    """Última semana con órdenes, todas las prioridades juntas."""
    filas = [s for s in datos["series"] if s["prioridad"] == "TOTAL" and s["n"]]
    return filas[-1] if filas else None


def de_tiempos(pregunta, tiempos, mantenedor):
    """`tiempos`: {mantenedor: respuesta de /api/tiempos}."""
    nombrado = mantenedor_en(pregunta, None)
    if nombrado or mantenedor != "TODOS":
        m = nombrado or mantenedor
        s = ultima_total(tiempos[m])
        if not s:
            return dict(respuesta=f"{m} no tiene órdenes con tiempos en el periodo.")
        return dict(respuesta=(f"{m}, semana {sem(s['semana'])} ({s['n']} órdenes): responde en {duracion(s['respuesta']['mediana_min'])}, "
                               f"ejecuta en {duracion(s['ejecucion']['mediana_min'])} y la atención total toma "
                               f"{duracion(s['total']['mediana_min'])}, en mediana."))
    filas = []
    for m in EMPRESAS:
        s = ultima_total(tiempos[m])
        if s:
            filas.append((m, s))
    campo = "total" if any(c in plano(pregunta) for c in ("total", "termina", "resuelve", "ejecu")) else "respuesta"
    filas.sort(key=lambda x: (x[1][campo]["mediana_min"] is None, x[1][campo]["mediana_min"] or 0))
    if not filas:
        return dict(respuesta="No hay órdenes con tiempos en el periodo.")
    rapido, lento = filas[0], filas[-1]
    nombre = "responder" if campo == "respuesta" else "terminar la atención"
    t = plano(pregunta)
    mas_lento = f"{lento[0]} es quien más tarda en {nombre}: {duracion(lento[1][campo]['mediana_min'])} en mediana"
    mas_rapido = f"{rapido[0]} es quien menos tarda ({duracion(rapido[1][campo]['mediana_min'])})"
    if any(c in t for c in ("lent", "peor", "mas tarda", "tarda mas", "demora mas", "mas se demora", "mas demora")):
        frase = f"{mas_lento}; {mas_rapido}."
        filas = filas[::-1]
    else:
        frase = f"{rapido[0]} es quien menos tarda en {nombre}: {duracion(rapido[1][campo]['mediana_min'])} en mediana; {lento[0]} es quien más tarda ({duracion(lento[1][campo]['mediana_min'])})."
    return dict(
        respuesta=f"Última semana con datos: {frase}",
        tabla=dict(cabeza=["Mantenedor", "Semana", "Órdenes", "Respuesta", "Ejecución", "Atención total"],
                   filas=[[m, sem(s["semana"]), s["n"], duracion(s["respuesta"]["mediana_min"]),
                           duracion(s["ejecucion"]["mediana_min"]), duracion(s["total"]["mediana_min"])] for m, s in filas]))


def de_fallas(nombre, pregunta, fallas):
    top = fallas.get("top") or []
    if not top:
        return dict(respuesta="No hay fallas que se repitan para este mantenedor.")
    if nombre == "prediccion":
        orden = sorted(top, key=lambda f: -max((p["p_ocurrencia"] for p in f["prediccion"]), default=0))
        f = orden[0]
        return dict(
            respuesta=(f"La más probable es «{f['falla']}»: {pct(f['prediccion'][0]['p_ocurrencia'])} de que haya al menos "
                       f"un aviso en la semana {sem(f['prediccion'][0]['semana'])}, con unos {f['esperados']:.0f} avisos esperados."),
            tabla=dict(cabeza=["Falla", "Sistema", "Probabilidad", "Semana", "Avisos esperados", "Tendencia"],
                       filas=[[x["falla"], x["clase_elemento"], pct(x["prediccion"][0]["p_ocurrencia"]) if x["prediccion"] else "—",
                               sem(x["prediccion"][0]["semana"]) if x["prediccion"] else "—", round(x["esperados"]), x["tendencia"]]
                              for x in orden]))
    f = top[0]
    if any(c in plano(pregunta) for c in ("franja", "hora", "horario")):
        franja = max(f["por_franja_horaria"], key=lambda x: x["n"], default=None)
        return dict(respuesta=(f"«{f['falla']}» pasa sobre todo entre las {franja['franja'].replace('-', ' y las ')} h "
                               f"({franja['n']} avisos)." if franja else f"«{f['falla']}» no tiene hora registrada."),
                    tabla=dict(cabeza=["Franja", "Avisos"], filas=[[x["franja"], x["n"]] for x in f["por_franja_horaria"]]))
    lugar = nombre_lugar(f["por_ubicacion"][0]["ubicacion"]) if f["por_ubicacion"] else "sin ubicación"
    return dict(
        respuesta=f"La falla que más se repite es «{f['falla']}» ({f['n']} avisos), sobre todo en {lugar}; tendencia {f['tendencia']}.",
        tabla=dict(cabeza=["Falla", "Sistema", "Avisos", "Dónde más", "Tendencia"],
                   filas=[[x["falla"], x["clase_elemento"], x["n"],
                           nombre_lugar(x["por_ubicacion"][0]["ubicacion"]) if x["por_ubicacion"] else "—", x["tendencia"]] for x in top]))


def del_modelo(fallas):
    b = fallas.get("backtest") or {}
    if b.get("aciertos") is None:
        return dict(respuesta="Todavía no hay semanas suficientes para comprobar la predicción.")
    return dict(respuesta=(f"Probada sobre {b['pronosticos']} pronósticos de {b['dias']} días ya pasados, la predicción acierta "
                           f"{pct(b['aciertos'])} de las veces, contra {pct(b['aciertos_base'])} de suponer que la semana se "
                           f"repite igual. Su error (Brier) es {dec(b['brier'])}, frente a {dec(b['brier_base'])} de esa "
                           f"referencia; más bajo es mejor."))


def de_confianza(tiempos):
    h = tiempos.get("hallazgo") or {}
    partes = []
    filas = [x for x in h.get("por_mantenedor", []) if x.get("prioridad") == "TOTAL" and x.get("evaluable", True)]
    if filas:
        peor = max(filas, key=lambda x: x["pct_le_umbral"] or 0)
        partes.append(f"{peor['mantenedor']} registra {pct(peor['pct_le_umbral'])} de sus respuestas en "
                      f"{h.get('umbral_min', 2)} minutos o menos, algo difícil de creer para llegar a una falla")
    v = tiempos.get("verificacion")
    if v:
        n = sum(c["n"] for c in v["por_columna"])
        difieren = sum(c["difieren"] for c in v["por_columna"])
        partes.append(f"en {difieren} de {n} intervalos el tiempo que calcula el libro no coincide con el de sus propias fechas")
    if not partes:
        return dict(respuesta="No encontré señales para dudar de los tiempos registrados.")
    tabla = dict(cabeza=["Mantenedor", "Prioridad", "Órdenes", f"Respuestas ≤ {h.get('umbral_min', 2)} min"],
                 filas=[[x["mantenedor"], x["prioridad"], x["n"], pct(x["pct_le_umbral"])] for x in filas])
    return dict(respuesta="Hay dos cosas que revisar: " + "; y ".join(partes) + ".", tabla=tabla)


def tabla_incidentes(i):
    grupos = i.get("grupos") or []
    if grupos and "grupo" in grupos[0]:
        return dict(cabeza=["Grupo", "Registros", "Minutos de atraso", "Vueltas canceladas"],
                    filas=[[g["grupo"], g["n"], round(g["minutos_atraso"], 1), round(g["vueltas_canceladas"], 2)] for g in grupos[:15]])
    if grupos and "tren_equipo" in grupos[0]:
        return dict(cabeza=["Tren o equipo", "Mes", "Fallas", "Empresa"],
                    filas=[[g["tren_equipo"], g["mes"], g["n"], g.get("empresa") or "—"] for g in grupos[:15]])
    if not i["filas"]:
        return None
    return dict(cabeza=["Fecha", "Tipo", "Tren o equipo", "Ubicación", "Empresa", "Atraso"],
                filas=[[f["fecha"] or "—", f["tipo"], f["tren_equipo"] or "—", f["ubicacion"] or "—", f["empresa"] or "—",
                        f["minutos_atraso"] if f["minutos_atraso"] is not None else "—"] for f in i["filas"][:15]])


def conversar(pregunta, mantenedor, tiempos, fallas, filas_incidentes, estacion=None):
    """`tiempos`: {mantenedor: /api/tiempos} para TODOS y cada empresa; `fallas`: /api/fallas del mantenedor.
    `estacion`: si la pregunta nombra una, los datos ya vienen filtrados por ella y la respuesta lo dice."""
    pregunta = (pregunta or "").strip()
    mantenedor = mantenedor_en(pregunta, mantenedor)
    nombre = tema(pregunta) if pregunta else "ayuda"
    if nombre == "ayuda" and plano(pregunta).strip(" ¡!¿?.,") in SALUDOS:
        r = dict(respuesta="¡De nada! ¿Algo más?" if "gracias" in plano(pregunta)
                 else "Hola. ¿Qué quiere saber? Escriba su pregunta o toque uno de los ejemplos de abajo.")
    elif nombre == "ayuda":
        r = dict(respuesta=AYUDA, lista=TEMAS_AYUDA)
    elif nombre == "tiempos":
        r = de_tiempos(pregunta, tiempos, mantenedor)
    elif nombre in ("prediccion", "repetidas"):
        r = de_fallas(nombre, pregunta, fallas)
        if mantenedor != "TODOS":
            r["respuesta"] = f"{mantenedor}: {r['respuesta']}"
        if estacion:
            r["respuesta"] = f"En {estacion}, {r['respuesta'][:1].lower()}{r['respuesta'][1:]}"
    elif nombre == "modelo":
        r = del_modelo(fallas)
    elif nombre == "confianza":
        r = de_confianza(tiempos[mantenedor])
    else:
        i = responder(pregunta, filas_incidentes)
        if "No reconocí" in i["respuesta"]:
            r = dict(respuesta="No entendí la pregunta. Pruebe nombrando un tren (UT-05), un mes, una estación, una "
                               "empresa o un tema como estos:", lista=TEMAS_AYUDA)
        else:
            r = dict(respuesta=i["respuesta"], total=i["total"], excel=True, tabla=tabla_incidentes(i))
    return dict(pregunta=pregunta, tema=nombre, sugerencias=SUGERENCIAS, **r)
