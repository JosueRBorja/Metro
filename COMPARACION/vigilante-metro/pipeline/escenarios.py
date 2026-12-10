"""Escenarios hipotéticos: libros con el formato de las órdenes del Metro para la semana
siguiente al último aviso cargado. Sirven para ver cómo reaccionan la página y los
informes cuando llegan datos nuevos. Son inventados: no salen de ningún libro real."""

from datetime import timedelta
import random

import pandas as pd

ESCENARIOS = {
    'ola-escaleras': dict(
        titulo='Ola de fallas en escaleras mecánicas',
        detalle='Una semana con ocho avisos diarios de escaleras detenidas en una estación, '
                'atendidos con demora.',
        sistema='ELECTROMECÁNICA', organizacion='CFMQ', avisos_dia=8,
        fallas=('Escalera mecánica detenida', 'Escalera mecánica con ruido en el pasamanos'),
        ubicaciones=('ESTACIÓN EL RECREO',), prioridades=('ALTA', 'MEDIA'),
        respuesta=(20, 90), ejecucion=(60, 180)),
    'alstom-lento': dict(
        titulo='Señalización atendida más lento',
        detalle='Una semana en la que ALSTOM tarda entre 3 y 8 horas en empezar a '
                'atender las fallas de señalización.',
        sistema='SEÑALIZACIÓN FERROVIARIA', organizacion='ALSTOM', avisos_dia=6,
        fallas=('Fallo ATO', 'Fallo circuito de vía', 'Baliza sin lectura'),
        ubicaciones=('TALLERES Y COCHERAS', 'ESTACIÓN QUITUMBE', 'ESTACIÓN EL LABRADOR'),
        prioridades=('ALTA', 'MEDIA', 'BAJA'), respuesta=(180, 480), ejecucion=(30, 120)),
}


def filas(clave, desde):
    """Órdenes del escenario para los 7 días que empiezan en `desde`; siempre las mismas."""
    e, azar = ESCENARIOS[clave], random.Random(clave)
    salida = []
    for dia in range(7):
        for n in range(e['avisos_dia']):
            aviso = pd.Timestamp(desde) + timedelta(days=dia, hours=6 + n * 2, minutes=azar.randint(0, 59))
            respuesta, ejecucion = azar.randint(*e['respuesta']), azar.randint(*e['ejecucion'])
            inicio = aviso + timedelta(minutes=respuesta)
            fin = inicio + timedelta(minutes=ejecucion)
            falla = e['fallas'][(dia + n) % len(e['fallas'])]
            salida.append({
                'Semana': '', 'N° OT': f'ESC-{clave}-{dia}-{n}', 'Sistema': e['sistema'],
                'Prioridad': e['prioridades'][n % len(e['prioridades'])],
                'Ubicación': e['ubicaciones'][n % len(e['ubicaciones'])],
                'Organización': e['organizacion'], 'Fallas': falla,
                'Desc. breve falla': falla, 'Desc. detallada de falla': f'{falla}. Escenario hipotético.',
                'Fecha y hora de falla': aviso.to_pydatetime(),
                'Fecha y hora inicio': inicio.to_pydatetime(),
                'Fecha y hora fin': fin.to_pydatetime(),
                'Tiempo entre aviso e inicio': respuesta / 1440,
                'Tiempo entre inicio y fin': ejecucion / 1440,
                'Tiempo entre aviso y fin': (respuesta + ejecucion) / 1440,
            })
    return salida


def escribir(clave, eventos, destino):
    """Escribe el libro del escenario, empezando el día después del último aviso cargado."""
    ultimo = max((pd.Timestamp(e['fecha_falla']).tz_localize(None) for e in eventos if e.get('fecha_falla')),
                 default=pd.Timestamp.now())
    desde = ultimo.normalize() + timedelta(days=1)
    pd.DataFrame(filas(clave, desde)).to_excel(destino, sheet_name='OT', index=False)
    return destino
