"""Asigna la clase de elemento de cada falla.

En el libro del Metro, la mayoría de las fallas ya tienen un nombre específico («Monedas
trabadas», «Fallo ATO») y la columna «Clase elemento» repite ese nombre. Solo las fallas
genéricas («Infraestructura») traen una categoría de verdad («PUERTAS, CERRADURAS Y
ACCESOS»), y cuando el operador no la eligió queda como «Otra falla». Por eso:

- una falla específica toma como clase su sistema (SIR, señalización ferroviaria…);
- una falla genérica conserva la categoría que puso el Metro;
- si no la tiene, se busca en su descripción cada palabra clave de cada categoría.
"""

import json
import re
import unicodedata
from pathlib import Path

SIN_CLASE = "SIN_CLASE"
SEMILLA = Path(__file__).with_name("palabras_clave.json")
GENERICAS = {"infraestructura", "otra falla", ""}  # nombres de falla que no dicen qué falló


def normalizar(texto):
    """Minúsculas y sin tildes, para que «Filtración» y «filtracion» coincidan."""
    descompuesto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).casefold().strip()


def cargar_reglas(calibracion=None):
    """Toma las palabras clave de la calibración; si no trae, usa las del módulo."""
    reglas = (calibracion or {}).get("palabras_clave")
    if not reglas:
        reglas = json.loads(SEMILLA.read_text(encoding="utf-8"))
    return {
        clase: [normalizar(p) for p in palabras]
        for clase, palabras in reglas.items()
        if not clase.startswith("_") and palabras
    }


def es_generica(evento):
    return normalizar(evento.get("falla")) in GENERICAS


def palabras(texto):
    """Palabras del texto normalizado, sin signos: «Puerta,rota.» → ["puerta", "rota"]."""
    return re.findall(r"[a-z0-9]+", normalizar(texto))


def distancia(a, b):
    """Ediciones (borrar, cambiar, agregar o invertir dos letras) para pasar de a a b."""
    previa, fila = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nueva = [i]
        for j, y in enumerate(b, 1):
            d = min(fila[j] + 1, nueva[j - 1] + 1, fila[j - 1] + (x != y))
            if previa and i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                d = min(d, previa[j - 2] + 1)
            nueva.append(d)
        previa, fila = fila, nueva
    return fila[-1]


def parecida(clave, palabra):
    """La palabra del texto es la clave, su plural o derivado («puertas»), o la clave mal tipeada.

    Solo se toleran errores en claves de 6 letras o más y si coincide la primera letra:
    en palabras cortas un error cambia el sentido («malla» → «falla», «techo» → «hecho»).
    """
    if palabra.startswith(clave):
        return True
    if len(clave) < 6 or palabra[:1] != clave[:1]:
        return False
    tolerancia = 2 if len(clave) >= 9 else 1
    return any(distancia(clave, palabra[:n]) <= tolerancia
               for n in range(len(clave) - 1, len(clave) + 2) if n <= len(palabra))


def menciones(clave, texto):
    """Cuántas veces aparece la clave (una o varias palabras seguidas) en la lista de palabras del texto."""
    partes = palabras(clave)
    return sum(all(parecida(p, t) for p, t in zip(partes, texto[i:i + len(partes)]))
               for i in range(len(texto) - len(partes) + 1))


def por_palabras(texto, reglas):
    """La categoría cuyas palabras clave se mencionan más veces; en empate, la primera de las reglas."""
    texto = palabras(texto)
    mejor, aciertos = SIN_CLASE, 0
    for clase, claves in reglas.items():
        n = sum(menciones(p, texto) for p in claves)
        if n > aciertos:
            mejor, aciertos = clase, n
    return mejor


def clasificar(evento, reglas):
    """Devuelve la clase del evento (ver la explicación al inicio del archivo)."""
    if not es_generica(evento):
        return str(evento.get("sistema") or "").strip() or SIN_CLASE
    categorias = {normalizar(c): c for c in reglas}
    # el pipeline deja la clase del libro en `clase_elemento_origen`
    origen = normalizar(evento.get("clase_elemento_origen") or evento.get("clase_elemento"))
    if origen in categorias:
        return categorias[origen]
    return por_palabras(f'{evento.get("falla") or ""} {evento.get("descripcion") or ""}', reglas)
