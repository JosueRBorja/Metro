"""La Primera Línea de sur a norte, según su plano: estaciones en orden y los pozos y salidas de cada tramo.

Con esto cada registro se ubica en la línea: en una estación o en el túnel entre dos estaciones.
"""

import re
import unicodedata

ESTACIONES = ["Talleres y Cocheras", "Quitumbe", "Morán Valverde", "Solanda", "Cardenal de la Torre", "El Recreo",
              "La Magdalena", "San Francisco", "La Alameda", "El Ejido", "Universidad Central", "La Pradera",
              "La Carolina", "Iñaquito", "Jipijapa", "El Labrador"]

# Tramo k: entre ESTACIONES[k] y ESTACIONES[k + 1]; el 15 es el fondo de saco al norte de El Labrador.
# (tipo, número) → tramo. Tipos: B pozo de bombeo, V pozo de ventilación, S salida de emergencia, J jet de ventilación.
TRAMO_DE = {
    ("J", 1): 0,
    ("S", 1): 1, ("V", 1): 1, ("S", 2): 1, ("B", 1): 1,
    ("S", 3): 2, ("V", 2): 2, ("S", 4): 2, ("B", 2): 2,
    ("V", 3): 3, ("B", 3): 3,
    ("S", 5): 4, ("B", 4): 4, ("V", 4): 4,
    ("V", 5): 5, ("S", 7): 5, ("B", 5): 5,
    ("S", 8): 6, ("S", 15): 6, ("V", 6): 6, ("S", 9): 6, ("B", 6): 6,
    ("S", 10): 7, ("B", 7): 7, ("V", 7): 7,
    ("V", 8): 8, ("B", 8): 8,
    ("V", 9): 9, ("B", 9): 9, ("S", 11): 9,
    ("V", 10): 10,
    ("B", 10): 11, ("V", 11): 11,
    ("S", 12): 12, ("B", 11): 12, ("V", 12): 12,
    ("S", 13): 13, ("B", 12): 13, ("V", 13): 13,
    ("B", 13): 14, ("V", 14): 14,
    ("S", 14): 15,
}
NOMBRE_TIPO = {"B": "Pozo de bombeo", "V": "Pozo de ventilación", "S": "Salida de emergencia", "J": "Jet de ventilación"}
EQUIPO = re.compile(r"(pozo de bombeo|pozo de ventilacion|salida de emergencia|jet de ventilacion)\s*(\d+)")


def plano(texto):
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


_ESTACION = {plano(e): i for i, e in enumerate(ESTACIONES)}


def ubicar(ubicacion):
    """«Estación San Francisco» → ('estacion', 7); «Pozo de Bombeo 6» → ('tramo', 6, 'Pozo de bombeo 6'); otro → None."""
    t = plano(ubicacion)
    m = EQUIPO.search(t)
    if m:
        tipo = {"pozo de bombeo": "B", "pozo de ventilacion": "V", "salida de emergencia": "S", "jet de ventilacion": "J"}[m.group(1)]
        tramo = TRAMO_DE.get((tipo, int(m.group(2))))
        return ("tramo", tramo, f"{NOMBRE_TIPO[tipo]} {int(m.group(2))}") if tramo is not None else None
    t = re.sub(r"^estacion\s+", "", t)
    return ("estacion", _ESTACION[t]) if t in _ESTACION else None


def en_la_linea(filas):
    """Cuenta registros y minutos de atraso por estación y por tramo, de sur a norte; lo que no se ubica va aparte."""
    estaciones = [dict(nombre=e, n=0, minutos_atraso=0.0) for e in ESTACIONES]
    tramos = [dict(desde=ESTACIONES[k], hasta=ESTACIONES[k + 1] if k + 1 < len(ESTACIONES) else None, n=0,
                   minutos_atraso=0.0, equipos={}) for k in range(len(ESTACIONES))]
    fuera = {}
    for f in filas:
        lugar = ubicar(f.get("ubicacion"))
        atraso = f.get("minutos_atraso") or 0
        if lugar is None:
            if f.get("ubicacion"):
                fuera[f["ubicacion"]] = fuera.get(f["ubicacion"], 0) + 1
            continue
        destino = estaciones[lugar[1]] if lugar[0] == "estacion" else tramos[lugar[1]]
        destino["n"] += 1
        destino["minutos_atraso"] += atraso
        if lugar[0] == "tramo":
            destino["equipos"][lugar[2]] = destino["equipos"].get(lugar[2], 0) + 1
    for t in tramos:
        t["equipos"] = [dict(nombre=k, n=v) for k, v in sorted(t["equipos"].items(), key=lambda x: -x[1])]
    return dict(estaciones=estaciones, tramos=tramos,
                fuera=[dict(lugar=k, n=v) for k, v in sorted(fuera.items(), key=lambda x: -x[1])])
