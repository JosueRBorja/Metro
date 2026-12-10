"""Nombres en palabras simples para las fallas con siglas (ATP, ATO, ATC, API, SIV, TETRA).

El nombre sale de lo que la persona escribió en la descripción: «Fallo ATO» con la descripción
«Orden de salida ATO no recibida» pasa a «El tren no recibe la orden de salida». Si la descripción
no dice nada reconocible, se usa el nombre simple de la falla registrada.
El nombre original queda en `falla_registrada`.
"""

import re

from .clasificador import normalizar

# (lo que dice la descripción, nombre simple); se prueban en orden y gana la primera
POR_DESCRIPCION = [
    (r"fallo fatal atc", "Falla grave del control del tren"),
    (r"concentrador", "Recarga sin conexión al sistema central"),
    (r"software atp", "Error del software de señalización del tren"),
    (r"freno de servicio", "El tren frena solo"),
    (r"boton\w* (de )?arranque", "Botones de arranque automático apagados"),
    (r"orden de salida", "El tren no recibe la orden de salida"),
    (r"parada (larga|corta)", "El tren no se detiene en su marca del andén"),
    (r"modo de operacion ato no disponible", "Conducción automática no disponible"),
    (r"comunicacion\w* ato|wato", "Se corta la comunicación de la conducción automática"),
    (r"sin+ conexion (con )?atp", "El tren pierde conexión con la señalización"),
]

# si la descripción no ayuda, según la falla registrada
POR_FALLA = [
    (r"sin conexion atp|fallo fatal atc", "El tren pierde conexión con la señalización"),
    (r"software atp", "Error del software de señalización del tren"),
    (r"\bato\b", "Falla de la conducción automática"),
    (r"tacometro atc", "Falla del medidor de velocidad del tren"),
    (r"\batc\b", "Falla grave del control del tren"),
    (r"concentrador.*api", "Recarga sin conexión al sistema central"),
    (r"teleindicador siv", "Pantalla de información al pasajero apagada"),
    (r"\bsiv\b", "Falla de la información al pasajero"),
    (r"\btetra\b", "Falla de la radio del tren"),
]

FAMILIA = re.compile(r"\b(atp|ato|atc|api|siv|tetra)\b")


def nombre_simple(falla, descripcion=""):
    """El nombre en palabras simples, o None si la falla no lleva siglas de esta lista."""
    f = re.sub(r"\s+", " ", normalizar(falla or ""))
    if not FAMILIA.search(f):
        return None
    d = re.sub(r"\s+", " ", normalizar(descripcion or ""))
    for patron, nombre in POR_DESCRIPCION:
        if re.search(patron, d):
            return nombre
    for patron, nombre in POR_FALLA:
        if re.search(patron, f):
            return nombre
    return None


def simplificar(eventos):
    """Cambia el nombre de las fallas con siglas por su nombre simple; guarda el original."""
    for e in eventos:
        nuevo = nombre_simple(e.get("falla"), e.get("descripcion"))
        if nuevo and nuevo != e.get("falla"):
            e.setdefault("falla_registrada", e.get("falla"))
            e["falla"] = nuevo
    return eventos
