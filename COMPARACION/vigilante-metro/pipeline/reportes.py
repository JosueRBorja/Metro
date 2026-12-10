"""Exporta frecuencias semanales por sistema y prioridad."""

from collections import Counter
import os
from pathlib import Path

from openpyxl import Workbook

from pipeline.eventos import ROOT, cargar, guardar, leer_calibracion
from pipeline.formato import FONDO_PREDICCION, encabezado_excel, filas_excel, nota_excel


SISTEMAS_MEX = (
    'ENERGÍA', 'INFRAESTRUCTURA', 'MATERIAL RODANTE',
    'SEÑALIZACIÓN FERROVIARIA', 'TELECOMUNICACIONES',
)
SISTEMAS = tuple(f'{nombre}_MEX' for nombre in SISTEMAS_MEX) + (
    'ELECTROMECÁNICA_MEX', 'MIN', 'SIR',
)
HOJAS = {
    'ALTA': 'ALTA', 'MEDIA': 'MEDIA', 'BAJA': 'BAJA',
    'MANTENIMIENTO': 'REQ_MANTENIMIENTO', 'TOTAL': None,
}


def sistema_reporte(evento, electromecanica, telecomunicaciones=()):
    sistema = evento['sistema'].strip().upper()
    organizacion = evento.get('organizacion', '')
    if sistema == 'SIR' or organizacion == 'SIR':
        return 'SIR'
    if sistema in electromecanica or sistema == 'ELECTROMECÁNICA':
        return 'ELECTROMECÁNICA_MEX'
    if sistema in telecomunicaciones:
        return 'TELECOMUNICACIONES_MEX'
    if sistema == 'MIN' or organizacion == 'MIN':
        return 'MIN'
    if sistema in SISTEMAS_MEX:
        return f'{sistema}_MEX'
    return None


def grupos_por_sistema(eventos, config):
    electromecanica = set(config['reportes']['electromecanica_provisional'])
    telecomunicaciones = set(config['reportes'].get('telecomunicaciones_provisional', ()))
    grupos = {sistema: [] for sistema in SISTEMAS}
    sin_grupo = 0
    for evento in eventos:
        sistema = sistema_reporte(evento, electromecanica, telecomunicaciones)
        if sistema is None:
            sin_grupo += 1
        else:
            grupos[sistema].append(evento)
    return grupos, sin_grupo


def calendario(eventos):
    from modulos.ia.modelo.fallas import semanas_incompletas, siguientes

    semanas = sorted({e['semana'] for e in eventos})
    parciales = {e['semana'] for e in eventos if e.get('semana_parcial')}
    if not parciales:
        parciales.update(semanas_incompletas(eventos, semanas))
    return semanas, parciales, siguientes(semanas[-1]) if semanas else []


def analizar_fallas(eventos, config, fechas):
    from modulos.ia.modelo import cargar_reglas, resumen_fallas
    from modulos.ia.modelo.fallas import clave, etiqueta, tendencia

    semanas, parciales, futuras = fechas
    resultado = resumen_fallas(eventos, 'TODOS', config, top=len(eventos))
    reglas = cargar_reglas(config)
    grupos = {}
    for evento in eventos:
        grupos.setdefault(clave(etiqueta(evento, reglas)), []).append(evento)
    for ficha in resultado['top']:
        filas = grupos[clave(ficha['falla'])]
        conteos = Counter(e['semana'] for e in filas)
        historia = [conteos[s] for s in semanas if s not in parciales]
        ficha['conteos'] = conteos
        ficha['tendencia'] = tendencia(historia) if historia else 'Sin semanas completas'
        # la predicción y los avisos esperados son los mismos que muestra la página
        ficha.setdefault('esperados', None)
        horas = [e['fecha_falla'] for e in filas if e.get('fecha_falla')]
        ficha['primera'] = min(horas, default='')
        ficha['ultima'] = max(horas, default='')
    return resultado['top']


def franja_local(franja):
    if not franja:
        return 'Sin franja'
    inicio, fin = franja.split('-')
    return f'{int(inicio)}:00 a {int(fin)}:00'


def fecha_corta(iso):
    """«2026-10-07T22:28:00-05:00» → «2026-10-07 22:28» (ya está en hora de Quito)."""
    return iso[:16].replace('T', ' ')


def agregar_texto(hoja, valores):
    hoja.append(valores)
    for celda in hoja[hoja.max_row]:
        if celda.data_type == 'f':
            celda.data_type = 's'


def escribir_predicciones(ruta, grupos, fechas):
    semanas, parciales, futuras = fechas
    libro = Workbook()
    libro.remove(libro.active)
    etiqueta = ', '.join(sorted(parciales)) or 'ninguna'
    nota = f'Semanas de miércoles a martes, como la SEMANA EOMMT del Metro. Semanas parciales: {etiqueta}.'
    for nombre, fichas in grupos.items():
        hoja = libro.create_sheet(nombre)
        agregar_texto(hoja, ['Semana', *(f['falla'] for f in fichas)])
        for semana in semanas:
            hoja.append([semana, *(f['conteos'][semana] for f in fichas)])
        filas_excel(hoja, formato='0')
        pronostico = hoja.max_row + 1
        for s in futuras:
            # como en el ejemplo del reto, la fila _p lleva los avisos esperados; la probabilidad va abajo
            hoja.append([f'{s}_p', *(f['esperados'] for f in fichas)])
        filas_excel(hoja, desde=pronostico, formato='0.0', fondo=FONDO_PREDICCION)
        probabilidad = hoja.max_row + 1
        for s in futuras:
            hoja.append([f"Probabilidad_sem{int(s.split('_')[1])} (%)",
                         *(next((p['p_ocurrencia'] for p in f['prediccion'] if p['semana']==s), None)
                           for f in fichas)])
        filas_excel(hoja, desde=probabilidad, formato='0%', fondo=FONDO_PREDICCION, negrita=True)
        encabezado_excel(hoja, ancho_columna=17, ancho_primera=26)
        if not fichas:
            hoja.append(['Sin avisos para esta prioridad.'])
        nota_excel(hoja, nota)
        nota_excel(hoja, 'Filas celestes: avisos esperados (_p) y probabilidad de que la falla aparezca esa semana.')

    from modulos.ia.modelo.incidentes import lugar

    hoja = libro.create_sheet('ANÁLISIS')
    hoja.append(['Falla', 'Avisos', 'Ubicación principal', 'Franja principal (Quito)',
                 'Primera fecha', 'Última fecha', 'Tendencia',
                 *(f"Probabilidad sem. {int(s.split('_')[1])}" for s in futuras)])
    for f in grupos['TOTAL'][:10]:
        ubicacion = max(f['por_ubicacion'], key=lambda u: u['n'], default={})
        franja = max(f['por_franja_horaria'], key=lambda h: h['n'], default={})
        prob = {p['semana']:p['p_ocurrencia'] for p in f['prediccion']}
        agregar_texto(hoja, [f['falla'], f['n'], lugar(ubicacion.get('ubicacion')) or 'Sin ubicación',
            franja_local(franja.get('franja')), fecha_corta(f['primera']), fecha_corta(f['ultima']), f['tendencia'],
            *(prob.get(s) for s in futuras)])
    filas_excel(hoja)
    for fila in hoja.iter_rows(min_row=2):
        for celda in fila[7:]:
            celda.number_format = '0%'
    encabezado_excel(hoja, ancho_columna=14, ancho_primera=34)
    for columna, ancho in {'C': 32, 'D': 13, 'E': 17, 'F': 17}.items():
        hoja.column_dimensions[columna].width = ancho
    nota_excel(hoja, nota)
    libro.save(ruta)
    libro.close()


def exportar(eventos, config, destino):
    grupos, sin_grupo = grupos_por_sistema(eventos, config)
    fechas = calendario(eventos)
    for sistema, filas in grupos.items():
        analisis = {
            nombre: analizar_fallas(
                [e for e in filas if prioridad is None or e['prioridad']==prioridad], config, fechas)
            for nombre, prioridad in HOJAS.items()
        }
        guardar(destino / f'{sistema}.xlsx', lambda ruta: escribir_predicciones(ruta, analisis, fechas))
    return sin_grupo


if __name__ == '__main__':
    calibracion = leer_calibracion()
    modo, aviso, eventos, _, _ = cargar(calibracion)
    raiz_salida = Path(os.getenv('METRO_SALIDA', ROOT / 'salida'))
    destino = raiz_salida / modo
    sin_grupo = exportar(eventos, calibracion, destino)
    from pipeline.mantenedores import exportar_mantenedores
    exportar_mantenedores(eventos, destino / 'mantenedores')
    print(f'{len(SISTEMAS)} libros ({modo}) en {destino}.')
    if aviso:
        print(aviso)
    print(f'Avisos fuera de los ocho sistemas de reporte: {sin_grupo}.')
