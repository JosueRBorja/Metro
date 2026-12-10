"""Genera informes Word de tiempos y fallas a partir de los eventos."""

from collections import defaultdict
import os
from pathlib import Path

from docx import Document

from api.main import series
from pipeline.eventos import EMPRESAS, ROOT, cargar, guardar, leer_calibracion
from pipeline.formato import documento_word, duracion, tabla_word
from pipeline.reportes import HOJAS, analizar_fallas, calendario, franja_local, grupos_por_sistema
from pipeline.recomendaciones import agregar_recomendaciones

PRIORIDADES = {'ALTA': 'Alta', 'MEDIA': 'Media', 'BAJA': 'Baja',
               'MANTENIMIENTO': 'Requerimiento de mantenimiento', 'TOTAL': 'Todas las prioridades'}
MEDIDAS = {'respuesta': 'Respuesta', 'ejecucion': 'Ejecución', 'total': 'Atención total'}
ANCHO_UTIL = 480  # puntos: hoja A4 vertical con márgenes de 2 cm


def documento(titulo):
    doc = Document()
    documento_word(doc)
    for borde in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr'):
        borde.getparent().remove(borde)
    doc.add_heading(titulo, 0)
    return doc


def semana_corta(semana):
    return f"Sem. {int(semana.split('_')[1])}"


def tendencia(valores):
    """Compara la primera y la última semana con datos."""
    medidos = [v for v in valores if v is not None]
    if len(medidos) < 2:
        return 'Sin datos'
    cambio = medidos[-1] - medidos[0]
    return 'Sube' if cambio > 0.05 else 'Baja' if cambio < -0.05 else 'Se mantiene'


def documento_mantenedores(eventos):
    doc = documento('Evolución de tiempos de mantenimiento')
    doc.add_paragraph('Promedio de cada semana del Metro (de miércoles a martes). Respuesta: del aviso al '
                      'inicio del trabajo. Ejecución: del inicio al fin. Atención total: del aviso al fin. '
                      'La tendencia compara la primera y la última semana con datos; «—» es una semana sin '
                      'órdenes con fechas completas.')
    semanas = sorted({e['semana'] for e in eventos})
    ancho = (ANCHO_UTIL - 110 - 85) / max(len(semanas), 1)
    for empresa in EMPRESAS:
        doc.add_heading(empresa, 1)
        grupos = defaultdict(list)
        for fila in series([e for e in eventos if e['mantenedor']==empresa], semanas):
            grupos[fila['prioridad']].append(fila)
        for nombre, prioridad in HOJAS.items():
            filas = grupos[prioridad or 'TOTAL']
            doc.add_heading(PRIORIDADES[nombre], 2)
            if not any(f['n'] for f in filas):
                doc.add_paragraph('Sin órdenes en el periodo.')
                continue
            cuerpo = [['Órdenes', *(f"{f['n']:,}".replace(',', '.') for f in filas), '']]
            for clave, titulo in MEDIDAS.items():
                valores = [f[clave]['prom_min'] for f in filas]
                cuerpo.append([titulo, *(duracion(v) for v in valores), tendencia(valores)])
            tabla_word(doc, ['Indicador', *(semana_corta(f['semana']) for f in filas), 'Tendencia'], cuerpo,
                       [110, *([ancho] * len(filas)), 85])
    return doc


def documento_fallas(eventos, cfg):
    from modulos.ia.modelo.incidentes import lugar

    doc = documento('Frecuencia y pronóstico de fallas')
    fechas = calendario(eventos)
    futuras = fechas[2]
    grupos, sin_grupo = grupos_por_sistema(eventos, cfg)
    semanas_parciales = ', '.join(sorted(fechas[1])) or 'ninguna'
    doc.add_paragraph('Las 10 fallas con más avisos de cada sistema y prioridad. «Dónde más» y «Hora más '
                      'frecuente» dicen dónde y cuándo se concentran. Las columnas de las semanas que vienen '
                      'son la probabilidad de que la falla aparezca al menos una vez en esa semana.')
    doc.add_paragraph(f'Semanas parciales excluidas de la tendencia y el pronóstico: {semanas_parciales}. '
                      f'Avisos pendientes de asignación a un sistema de reporte: {sin_grupo}.')
    cabecera = ['Falla', 'Avisos', 'Tendencia', 'Dónde más', 'Hora más frecuente',
                *(semana_corta(s) for s in futuras)]
    anchos = [124, 40, 62, 110, 64, *([40] * len(futuras))]
    totales = {}
    for sistema, filas in grupos.items():
        doc.add_heading(sistema.replace('_', ' '), 1)
        for nombre, prioridad in HOJAS.items():
            doc.add_heading(PRIORIDADES[nombre], 2)
            seleccion = [e for e in filas if prioridad is None or e['prioridad']==prioridad]
            fichas = analizar_fallas(seleccion, cfg, fechas)[:10]
            if nombre=='TOTAL':
                totales[sistema] = fichas
            if not fichas:
                doc.add_paragraph('No se registraron avisos para este filtro.')
                continue
            cuerpo = []
            for f in fichas:
                ubicacion = max(f['por_ubicacion'], key=lambda u: u['n'], default=None)
                franja = max(f['por_franja_horaria'], key=lambda h: h['n'], default=None)
                prob = {p['semana']: p['p_ocurrencia'] for p in f['prediccion']}
                cuerpo.append([f['falla'], f['n'], f['tendencia'].capitalize(),
                               f"{lugar(ubicacion['ubicacion']) or 'Sin ubicación'} ({ubicacion['n']})" if ubicacion else 'Sin ubicación',
                               franja_local(franja['franja']) if franja else 'Sin franja',
                               *(f'{prob[s]:.0%}' if s in prob else '—' for s in futuras)])
            tabla_word(doc, cabecera, cuerpo, anchos)
    agregar_recomendaciones(doc, totales)
    return doc


def generar(eventos,cfg,destino):
    archivos = [
        (destino / 'tiempos-mantenedores.docx', documento_mantenedores(eventos)),
        (destino / 'fallas-y-pronosticos.docx', documento_fallas(eventos,cfg)),
    ]
    for ruta, doc in archivos:
        guardar(ruta, doc.save)
    return [ruta for ruta,_ in archivos]


if __name__ == '__main__':
    cfg = leer_calibracion()
    modo, aviso, eventos, _, _ = cargar(cfg)
    destino = Path(os.getenv('METRO_SALIDA', ROOT / 'salida')) / modo / 'informes'
    if aviso:
        print(aviso)
    for ruta in generar(eventos,cfg,destino):
        print(ruta)
