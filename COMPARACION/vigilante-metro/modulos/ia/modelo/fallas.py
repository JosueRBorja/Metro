"""Arma la respuesta de /api/fallas: top 10 de fallas, dónde y cuándo ocurren, y su predicción.

Entrada: la lista de eventos normalizados del pipeline (un dict por orden de trabajo, con
`falla`, `ubicacion`, `fecha_falla`, `semana`, `mantenedor`, `sistema`, `clase_elemento`
y, si la hay, `descripcion`).
Salida: el bloque `top` y `backtest` del contrato. La API le agrega `modo`.
"""

from collections import Counter, defaultdict
import re
from datetime import date, datetime, timedelta, timezone

from .clasificador import SIN_CLASE, cargar_reglas, clasificar, es_generica, normalizar
from .linea import ESTACIONES, ubicar
from .predictor import backtest_dias, esperados_semana, predecir_dias

TOP = 10
QUITO = timezone(timedelta(hours=-5))  # Ecuador no cambia de hora en el año
SIN_DESCRIPCION = "Sin descripción"


def semana_de(dia):
    """Semana del Metro, de miércoles a martes (columna SEMANA EOMMT del libro).

    Es WEEKNUM(fecha; 2) del día dos días antes: el miércoles 7/10/2026 y el martes 13/10 son la 2026_41.
    """
    dia = dia - timedelta(days=2)
    enero = dia.replace(month=1, day=1)
    return f"{dia.year}_{1 + (dia.timetuple().tm_yday - 1 + enero.weekday()) // 7:02}"


def siguientes(semana, n=2):
    """Las `n` semanas que siguen a `semana` (formato AAAA_SS), cruzando el fin de año."""
    anio, numero = map(int, semana.split("_"))
    enero = date(anio, 1, 1)
    # un día dentro de la semana pedida; la semana 1 puede empezar antes del 1 de enero
    dia = max(enero, enero - timedelta(days=enero.weekday()) + timedelta(weeks=numero - 1)) + timedelta(days=2)
    resultado = []
    for _ in range(n):
        actual = semana_de(dia)
        while semana_de(dia) == actual:  # avanza hasta el primer día de la semana siguiente
            dia += timedelta(days=1)
        resultado.append(semana_de(dia))
    return resultado


def franja(fecha_iso):
    """Bloque de 3 horas de la hora local de Quito, por ejemplo «06-09» (de 6:00 a 8:59)."""
    try:
        momento = datetime.fromisoformat(str(fecha_iso))
    except ValueError:
        return None
    if momento.tzinfo:  # una hora en otra zona (por ejemplo UTC) se pasa a la de Quito
        momento = momento.astimezone(QUITO)
    inicio = momento.hour - momento.hour % 3
    return f"{inicio:02}-{inicio + 3:02}"


def tendencia(conteos):
    """Compara la segunda mitad del periodo con la primera. Más de 25 % de diferencia cuenta como cambio."""
    if len(conteos) < 2:
        return "estable"
    mitad = len(conteos) // 2
    antes = sum(conteos[:mitad]) / mitad
    despues = sum(conteos[mitad:]) / (len(conteos) - mitad)
    if despues > antes * 1.25 and despues - antes >= 0.5:
        return "creciente"
    if despues < antes * 0.8 and antes - despues >= 0.5:
        return "decreciente"
    return "estable"


# palabras que el libro usa indistintamente para la misma falla: «Falla de impresora» = «Falla de impresión»
SINONIMOS = {"impresora": "impresion"}


def _base(texto):
    texto = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", normalizar(texto))).strip()
    texto = re.sub(r"^fall[ao] (de )?", "falla ", texto)
    return " ".join(SINONIMOS.get(p, p) for p in texto.split())


# La misma falla escrita con otras palabras en el libro → el nombre con que se muestra.
# Solo equivalencias revisadas: no se juntan nombres por parecerse («Fallo comunicación SCE» ≠ «… SIV»).
EQUIVALENTES = {
    "CT Monedas trabadas": "Monedas trabadas",
    "Error en impresión": "Falla de impresión",
    "Sin comunicación": "Falla de comunicación",
    "Fallo tetra": "Fallo TETRA",
    "Fallo TETRA en tren": "Fallo TETRA",
    "Averia en pantalla": "Falla de pantalla",
    "No lee QR": "Falla de lector QR",
    "No lee NFC": "Falla de lector NFC",
    # el libro la registra con los dos nombres; el detalle de la descripción conserva el «fallo fatal ATC»
    "Fallo fatal ATC / Sin conexión ATP": "Fallo sin conexión ATP",
}
_CANONICO = {_base(k): _base(v) for k, v in EQUIVALENTES.items()}
NOMBRES = {_base(v): v for v in EQUIVALENTES.values()}


def clave(texto):
    """Misma falla aunque cambien mayúsculas, tildes, signos, espacios, el arranque o la forma de decirla:
    «Fallo  ATO.» = «falla ato», «Fallo ventilación» = «Falla de ventilación», «CT Monedas trabadas» = «Monedas trabadas»."""
    b = _base(texto)
    return _CANONICO.get(b, b)


def rotulo(k, variantes):
    """Cómo se muestra un grupo: el nombre fijado para la equivalencia o la forma más frecuente."""
    return NOMBRES.get(k) or variantes.most_common(1)[0][0]


def por_clave(textos):
    """Cuenta textos agrupando sus variantes de escritura; cada grupo se nombra con `rotulo`."""
    grupos = defaultdict(Counter)
    for t in textos:
        grupos[clave(t)][t] += 1
    return Counter({rotulo(k, c): sum(c.values()) for k, c in grupos.items()})


def unificar(textos):
    """{texto como vino: nombre único de su grupo}, para renombrar registros sueltos."""
    grupos = defaultdict(Counter)
    for t in textos:
        grupos[clave(t)][t] += 1
    return {t: rotulo(k, c) for k, c in grupos.items() for t in c}


# siglas del circuito de vía, de sur a norte: «CVEJ102» es un circuito de El Ejido
SIGLAS = dict(QU="Quitumbe", MV="Morán Valverde", SO="Solanda", CA="Cardenal de la Torre", RE="El Recreo",
              MA="La Magdalena", SF="San Francisco", AL="La Alameda", EJ="El Ejido", UC="Universidad Central",
              PR="La Pradera", LC="La Carolina", IN="Iñaquito", JI="Jipijapa", LA="El Labrador")
CIRCUITO = re.compile(r"\bCV([A-Z]{2})\d{3}\b")


def estacion(evento):
    """Dónde pasó. Las fallas de los trenes vienen registradas en «Talleres y Cocheras», pero su descripción
    trae el circuito de vía donde ocurrió: «Sin conexión ATP UT-05 CVEJ102…» pasó en El Ejido."""
    ubicacion = re.sub(r"\s+", " ", str(evento.get("ubicacion") or "")).strip()
    lugar = ubicar(ubicacion)
    if lugar and lugar[0] == "estacion" and lugar[1] > 0:
        return f"Estación {ESTACIONES[lugar[1]]}"
    m = CIRCUITO.search(str(evento.get("descripcion") or ""))
    if m and m.group(1) in SIGLAS:
        return f"Estación {SIGLAS[m.group(1)]}"
    if ubicacion.isupper():  # «TÚNEL» → «Túnel», «POZO DE BOMBEO 6» → «Pozo de bombeo 6»
        ubicacion = re.sub(r"\b(Y|De|Del|La|El)\b", lambda x: x.group(0).lower(), ubicacion.title())
        ubicacion = ubicacion[0].upper() + ubicacion[1:]
    return ubicacion or "Sin ubicación"


# el «qué pasó» termina donde empiezan el tren, el circuito, la hora o los datos del registro
CORTE = re.compile(r"\bUT\s*-?\s*\d|\bCV[A-Z]{2}\d|\U0001F539|\bInf\.?\s*adicional|\bOPT\b|\bSe\b|\bNombre\b|\bAV\b\.?|\bAGE\b|\bInforma\b|•|\bEquipo\b|\bEstaci[oó]n\b|\bBuen[oa]s\b|[,;:(]"
                   r"|\s[-–]\s|\b\d{1,2}:\d{2}", re.I)
VACIAS = {"de", "del", "con", "la", "el", "en", "y", "a"}


def _llave(texto):
    """«Error de software ATP» = «Fallo Software ATP»: sin el arranque ni palabras vacías."""
    t = re.sub(r"^(falla|error)( (de|en))? ", "", _base(texto))
    # sin números ni plurales: «Alarmas bombas … Bomba fecal 01» = «Alarma de bombas … bomba fecal 1»
    return " ".join(p[:-1] if len(p) > 3 and p.endswith("s") else p
                    for p in t.split() if p not in VACIAS and not p.isdigit())


def detalle(evento, nombre=None):
    """El tipo de problema que cuenta la descripción, para abrir una falla amplia: «Fallo ATO» se divide en
    «Error comunicación ATO-WATO», «Orden de salida ATO no recibida»… None si la descripción solo repite la falla."""
    texto = re.sub(r"\s+", " ", str(evento.get("descripcion") or "")).strip()
    texto = CORTE.split(texto, 1)[0].strip(" .-–")
    # «No imprime QR No imprime el primer QR…»: si arranca con el nombre de la falla, el detalle es lo que sigue
    palabras, inicio = texto.split(), normalizar(nombre or evento.get("falla") or "").split()
    if inicio and [normalizar(p) for p in palabras[:len(inicio)]] == inicio and len(palabras) > len(inicio):
        resto = " ".join(palabras[len(inicio):]).lstrip(" .-–")
        resto = re.sub(r"^(en|de|por|con|el|la)\s+", "", resto, flags=re.I)
        texto = resto[:1].upper() + resto[1:]
    # sin conectores sueltos al final ni la frase dicha dos veces («Escalera 2 inoperativa Escalera 2 inoperativa»)
    texto = re.sub(r"(\s+(en|de|del|con|y|por|a))+$", "", texto, flags=re.I)
    mitad = texto.split()
    if len(mitad) % 2 == 0 and mitad[:len(mitad) // 2] == mitad[len(mitad) // 2:]:
        texto = " ".join(mitad[:len(mitad) // 2])
    if len(texto) < 4 or _llave(texto) in ("", _llave(nombre or evento.get("falla") or "")):
        return None
    return texto[:70]


def ejemplo(descripcion):
    """La descripción para leerla en la página: sin el nombre de quien reporta y con separadores legibles."""
    t = re.sub(r"Nombre\s+AGE\s*:[^\U0001F539]*", "", str(descripcion or ""), flags=re.I)
    t = re.sub(r"\s*\U0001F539\s*", " · ", t)
    t = re.sub(r"(\s*·)+", " ·", re.sub(r"\s+", " ", t)).strip(" ·")
    return t if len(t) <= 180 else t[:177].rstrip() + "…"


def por_detalle(filas, nombre=None, top=5):
    """Cuántos avisos de una falla cuentan cada tipo de problema; cada grupo con su forma más frecuente."""
    grupos = defaultdict(Counter)
    for e in filas:
        d = detalle(e, nombre)
        if d:
            grupos[_llave(d)][d] += 1
    conteo = Counter({c.most_common(1)[0][0]: sum(c.values()) for c in grupos.values()})
    # un detalle visto una sola vez suele ser un error de tipeo: no abre la falla
    return [dict(detalle=d, n=n) for d, n in conteo.most_common(top) if n > 1]


def filtrar(eventos, falla=None, lugar=None, semana=None, desde=None, hasta=None):
    """Los eventos que cumplen todos los filtros dados; uno vacío no filtra. Fechas en AAAA-MM-DD, inclusive."""
    k = clave(falla) if falla else None
    def pasa(e):
        dia = str(e.get("fecha_falla") or "")[:10]
        return ((k is None or clave(e.get("falla") or "") == k)
                and (not lugar or estacion(e) == lugar)
                and (not semana or e.get("semana") == semana)
                and (not desde or (dia and dia >= desde))
                and (not hasta or (dia and dia <= hasta)))
    return [e for e in eventos if pasa(e)]


def opciones(eventos):
    """Lo que se puede elegir en los filtros: fallas de más a menos avisos, estaciones de sur a norte, semanas y fechas."""
    nombres = unificar(e.get("falla") or "" for e in eventos)
    fallas = Counter(nombres[e.get("falla") or ""] for e in eventos if e.get("falla"))
    lugares = Counter(estacion(e) for e in eventos)
    orden = {f"Estación {n}": i for i, n in enumerate(ESTACIONES)}
    dias = sorted(str(e.get("fecha_falla") or "")[:10] for e in eventos if e.get("fecha_falla"))
    return dict(
        fallas=[dict(falla=f, n=n) for f, n in fallas.most_common()],
        estaciones=[dict(estacion=u, n=lugares[u]) for u in sorted(lugares, key=lambda u: (orden.get(u, 99), u))],
        semanas=sorted({e["semana"] for e in eventos if e.get("semana")}),
        desde=dias[0] if dias else None, hasta=dias[-1] if dias else None)


def etiqueta(evento, reglas):
    """Nombre con que se agrupa la falla. Las genéricas se separan por su clase:
    «Infraestructura» a secas mezclaría puertas, goteras y fisuras en una sola fila."""
    falla = str(evento.get("falla") or "").strip() or SIN_DESCRIPCION
    if not es_generica(evento):
        return falla
    clase = clasificar(evento, reglas)
    detalle = "sin clase" if clase == SIN_CLASE else clase.lower()
    return f"{falla}: {detalle}"


def semanas_incompletas(eventos, semanas):
    """Semanas de los bordes que el corte del libro deja a medias.

    Las semanas van de miércoles a martes, como el corte del Metro: un libro completo empieza un
    miércoles y termina un martes. Si empieza o termina otro día, esa semana del borde queda a medias.
    """
    fechas = [f for f in (str(e.get("fecha_falla") or "")[:10] for e in eventos) if f]
    if len(semanas) < 3 or not fechas:
        return []
    try:
        primero, ultimo = date.fromisoformat(min(fechas)), date.fromisoformat(max(fechas))
    except ValueError:
        return []
    fuera = []
    if semana_de(primero) == semanas[0] and primero.weekday() != 2:
        fuera.append(semanas[0])
    if semana_de(ultimo) == semanas[-1] and ultimo.weekday() != 1:
        fuera.append(semanas[-1])
    return fuera


def calendario_diario(eventos):
    """Todos los días del libro, del primero al último, aunque alguno no tenga avisos."""
    fechas = set()
    for e in eventos:
        try:
            fechas.add(date.fromisoformat(str(e.get("fecha_falla") or "")[:10]))
        except ValueError:
            pass
    if not fechas:
        return []
    primero, ultimo = min(fechas), max(fechas)
    return [primero + timedelta(days=i) for i in range((ultimo - primero).days + 1)]


def resumen_fallas(eventos, mantenedor="TODOS", calibracion=None, top=TOP):
    """Calcula el bloque de la sección 2 para un mantenedor (o TODOS)."""
    reglas = cargar_reglas(calibracion)
    # todas las semanas del lote, para que las series de cada mantenedor queden alineadas
    semanas = sorted({e["semana"] for e in eventos})
    # una semana a medias parece una caída de avisos: no entra en la serie, la tendencia ni la predicción
    incompletas = semanas_incompletas(eventos, semanas)
    # se predice desde la semana que sigue a la última del libro, aunque esa esté a medias
    futuras = siguientes(semanas[-1]) if semanas else []
    semanas = [s for s in semanas if s not in incompletas]
    elegidos = [e for e in eventos if mantenedor == "TODOS" or e.get("mantenedor") == mantenedor]

    grupos, nombres = defaultdict(list), defaultdict(Counter)
    for e in elegidos:
        nombre = etiqueta(e, reglas)
        grupos[clave(nombre)].append(e)
        nombres[clave(nombre)][nombre] += 1
    # cada grupo se muestra con la forma de escribirlo más frecuente
    grupos = {rotulo(k, nombres[k]): filas for k, filas in grupos.items()}

    series = {
        falla: [Counter(e["semana"] for e in filas)[s] for s in semanas]
        for falla, filas in grupos.items()
    }
    # la predicción usa días: así entran también las semanas que el corte deja a medias
    dias = calendario_diario(eventos)
    diarias = {
        falla: [Counter(str(e.get("fecha_falla") or "")[:10] for e in filas)[d.isoformat()] for d in dias]
        for falla, filas in grupos.items()
    }

    fichas = []
    for falla, filas in grupos.items():
        conteos = series[falla]
        clases = Counter(clasificar(e, reglas) for e in filas)
        ubicaciones = Counter(estacion(e) for e in filas)
        franjas = Counter(f for f in (franja(e.get("fecha_falla")) for e in filas) if f)
        fichas.append(dict(
            falla=falla,
            clase_elemento=clases.most_common(1)[0][0],
            n=len(filas),
            serie=[dict(semana=s, n=c) for s, c in zip(semanas, conteos)],
            por_ubicacion=[dict(ubicacion=u, n=n) for u, n in ubicaciones.most_common(5)],
            por_franja_horaria=[dict(franja=f, n=n) for f, n in sorted(franjas.items())],
            prediccion=[dict(semana=s, p_ocurrencia=round(p, 4)) for s, p in zip(futuras, predecir_dias(diarias[falla]))],
            esperados=round(esperados_semana(diarias[falla]), 2),
            tendencia=tendencia(conteos),
            detalles=por_detalle(filas, falla),
            ejemplos=[ejemplo(e.get("descripcion")) for e in sorted(
                filas, key=lambda e: str(e.get("fecha_falla") or ""), reverse=True)[:3] if e.get("descripcion")],
        ))
    fichas.sort(key=lambda f: (-f["n"], f["falla"]))

    prueba = backtest_dias(diarias)
    for resultados in (prueba, prueba["segunda_semana"]):
        for corte in resultados["cortes"]:
            corte["fecha"] = dias[corte.pop("indice")].isoformat()
    prueba.update(semana_evaluada=None, dias=len(dias))
    return dict(mantenedor=mantenedor, top=fichas[:top], backtest=prueba, semanas_incompletas=incompletas)
