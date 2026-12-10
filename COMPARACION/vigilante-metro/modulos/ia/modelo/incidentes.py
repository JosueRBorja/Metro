"""Incidentes de la operación: clasificación, registros por revisar, impacto, recurrencia y preguntas.

Junta tres fuentes en un solo historial: los eventos del Informe Diario de Operaciones (IDO), la
bitácora de incidencias que viene en el mismo PDF y los avisos de falla de las órdenes de trabajo.
Todo con reglas locales: no se llama a ningún servicio externo.
"""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import re
from statistics import median

from .clasificador import normalizar
from .fallas import unificar
from .linea import en_la_linea

EMPRESAS = ("ALSTOM", "CAF", "SIEMENS", "EOMMT", "CFMQ")
# sistema → empresa responsable; la calibración (mapa_mantenedor) manda sobre esta tabla
EMPRESA_POR_SISTEMA = {
    "MATERIAL RODANTE": "CAF", "SEÑALIZACIÓN FERROVIARIA": "ALSTOM", "ENERGÍA": "SIEMENS",
    "SIR": "EOMMT", "MIN": "EOMMT", "OPERACIÓN": "EOMMT", "USUARIOS Y SEGURIDAD": "EOMMT",
    "TELECOMUNICACIONES": "CFMQ", "INFRAESTRUCTURA": "CFMQ", "PUERTAS AUTOMÁTICAS": "CFMQ",
    "ESCALERAS MECÁNICAS": "CFMQ", "ASCENSORES": "CFMQ",
}
# (palabras, tipo de falla, sistema, categoría); gana la primera regla que aparece en el texto
REGLAS = (
    (("tren de estrategia",), "Tren de estrategia", "OPERACIÓN", "Operación"),
    (("apertura del servicio",), "Apertura del servicio", "OPERACIÓN", "Operación"),
    (("cierre del servicio",), "Cierre del servicio", "OPERACIÓN", "Operación"),
    (("marcha en blanco",), "Marcha en blanco", "OPERACIÓN", "Operación"),
    (("visita",), "Servicio especial", "OPERACIÓN", "Operación"),
    (("aguja",), "Agujas fuera de control", "SEÑALIZACIÓN FERROVIARIA", "Falla"),
    (("patina",), "Patinaje", "MATERIAL RODANTE", "Falla"),
    (("frenado", "freno"), "Falla de frenos", "MATERIAL RODANTE", "Falla"),
    (("traccion",), "Falla de tracción", "MATERIAL RODANTE", "Falla"),
    (("puerta",), "Falla de puertas", "MATERIAL RODANTE", "Falla"),
    (("senal", "enclavamiento", "cbtc"), "Falla de señalización", "SEÑALIZACIÓN FERROVIARIA", "Falla"),
    (("comunicacion", "radio", "tetra", "cctv", "megafonia"), "Pérdida de comunicación", "TELECOMUNICACIONES", "Falla"),
    (("corte de energia", "falla de energia", "sin energia", "tension", "catenaria", "subestacion", "rectificador"), "Falla de energía", "ENERGÍA", "Falla"),
    (("escalera",), "Escalera mecánica detenida", "ESCALERAS MECÁNICAS", "Falla"),
    (("ascensor",), "Ascensor detenido", "ASCENSORES", "Falla"),
)
UT = re.compile(r"\bUT\s*-?\s*0?(\d{1,2})\b", re.I)
EQUIPO = re.compile(r"\b(?:A[A-Z]{2}\d{3}|agujas?\s+[A-Z]?\d{2,3})\b", re.I)
CIRCUITO = re.compile(r"\bCV[A-Z]{2}\d{3}\b")
HORA = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")
DESDE_AVISOS = {"sin_inicio": "Sin fecha de inicio", "sin_fin": "Sin fecha de fin",
                "tiempo_negativo": "La fecha de fin es anterior al aviso"}


def tren_o_equipo(*textos):
    """«UT 08», «T508/UT08» o «UT-8» → «UT-08»; si no hay tren, el código del equipo (agujas ALA102)."""
    for t in textos:
        m = UT.search(str(t or ""))
        if m:
            return f"UT-{int(m.group(1)):02d}"
    for t in textos:
        m = EQUIPO.search(str(t or ""))
        if m:
            return m.group(0).upper()
    return None


def lugar(texto):
    """«ESTACIÓN EL LABRADOR» o «Estación El Labrador CVLA104» → «Estación El Labrador»."""
    limpio = re.sub(r"\s+", " ", CIRCUITO.sub("", str(texto or ""))).strip()
    if limpio.isupper() and len(limpio) > 3:
        limpio = re.sub(r"\b(Y|De|Del)\b", lambda m: m.group(0).lower(), limpio.title())
    return limpio


def _regla(texto):
    t = normalizar(texto)
    for palabras, tipo, sistema, categoria in REGLAS:
        if any(p in t for p in palabras):
            return tipo, sistema, categoria
    return None


def _empresa(sistema, mapa):
    return (mapa or {}).get(sistema) or EMPRESA_POR_SISTEMA.get(sistema)


def _minutos(hora):
    m = HORA.match(str(hora or "").strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def revisar(e):
    """Lo que le falta o no cuadra a un registro del informe diario o de la bitácora."""
    problemas = []
    if not e.get("codigo"):
        problemas.append("Sin código de reporte")
    inicio, fin = _minutos(e.get("hora_inicio")), _minutos(e.get("hora_fin"))
    if inicio is None:
        problemas.append("Sin hora de inicio" if not e.get("hora_inicio") else "Hora de inicio ilegible")
    if e["fuente"] == "Informe diario":
        if fin is None:
            problemas.append("Sin hora de fin" if not e.get("hora_fin") else "Hora de fin ilegible")
        elif inicio is not None and fin < inicio:
            problemas.append("La hora de fin es anterior a la de inicio")
        for campo, nombre in (("minutos_atraso", "minutos de atraso"), ("vueltas_canceladas", "vueltas canceladas"),
                              ("vueltas_adicionales", "vueltas adicionales")):
            if e.get(campo) is None:
                problemas.append(f"Sin {nombre}")
            elif e[campo] < 0:
                problemas.append(f"{nombre.capitalize()} negativos")
        if inicio is not None and fin is not None and fin >= inicio and (e.get("minutos_atraso") or 0) > fin - inicio + 1:
            problemas.append("El atraso es mayor que la duración del evento")
        if not e.get("tren_o_sistema"):
            problemas.append("Sin tren o sistema")
        if normalizar(e.get("evento")) in ("", "otro"):
            problemas.append("No dice qué pasó (evento «Otro» sin detalle)")
    if not e.get("ubicacion"):
        problemas.append("Sin ubicación")
    if not e.get("persona"):
        problemas.append("Sin persona que reporta")
    if not e.get("descripcion"):
        problemas.append("Sin descripción")
    return problemas


def de_informe(e, mapa=None):
    """Un registro del IDO o de la bitácora, clasificado."""
    resumen = " ".join(str(e.get(k) or "") for k in ("evento", "especificacion"))
    if e["fuente"] == "Bitácora":
        tipo, sistema, categoria = e.get("evento") or "Sin clasificar", "USUARIOS Y SEGURIDAD", "Incidente"
    else:
        tipo, sistema, categoria = _regla(resumen) or _regla(e.get("descripcion")) or (
            "Otro evento", "OPERACIÓN", "Falla" if (e.get("minutos_atraso") or e.get("vueltas_canceladas")) else "Operación")
        if tipo == "Falla de puertas" and normalizar(e.get("tren_o_sistema")) != "tren":
            sistema = "PUERTAS AUTOMÁTICAS"
        if categoria == "Falla" and tipo == "Otro evento" and normalizar(e.get("tren_o_sistema")) == "tren":
            sistema = "MATERIAL RODANTE"
    equipo = tren_o_equipo(e.get("especificacion"), e.get("ubicacion"), e.get("evento"))
    if not equipo and categoria == "Falla":
        equipo = tren_o_equipo(e.get("descripcion")) or (
            e.get("especificacion") if normalizar(e.get("especificacion")) not in ("", "otro", "operacional") else None)
    hora = e.get("hora_inicio") or ""
    return dict(id=e.get("codigo") or "", fuente=e["fuente"], fecha=e.get("fecha"), mes=(e.get("fecha") or "")[:7],
                hora=hora, categoria=categoria, tipo=tipo, sistema=sistema, empresa=_empresa(sistema, mapa),
                tren_equipo=equipo, ubicacion=lugar(e.get("ubicacion")),
                minutos_atraso=e.get("minutos_atraso"), vueltas_canceladas=e.get("vueltas_canceladas"),
                vueltas_adicionales=e.get("vueltas_adicionales"),
                detalle=re.sub(r"^Otro\s*", "", str(e.get("evento") or "")) if e["fuente"] != "Bitácora" else e.get("especificacion"),
                descripcion=str(e.get("descripcion") or "")[:400], archivo=e.get("archivo"), problemas=revisar(e))


def de_aviso(e):
    """Un aviso de falla de las órdenes de trabajo, en la misma forma que los registros del IDO."""
    fecha = str(e.get("fecha_falla") or "")[:10]
    return dict(id=str(e.get("id_ot") or ""), fuente="Aviso de falla", fecha=fecha, mes=fecha[:7],
                hora=str(e.get("fecha_falla") or "")[11:16], categoria="Falla", tipo=e.get("falla") or "Sin clasificar",
                sistema=e.get("sistema"), empresa=e.get("mantenedor"),
                tren_equipo=tren_o_equipo(e.get("descripcion")), ubicacion=lugar(e.get("ubicacion")),
                minutos_atraso=None, vueltas_canceladas=None, vueltas_adicionales=None, detalle=e.get("prioridad"),
                descripcion=str(e.get("descripcion") or "")[:400], archivo=None,
                problemas=[DESDE_AVISOS[b] for b in e.get("banderas") or [] if b in DESDE_AVISOS])


def historial(informes, avisos=(), calibracion=None):
    """Todas las fuentes en una lista, de lo más nuevo a lo más viejo."""
    mapa = (calibracion or {}).get("mapa_mantenedor")
    filas = [dict(e["registro_exportado"]) if "registro_exportado" in e else de_informe(e, mapa)
             for i in informes for e in i["eventos"]]
    filas += [de_aviso(e) for e in avisos]
    # la misma falla con un solo nombre en todas las fuentes; el texto original queda en tipo_registrado
    nombres = unificar(f["tipo"] for f in filas if f["categoria"] != "Operación")
    for f in filas:
        unico = nombres.get(f["tipo"], f["tipo"])
        if unico != f["tipo"]:
            f["tipo_registrado"], f["tipo"] = f["tipo"], unico
    return sorted(filas, key=lambda f: (f["fecha"] or "", f["hora"] or ""), reverse=True)


def descuadres(informes):
    """Días cuyo total de atraso o de vueltas no coincide con la suma de sus eventos."""
    salida = []
    for i in informes:
        eventos = [e for e in i["eventos"] if e["fuente"] == "Informe diario"]
        for campo, nombre in (("minutos_atraso", "minutos de atraso"), ("vueltas_canceladas", "vueltas canceladas"),
                              ("vueltas_adicionales", "vueltas adicionales")):
            total = i.get("totales", {}).get(campo)
            suma = sum(e.get(campo) or 0 for e in eventos)
            if total is not None and abs(total - suma) > 0.01:
                salida.append(dict(fecha=i["fecha"], informe=i.get("codigo") or i["archivo"], campo=nombre,
                                   total_del_dia=total, suma_de_eventos=suma))
    return salida


def frecuencia(filas, top=10):
    """Las fallas que más se repiten, contadas semana a semana (miércoles a martes, la semana del Metro)."""
    def miercoles(f):
        try:
            d = date.fromisoformat(f["fecha"])
        except (TypeError, ValueError):
            return None
        return (d - timedelta(days=(d.weekday() - 2) % 7)).isoformat()

    con_semana = [(f["tipo"], miercoles(f)) for f in filas if f["categoria"] == "Falla" and f["tipo"]]
    con_semana = [(t, s) for t, s in con_semana if s]
    if not con_semana:
        return dict(semanas=[], fallas=[])
    primera, ultima = date.fromisoformat(min(s for _, s in con_semana)), date.fromisoformat(max(s for _, s in con_semana))
    semanas = [(primera + timedelta(weeks=i)).isoformat() for i in range((ultima - primera).days // 7 + 1)]
    cuenta = Counter(con_semana)
    totales = Counter(t for t, _ in con_semana)
    # sin las semanas del principio en que ninguna de las mostradas tuvo fallas
    mostradas = {t for t, _ in totales.most_common(top)}
    desde = min(s for t, s in con_semana if t in mostradas)
    semanas = [s for s in semanas if s >= desde]
    fechas = [f["fecha"] for f in filas if f["categoria"] == "Falla" and f["fecha"] and f["tipo"] in mostradas]
    # desde y hasta marcan las semanas de los bordes que el corte de miércoles a martes deja a medias
    return dict(semanas=semanas, desde=min(fechas), hasta=max(fechas), fallas=[dict(tipo=t, n=n, por_semana=[cuenta[(t, s)] for s in semanas])
                                         for t, n in totales.most_common(top)])


def recurrentes(filas, minimo=3):
    """El mismo tren o equipo con `minimo` fallas o más en un mes."""
    grupos = defaultdict(list)
    for f in filas:
        if f["categoria"] == "Falla" and f["tren_equipo"] and f["mes"]:
            grupos[(f["tren_equipo"], f["mes"])].append(f)
    salida = []
    for (equipo, mes), g in grupos.items():
        if len(g) >= minimo:
            salida.append(dict(tren_equipo=equipo, mes=mes, n=len(g),
                               empresa=Counter(f["empresa"] for f in g).most_common(1)[0][0],
                               tipos=[t for t, _ in Counter(f["tipo"] for f in g).most_common(3)],
                               minutos_atraso=sum(f["minutos_atraso"] or 0 for f in g),
                               fuentes=sorted({f["fuente"] for f in g})))
    return sorted(salida, key=lambda r: (-r["n"], r["mes"], r["tren_equipo"]))


PLAZOS = (("Menos de 1 día", 1), ("1 a 3 días", 3), ("3 a 7 días", 7), ("7 a 14 días", 14), ("14 días o más", None))


def _instante(v):
    try:
        return datetime.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


def tras_arreglo(avisos, mantenedor="TODOS", ventana=7):
    """Después de cerrar una orden, ¿vuelve la misma falla al mismo equipo? y ¿a los cuántos días?"""
    eventos = [e for e in avisos if mantenedor == "TODOS" or e.get("mantenedor") == mantenedor]
    nombres = unificar(e.get("falla") or "" for e in eventos)
    grupos = defaultdict(list)
    for e in eventos:
        falla, aviso = nombres.get(e.get("falla") or "", e.get("falla") or ""), _instante(e.get("fecha_falla"))
        equipo = e.get("objeto") or tren_o_equipo(e.get("descripcion")) or ""
        if falla and aviso and equipo:
            grupos[(equipo, e.get("ubicacion") or "", falla)].append((aviso, _instante(e.get("fecha_fin")), e))
    if not grupos:
        return dict(cerradas=0, volvieron=0, plazos=[], no_volvio=0, ventana=ventana, base=0, tasa=None,
                    mediana_dias=None, avisos_con_orden_abierta=0, por_mantenedor=[], equipos=[])
    corte = max(a for g in grupos.values() for a, _, _ in g)
    dias, base, pronto, abiertas = [], Counter(), Counter(), 0
    vueltas = defaultdict(list)
    for clave, g in grupos.items():
        g.sort(key=lambda x: x[0])
        for i, (aviso, fin, e) in enumerate(g):
            if not fin or fin < aviso:
                continue
            # otro aviso de lo mismo mientras la orden seguía abierta: el operador volvió a reportarlo
            abiertas += any(aviso < b <= fin for b, _, _ in g[i + 1:])
            siguiente = next((b for b, _, _ in g[i + 1:] if b > fin), None)
            d = (siguiente - fin).total_seconds() / 86400 if siguiente else None
            if d is not None:
                dias.append(d)
                vueltas[clave].append((d, e.get("mantenedor")))
            # solo cuentan para la tasa las órdenes con la ventana completa antes del corte de los datos
            if (corte - fin).total_seconds() >= ventana * 86400:
                base[e.get("mantenedor")] += 1
                pronto[e.get("mantenedor")] += d is not None and d < ventana
    cerradas = sum(1 for g in grupos.values() for a, f, _ in g if f and f >= a)
    plazos, previo = [], 0
    for nombre, tope in PLAZOS:
        plazos.append(dict(plazo=nombre, n=sum(previo <= d < (tope or float("inf")) for d in dias)))
        previo = tope or previo
    tasa = lambda m=None: (sum(pronto.values()) / sum(base.values()) if base else None) if m is None else pronto[m] / base[m]
    equipos = sorted(vueltas.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]
    return dict(
        cerradas=cerradas, volvieron=len(dias), plazos=plazos, no_volvio=cerradas - len(dias), ventana=ventana,
        base=sum(base.values()), tasa=tasa(), mediana_dias=median(dias) if dias else None,
        avisos_con_orden_abierta=abiertas,
        por_mantenedor=sorted((dict(mantenedor=m, base=n, volvieron=pronto[m], tasa=tasa(m)) for m, n in base.items() if m),
                              key=lambda r: -r["tasa"]) if mantenedor == "TODOS" else [],
        equipos=[dict(equipo=k[0], ubicacion=k[1], falla=k[2], veces=len(v), mediana_dias=median(d for d, _ in v),
                      mantenedor=Counter(m for _, m in v).most_common(1)[0][0]) for k, v in equipos],
    )


def impacto(filas):
    """Fallas que más afectaron los viajes: minutos de atraso y vueltas canceladas."""
    con = [f for f in filas if (f["minutos_atraso"] or 0) > 0 or (f["vueltas_canceladas"] or 0) > 0]
    eventos = sorted(con, key=lambda f: (-(f["minutos_atraso"] or 0), -(f["vueltas_canceladas"] or 0)))
    por_tipo = defaultdict(lambda: dict(n=0, minutos_atraso=0.0, vueltas_canceladas=0.0))
    for f in con:
        g = por_tipo[(f["tipo"], f["sistema"], f["empresa"])]
        g["n"] += 1
        g["minutos_atraso"] += f["minutos_atraso"] or 0
        g["vueltas_canceladas"] += f["vueltas_canceladas"] or 0
    tipos = [dict(tipo=t, sistema=s, empresa=e, **v) for (t, s, e), v in por_tipo.items()]
    return dict(eventos=eventos, por_tipo=sorted(tipos, key=lambda r: (-r["minutos_atraso"], -r["vueltas_canceladas"])))


def filtrar(filas, mantenedor="TODOS"):
    return [f for f in filas if mantenedor == "TODOS" or f["empresa"] == mantenedor]


def resumen_incidentes(informes, avisos=(), mantenedor="TODOS", calibracion=None, ilegibles=()):
    """Lo que muestra la sección de incidentes para un mantenedor."""
    todas = filtrar(historial(informes, avisos, calibracion), mantenedor)
    fallas = [f for f in todas if f["categoria"] != "Operación"]
    por_revisar = [f for f in todas if f["problemas"]]
    problemas = Counter(p for f in por_revisar for p in f["problemas"])
    fechas = sorted(i["fecha"] for i in informes if i.get("fecha"))
    totales = defaultdict(float)
    for i in informes:
        for k, v in (i.get("totales") or {}).items():
            totales[k] += v or 0
    clasificados = Counter((f["tipo"], f["sistema"], f["empresa"]) for f in fallas)
    return dict(
        mantenedor=mantenedor,
        fuentes=dict(informes=len(informes), desde=fechas[0] if fechas else None, hasta=fechas[-1] if fechas else None,
                     **{k: sum(f["fuente"] == k for f in todas) for k in ("Informe diario", "Bitácora", "Aviso de falla")},
                     ilegibles=list(ilegibles)),
        totales_dia={k: totales[k] for k in ("vueltas_programadas", "vueltas_canceladas", "vueltas_adicionales",
                                              "minutos_atraso", "trenes_evacuados")},
        clasificacion=[dict(tipo=t, sistema=s, empresa=e, n=n) for (t, s, e), n in clasificados.most_common(12)],
        linea=en_la_linea(fallas),
        impacto={k: v[:10] for k, v in impacto(fallas).items()},
        frecuencia=frecuencia(fallas),
        tras_arreglo=tras_arreglo(avisos, mantenedor),
        recurrentes=recurrentes(fallas)[:15],
        n_recurrentes=len(recurrentes(fallas)),
        revisar=dict(n=len(por_revisar), por_problema=[dict(problema=p, n=n) for p, n in problemas.most_common()],
                     # primero los del informe diario, que son los que el supervisor puede corregir con el operador
                     registros=sorted(por_revisar, key=lambda f: f["fuente"] == "Aviso de falla")[:12],
                     dias=descuadres(informes) if mantenedor == "TODOS" else []),
        recientes=[f for f in fallas if f["fuente"] != "Aviso de falla"][:8],
    )


# ---- preguntas en lenguaje natural, con reglas ----

SISTEMAS_PALABRAS = {
    "SEÑALIZACIÓN FERROVIARIA": ("senalizacion", "senales"), "MATERIAL RODANTE": ("material rodante",),
    "ENERGÍA": ("energia",), "TELECOMUNICACIONES": ("telecomunicacion", "comunicaciones"),
    "SIR": ("recaudo",), "ESCALERAS MECÁNICAS": ("escalera",), "ASCENSORES": ("ascensor",),
    "PUERTAS AUTOMÁTICAS": ("puertas automaticas",), "INFRAESTRUCTURA": ("infraestructura",),
    "USUARIOS Y SEGURIDAD": ("usuario", "seguridad", "persona", "pasajero"),
}
AGRUPAR = (
    (("que tren", "cual tren", "que trenes", "cuales trenes", "que equipo", "cual equipo", "que equipos"), "tren_equipo", "el tren o equipo"),
    (("que estacion", "cual estacion", "que estaciones", "donde", "que lugar", "que ubicacion"), "ubicacion", "la ubicación"),
    (("que empresa", "cual empresa", "que mantenedor", "cual mantenedor", "que empresas"), "empresa", "la empresa"),
    (("que sistema", "cual sistema", "que sistemas"), "sistema", "el sistema"),
    (("que tipo", "que falla", "cual falla", "que fallas", "cuales fallas", "que incidente", "que problema"), "tipo", "el tipo de falla"),
)


def _palabra(t, frase):
    return re.search(rf"(?<!\w){re.escape(frase)}(?!\w)", t) is not None


def interpretar(pregunta, filas):
    """Pregunta → filtros, métrica y agrupación. Devuelve también lo entendido, en palabras."""
    t = normalizar(pregunta)
    filtros, entendido = [], []

    def agregar(nombre, condicion):
        filtros.append(condicion)
        entendido.append(nombre)

    m = UT.search(pregunta or "")
    if m:
        equipo = f"UT-{int(m.group(1)):02d}"
        agregar(f"tren {equipo}", lambda f: f["tren_equipo"] == equipo)
    meses = [i + 1 for i, n in enumerate(MESES) if _palabra(t, n)]
    anio = re.search(r"\b(20\d\d)\b", t)
    dia = re.search(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")\b", t)
    dia = (int(dia.group(1)), MESES.index(dia.group(2)) + 1) if dia else None
    if not dia and (m := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b", t)):
        dia = (int(m.group(1)), int(m.group(2)))
    if dia and 1 <= dia[0] <= 31 and 1 <= dia[1] <= 12:
        clave = f"-{dia[1]:02d}-{dia[0]:02d}"
        agregar(f"el {dia[0]} de {MESES[dia[1] - 1]}", lambda f, clave=clave: (f["fecha"] or "")[4:10] == clave)
    elif meses:
        claves = {f"{anio.group(1) if anio else ''}-{n:02d}" for n in meses}
        agregar(" y ".join(MESES[n - 1] for n in meses) + (f" de {anio.group(1)}" if anio else ""),
                lambda f: any(f["mes"].endswith(c) if c.startswith("-") else f["mes"] == c for c in claves))
    elif anio:
        agregar(f"año {anio.group(1)}", lambda f: f["mes"].startswith(anio.group(1)))
    empresas = [e for e in EMPRESAS if _palabra(t, e.lower())]
    if empresas:
        agregar("empresa " + " o ".join(empresas), lambda f: f["empresa"] in empresas)
    for nombre, palabras in (("informe diario", ("informe", "ido", "operador")), ("bitácora", ("bitacora",)),
                             ("aviso de falla", ("aviso", "avisos", "orden", "ordenes"))):
        if any(_palabra(t, p) for p in palabras):
            fuente = {"informe diario": "Informe diario", "bitácora": "Bitácora", "aviso de falla": "Aviso de falla"}[nombre]
            agregar(f"fuente {nombre}", lambda f, fuente=fuente: f["fuente"] == fuente)
            break
    # «Quitumbe» o «estación Quitumbe»; los nombres cortos solo con la palabra estación delante
    lugares = {}
    for f in filas:
        if f["ubicacion"]:
            lugares[normalizar(f["ubicacion"])] = f["ubicacion"]
            corto = normalizar(re.sub(r"^(?i:estaci[oó]n)\s+", "", f["ubicacion"]))
            if len(corto) >= 4:
                lugares[corto] = f["ubicacion"]
    vistos = sorted({orig for norm, orig in lugares.items() if _palabra(t, norm)})
    if vistos:
        agregar("lugar " + " o ".join(sorted(set(vistos))), lambda f: f["ubicacion"] in vistos)
    sistemas = [s for s, palabras in SISTEMAS_PALABRAS.items() if any(p in t for p in palabras)]
    tipos = {normalizar(f["tipo"]): f["tipo"] for f in filas if f["tipo"]}
    tipo_visto = [orig for norm, orig in tipos.items() if len(norm) >= 5 and norm in t]
    for clave in ("patinaje", "freno", "aguja", "desmayo", "hurto", "mendicidad", "fauna"):
        if clave in t and not tipo_visto:
            tipo_visto = [orig for norm, orig in tipos.items() if clave in norm]
    if tipo_visto and not sistemas:
        agregar("tipo " + " o ".join(sorted(set(tipo_visto))[:3]) + ("…" if len(set(tipo_visto)) > 3 else ""),
                lambda f: f["tipo"] in tipo_visto)
    elif sistemas:
        agregar("sistema " + " o ".join(s.lower() for s in sistemas), lambda f: f["sistema"] in sistemas)

    cuantos = "cuant" in t
    if "cancel" in t and (cuantos or "mas" in t.split() or "mayor" in t):
        metrica = "vueltas_canceladas"
    elif "atraso" in t and (cuantos or "mas" in t.split() or "mayor" in t or "minutos" in t):
        metrica = "minutos_atraso"
    else:
        metrica = None
    if metrica is None and "atraso" in t:
        agregar("con atraso", lambda f: (f["minutos_atraso"] or 0) > 0)
    if metrica is None and "cancel" in t:
        agregar("con vueltas canceladas", lambda f: (f["vueltas_canceladas"] or 0) > 0)
    if any(p in t for p in ("incomplet", "inconsistent", "revisar", "errores", "faltan", "sin datos")):
        agregar("registros incompletos o inconsistentes", lambda f: bool(f["problemas"]))
    if not any(p in t for p in ("estrategia", "apertura", "cierre", "operacion", "todos los eventos")):
        filtros.append(lambda f: f["categoria"] != "Operación")
    else:
        entendido.append("incluye eventos de operación")
    agrupar = next(((campo, nombre) for frases, campo, nombre in AGRUPAR if any(p in t for p in frases)), None)
    recurrencia = any(p in t for p in ("recurrent", "se repite", "repetid", "3 o mas", "tres o mas"))
    return dict(filtros=filtros, entendido=entendido, metrica=metrica, agrupar=agrupar,
                recurrencia=recurrencia, cuantos=cuantos)


def _numero(v):
    texto = f"{v:,.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else f"{v:,}"
    return texto.replace(",", " ").replace(".", ",")


def responder(pregunta, filas):
    """Responde con reglas sobre el historial ya filtrado por mantenedor; devuelve frase y filas."""
    p = interpretar(pregunta, filas)
    elegidas = [f for f in filas if all(c(f) for c in p["filtros"])]
    donde = ", ".join(p["entendido"]) if p["entendido"] else "todo el historial"
    grupos = []
    if p["recurrencia"]:
        grupos = recurrentes(elegidas)
        frase = (f"{len(grupos)} {'tren o equipo tuvo' if len(grupos) == 1 else 'trenes o equipos tuvieron'} 3 o más fallas en un mismo mes ({donde})."
                 + (f" El que más: {grupos[0]['tren_equipo']} con {grupos[0]['n']} en {grupos[0]['mes']}." if grupos else ""))
        elegidas = [f for f in elegidas if any(f["tren_equipo"] == g["tren_equipo"] and f["mes"] == g["mes"] for g in grupos)]
    elif p["agrupar"]:
        campo, nombre = p["agrupar"]
        cuenta = defaultdict(lambda: dict(n=0, minutos_atraso=0.0, vueltas_canceladas=0.0))
        for f in elegidas:
            # «qué estación» no cuenta talleres, túneles ni pozos
            if f[campo] and not (campo == "ubicacion" and "estacion" in normalizar(pregunta) and not f[campo].startswith("Estación")):
                g = cuenta[f[campo]]
                g["n"] += 1
                g["minutos_atraso"] += f["minutos_atraso"] or 0
                g["vueltas_canceladas"] += f["vueltas_canceladas"] or 0
        orden = p["metrica"] or "n"
        grupos = sorted(({"grupo": k, **v} for k, v in cuenta.items()), key=lambda g: -g[orden])
        grupos = [g for g in grupos if g[orden] > 0]
        unidad = {"n": "registros", "minutos_atraso": "minutos de atraso", "vueltas_canceladas": "vueltas canceladas"}[orden]
        frase = (f"{nombre.capitalize()} con más {unidad} es {grupos[0]['grupo']}: {_numero(grupos[0][orden])} ({donde})."
                 if grupos else f"No hay {unidad} para agrupar por {nombre.split(' ', 1)[1]} ({donde}).")
    elif p["metrica"]:
        total = sum(f[p["metrica"]] or 0 for f in elegidas)
        unidad = "minutos de atraso" if p["metrica"] == "minutos_atraso" else "vueltas canceladas"
        con = [f for f in elegidas if (f[p["metrica"]] or 0) > 0]
        frase = f"Suman {_numero(total)} {unidad} en {_numero(len(con))} {'evento' if len(con) == 1 else 'eventos'} ({donde})."
        elegidas = sorted(con, key=lambda f: -(f[p["metrica"]] or 0))
    else:
        frase = f"Hay {_numero(len(elegidas))} {'registro' if len(elegidas) == 1 else 'registros'} ({donde})."
    if p["metrica"] is None and not p["agrupar"] and not p["recurrencia"] and not p["entendido"] and pregunta.strip():
        frase += " No reconocí un tren, mes, lugar, empresa ni tipo de falla en la pregunta; muestro todo."
    return dict(pregunta=pregunta, respuesta=frase, entendido=p["entendido"], total=len(elegidas),
                grupos=grupos[:20], filas=elegidas)


def ejemplos_de_preguntas(filas):
    """Preguntas que funcionan con los datos cargados, para sugerir en la página."""
    fallas = [f for f in filas if f["categoria"] != "Operación"]
    trenes = Counter((f["tren_equipo"], f["mes"]) for f in fallas
                     if f["tren_equipo"] and f["tren_equipo"].startswith("UT") and f["mes"])
    lugares = Counter(f["ubicacion"] for f in fallas if f["ubicacion"].startswith("Estación"))
    salida = ["¿Qué fallas causaron más minutos de atraso?", "¿Qué trenes tienen fallas recurrentes?"]
    if trenes:
        (tren, mes), _ = trenes.most_common(1)[0]
        salida.append(f"¿Cuántas fallas tuvo el {tren} en {MESES[int(mes[5:]) - 1]}?")
    if lugares:
        salida.append(f"¿Qué pasó en {lugares.most_common(1)[0][0]}?")
    salida.append("¿Qué registros están incompletos?")
    return salida


def fecha_legible(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return iso or ""
