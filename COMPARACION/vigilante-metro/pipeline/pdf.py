"""Lector mínimo de PDF con la biblioteca estándar: texto con su posición y las tablas por sus bordes.

Sirve para los PDF que exporta una hoja de cálculo, como el Informe Diario de Operaciones: fuentes
con tabla ToUnicode y flujos FlateDecode. No lee PDF escaneados (son imágenes) ni cifrados.
"""

from bisect import bisect_right
from collections import defaultdict
import re
import zlib

TOKEN = re.compile(rb'<[0-9A-Fa-f\s]*>|\((?:\\.|[^\\)])*\)|\[|\]|/[^\s/\[\]<>()]+|[-+]?\d*\.?\d+|[A-Za-z*\'"]+')
NUMERO = re.compile(rb'[-+]?\d*\.?\d+')


def _objetos(datos):
    return {int(m.group(1)): m.group(2) for m in re.finditer(rb'(\d+) 0 obj(.*?)endobj', datos, re.S)}


def _flujo(objeto):
    m = re.search(rb'stream\r?\n(.*?)\r?\nendstream', objeto, re.S)
    if not m:
        return b''
    return zlib.decompress(m.group(1)) if b'FlateDecode' in objeto[:m.start()] else m.group(1)


def _ref(objeto, clave):
    m = re.search(rb'/' + clave + rb'\s*(\d+) 0 R', objeto)
    return int(m.group(1)) if m else None


def _unicode(cmap):
    tabla = {}
    for bloque in re.findall(rb'beginbfchar(.*?)endbfchar', cmap, re.S):
        for codigo, u in re.findall(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', bloque):
            tabla[int(codigo, 16)] = bytes.fromhex(u.decode()).decode('utf-16-be')
    for bloque in re.findall(rb'beginbfrange(.*?)endbfrange', cmap, re.S):
        for a, z, u in re.findall(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', bloque):
            for k in range(int(a, 16), int(z, 16) + 1):
                tabla[k] = chr(int(u, 16) + k - int(a, 16))
    return tabla


def _fuentes(objetos, pagina):
    recursos = objetos.get(_ref(pagina, rb'Resources'), pagina)
    ref = _ref(recursos, rb'Font')
    dic = objetos.get(ref, b'') if ref else (re.search(rb'/Font\s*<<(.*?)>>', recursos, re.S) or [b'', b''])[1]
    fuentes = {}
    for nombre, numero in re.findall(rb'/(\w+)\s+(\d+) 0 R', dic):
        fuente = objetos[int(numero)]
        primero = re.search(rb'/FirstChar\s+(\d+)', fuente)
        anchos = re.search(rb'/Widths\s*\[([^\]]*)\]', fuente, re.S)
        cmap = _ref(fuente, rb'ToUnicode')
        fuentes[nombre] = (_unicode(_flujo(objetos[cmap])) if cmap else {},
                           int(primero.group(1)) if primero else 0,
                           [float(a) for a in anchos.group(1).split()] if anchos else [])
    return fuentes


def paginas(ruta):
    """Por página: glifos (x, y, carácter, ancho) y rayas (x0, y0, x1, y1) en puntos."""
    with open(ruta, 'rb') as f:
        datos = f.read()
    if not datos.startswith(b'%PDF'):
        raise ValueError('El archivo no es un PDF')
    if b'/Encrypt' in datos:
        raise ValueError('El PDF está protegido')
    objetos = _objetos(datos)
    for _, pagina in sorted(objetos.items()):
        if not re.search(rb'/Type\s*/Page\b', pagina):
            continue
        fuentes = _fuentes(objetos, pagina)
        contenido = re.search(rb'/Contents\s*(?:\[([^\]]*)\]|(\d+) 0 R)', pagina)
        refs = re.findall(rb'(\d+) 0 R', contenido.group(1)) if contenido and contenido.group(1) else (
            [contenido.group(2)] if contenido else [])
        flujo = b'\n'.join(_flujo(objetos[int(r)]) for r in refs)
        glifos, rayas, pila = [], [], []
        fuente, tam, x, y, px, py = None, 1.0, 0.0, 0.0, 0.0, 0.0
        for t in TOKEN.findall(flujo):
            if t in (b'Td', b'TD') and len(pila) >= 2:
                x, y = x + pila[-2], y + pila[-1]
            elif t == b'Tm' and len(pila) >= 2:
                x, y = pila[-2], pila[-1]
            elif t == b'BT':
                x = y = 0.0
            elif t == b'Tf' and len(pila) >= 2:
                fuente, tam = fuentes.get(pila[-2][1:]), pila[-1]
            elif t in (b'Tj', b'TJ') and fuente:
                tabla, primero, anchos = fuente
                partes = pila[pila.index('[') + 1:] if t == b'TJ' and '[' in pila else pila[-1:]
                for parte in partes:
                    if isinstance(parte, float):
                        x -= parte / 1000 * tam
                        continue
                    for codigo in parte if isinstance(parte, bytes) else b'':
                        i = codigo - primero
                        ancho = (anchos[i] if 0 <= i < len(anchos) else 500) / 1000 * tam
                        glifos.append((x, y, tabla.get(codigo, chr(codigo)), ancho))
                        x += ancho
            elif t == b'm' and len(pila) >= 2:
                px, py = pila[-2], pila[-1]
            elif t == b'l' and len(pila) >= 2:
                rayas.append((px, py, pila[-2], pila[-1]))
                px, py = pila[-2], pila[-1]
            # los operandos se apilan hasta el operador siguiente
            if t == b'[':
                pila.append('[')
            elif t.startswith(b'<'):
                pila.append(bytes.fromhex(re.sub(rb'\s', b'', t[1:-1]).decode()))
            elif t.startswith(b'('):
                pila.append(re.sub(rb'\\(.)', rb'\1', t[1:-1]))
            elif t.startswith(b'/'):
                pila.append(t)
            elif NUMERO.fullmatch(t):
                pila.append(float(t))
            elif t != b']':
                pila = []
        yield glifos, rayas


def _agrupar(valores, tolerancia=0.8):
    grupos = []
    for v in sorted(valores):
        if grupos and v - grupos[-1][-1] <= tolerancia:
            grupos[-1].append(v)
        else:
            grupos.append([v])
    return [sum(g) / len(g) for g in grupos]


def _texto(glifos):
    """Texto de una celda: renglones de arriba abajo, unidos con un espacio."""
    renglones = defaultdict(list)
    for x, y, c, a in glifos:
        renglones[round(y)].append((x, c, a))
    partes = []
    for y in sorted(renglones, reverse=True):
        linea, fin = '', None
        for x, c, a in sorted(renglones[y]):
            if fin is not None and x - fin > 1.2:
                linea += ' '
            linea += c
            fin = x + a
        partes.append(linea)
    return re.sub(r'\s+', ' ', ' '.join(partes)).strip()


def tablas(ruta):
    """Por página, las filas que delimitan las rayas; cada fila es la lista de textos de sus celdas."""
    for glifos, rayas in paginas(ruta):
        horizontales = [r for r in rayas if abs(r[1] - r[3]) < 0.5]
        verticales = [r for r in rayas if abs(r[0] - r[2]) < 0.5]
        if not horizontales or not verticales:
            yield []
            continue
        izquierda = min(min(r[0], r[2]) for r in horizontales)
        derecha = max(max(r[0], r[2]) for r in horizontales)
        # una fila de tabla va de borde a borde
        ys = sorted(_agrupar(r[1] for r in horizontales
                             if min(r[0], r[2]) <= izquierda + 2 and max(r[0], r[2]) >= derecha - 2), reverse=True)
        filas = []
        for arriba, abajo in zip(ys, ys[1:]):
            medio = (arriba + abajo) / 2
            xs = _agrupar(r[0] for r in verticales if min(r[1], r[3]) <= medio <= max(r[1], r[3]))
            if len(xs) < 2:
                continue
            celdas = defaultdict(list)
            for g in glifos:
                columna = bisect_right(xs, g[0] + g[3] / 2) - 1
                if abajo < g[1] < arriba and 0 <= columna < len(xs) - 1:
                    celdas[columna].append(g)
            filas.append([_texto(celdas[c]) for c in range(len(xs) - 1)])
        yield filas


def texto(ruta):
    """Todo el texto, página por página, en renglones de arriba abajo."""
    return '\n'.join(_texto(glifos) for glifos, _ in paginas(ruta))
