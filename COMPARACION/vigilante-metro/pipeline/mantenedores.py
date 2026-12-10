"""Libros semanales de tiempos por mantenedor."""

from collections import defaultdict
import os
from pathlib import Path

from openpyxl import Workbook

from api.main import series
from pipeline.eventos import EMPRESAS, INTERVALOS, ROOT, cargar
from pipeline.eventos import guardar
from pipeline.formato import MINUTOS, encabezado_excel, filas_excel, nota_excel


def filas_mantenedor(eventos, semanas):
    sistemas = defaultdict(list)
    for evento in eventos:
        sistemas[evento['sistema']].append(evento)
    filas = defaultdict(list)
    for sistema, grupo in sorted(sistemas.items()):
        for fila in series(grupo, semanas):
            prioridad = fila['prioridad']
            if prioridad == 'OTRA':
                continue
            if prioridad == 'REQ_MANTENIMIENTO':
                prioridad = 'REQ. MANTENIMIENTO'
            filas[fila['semana']].append([sistema, prioridad, fila['n'], *(
                fila[medida][operacion]
                for medida in INTERVALOS for operacion in ('prom_min', 'acum_min'))])
    return filas


def escribir_mantenedor(ruta, empresa, semanas, filas):
    libro = Workbook()
    libro.remove(libro.active)
    for semana in semanas or ('Sin semanas',):
        hoja = libro.create_sheet(semana)
        hoja.append(['Sistema', 'Prioridad', 'Órdenes', *(
            f'{titulo} {operacion} (min)' for titulo in ('Respuesta', 'Ejecución', 'Atención total')
            for operacion in ('promedio', 'acumulado'))])
        for fila in filas.get(semana, ()):
            hoja.append(fila)
            if hoja.cell(hoja.max_row, 1).data_type == 'f':
                hoja.cell(hoja.max_row, 1).data_type = 's'
        filas_excel(hoja, formato=MINUTOS)
        for fila in hoja.iter_rows(min_row=2, min_col=3, max_col=3):
            fila[0].number_format = '#,##0'
        hoja.auto_filter.ref = hoja.dimensions
        encabezado_excel(hoja, ancho_columna=13, ancho_primera=28, columnas_texto=2)
        hoja.column_dimensions['B'].width = 22
        hoja.freeze_panes = 'C2'
        nota_excel(hoja, f'Semana {semana}, de miércoles a martes. Tiempos en minutos; '
                         'las celdas vacías son prioridades sin órdenes con fechas completas.')
    libro.save(ruta)
    libro.close()


def exportar_mantenedores(eventos, destino):
    semanas = sorted({e['semana'] for e in eventos})
    for empresa in EMPRESAS:
        filas = filas_mantenedor([e for e in eventos if e['mantenedor']==empresa], semanas)
        guardar(destino / f'{empresa}.xlsx', lambda ruta: escribir_mantenedor(ruta, empresa, semanas, filas))


if __name__ == '__main__':
    modo, aviso, eventos, _, _ = cargar()
    destino = Path(os.getenv('METRO_SALIDA', ROOT / 'salida')) / modo / 'mantenedores'
    exportar_mantenedores(eventos, destino)
    print(aviso or f'Libros por mantenedor guardados en {destino}.')
