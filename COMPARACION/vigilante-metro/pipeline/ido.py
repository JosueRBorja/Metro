"""Informes Diarios de Operaciones (IDO) del operador, en PDF: eventos de la jornada y bitácora de incidencias."""

from datetime import date, timedelta
import os
from pathlib import Path
import re

from pipeline.eventos import ROOT, subidos
from pipeline.pdf import tablas

# encabezado de la tabla de eventos del IDO → campo
COLUMNAS_EVENTOS = (
    ('código', 'codigo'), ('inicio', 'hora_inicio'), ('fin', 'hora_fin'), ('atraso', 'minutos_atraso'),
    ('canceladas', 'vueltas_canceladas'), ('adicionales', 'vueltas_adicionales'), ('ubicación', 'ubicacion'),
    ('tren o sistema', 'tren_o_sistema'), ('especificación', 'especificacion'), ('persona', 'persona'),
    ('evento', 'evento'), ('descripción', 'descripcion'),
)
# encabezado de la bitácora de registros, eventos e incidencias → campo
COLUMNAS_BITACORA = (
    ('código', 'codigo'), ('fecha', 'fecha'), ('hora', 'hora_inicio'), ('arpcc', 'persona'),
    ('instalación', 'ubicacion'), ('clave', 'clave'), ('causa', 'evento'), ('tipo de evento', 'especificacion'),
    ('riesgo', 'riesgo'), ('incidente', 'afectacion'), ('iae', 'iae'), ('síntesis', 'descripcion'),
)
TOTALES = {'programadas': 'vueltas_programadas', 'canceladas': 'vueltas_canceladas',
           'adicionales': 'vueltas_adicionales', 'minutos de atraso': 'minutos_atraso',
           'trenes con atraso': 'trenes_con_atraso', 'evacuados': 'trenes_evacuados', 'pasajeros': 'pasajeros'}
NUMERICOS = ('minutos_atraso', 'vueltas_canceladas', 'vueltas_adicionales')


def numero(texto):
    """'0.50', '0,5' o '7' a número; vacío o ilegible queda en None para que se note."""
    limpio = str(texto or '').strip().replace(',', '.').rstrip('%')
    try:
        return float(limpio) if limpio else None
    except ValueError:
        return None


def _mapa(encabezado, columnas):
    mapa = {}
    for i, celda in enumerate(encabezado):
        nombre = celda.lower()
        for clave, campo in columnas:
            if clave in nombre and campo not in mapa.values():
                mapa[i] = campo
                break
    return mapa


def _fecha(filas, ruta):
    for fila in filas:
        for celda in fila:
            m = re.search(r'Fecha\s+(\d{2})/(\d{2})/(\d{4})', celda)
            if m:
                return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    m = re.search(r'(\d{2})_(\d{2})_(\d{2})', Path(ruta).name)
    return date(2000 + int(m[3]), int(m[2]), int(m[1])).isoformat() if m else None


def leer(ruta):
    """Un IDO en PDF → fecha, totales del día, eventos y registros de la bitácora, tal como vienen."""
    filas = [fila for pagina in tablas(ruta) for fila in pagina]
    fecha = _fecha(filas, ruta)
    informe = dict(archivo=Path(ruta).name, fecha=fecha, codigo=None, totales={}, eventos=[])
    actual, tipo = None, None
    for i, fila in enumerate(filas):
        unido = ' '.join(fila)
        m = re.search(r'\bIDO-\d{4}-\d+', unido)
        if m and not informe['codigo']:
            informe['codigo'] = m.group(0)
        if any('Programadas' in c for c in fila) and i + 1 < len(filas):
            for etiqueta, valor in zip(fila, filas[i + 1]):
                for clave, campo in TOTALES.items():
                    if clave in etiqueta.lower():
                        informe['totales'][campo] = numero(valor)
                        break
            continue
        if fila and fila[0].startswith('Código de reporte'):
            actual, tipo = _mapa(fila, COLUMNAS_EVENTOS), 'Informe diario'
            continue
        if fila and fila[0].startswith('Código de registro'):
            actual, tipo = _mapa(fila, COLUMNAS_BITACORA), 'Bitácora'
            continue
        if actual is None or len(fila) < len(actual) or not any(fila):
            continue
        registro = {campo: fila[i].strip() for i, campo in actual.items()}
        if not (registro.get('codigo') or registro.get('hora_inicio') or registro.get('descripcion')):
            continue
        for campo in NUMERICOS:
            if campo in registro:
                registro[campo] = numero(registro[campo])
        if tipo == 'Bitácora':
            m = re.match(r'(\d{2})/(\d{2})/(\d{4})', registro.pop('fecha', ''))
            registro['fecha'] = date(int(m[3]), int(m[2]), int(m[1])).isoformat() if m else fecha
        else:
            registro['fecha'] = fecha
        informe['eventos'].append(dict(fuente=tipo, archivo=informe['archivo'], **registro))
    if not informe['codigo'] and not informe['eventos']:
        raise ValueError('El PDF no tiene la tabla de eventos de un Informe Diario de Operaciones')
    return informe


def pdfs(carpeta, todos=False):
    """PDF de una carpeta y sus subcarpetas; en los datos del Metro, solo los IDO."""
    if not carpeta.is_dir():
        return []
    return sorted(p for p in carpeta.rglob('*.pdf') if not p.name.startswith(('~$', '.'))
                  and (todos or 'IDO' in p.name.upper()))


def fuentes():
    origen = Path(os.getenv('METRO_ORIGEN', ROOT / 'data/raw'))
    return pdfs(origen if origen.is_dir() else origen.parent), pdfs(subidos(), todos=True)


def ejemplo(dias=28, inicio=date(2026, 10, 5)):
    """Informes de prueba para MODO=stub: trenes, estaciones y personas inventados."""
    informes = []
    estaciones = ('Estación A', 'Estación B', 'Estación C', 'Estación D', 'Estación E')
    fallas = (
        ('UT 03', 'Tren', 'Patinaje en circuitos de vía', 'El tren registra patinajes continuos; se aplica marcha a vista.', 6, 0.0),
        ('UT 07', 'Tren', 'Freno de emergencia aplicado', 'El tren presenta freno de emergencia y se retira a talleres.', 9, 0.5),
        ('Agujas A101', 'Sistema', 'Agujas fuera de control', 'Las agujas quedan fuera de control; señalización revisa en sitio.', 12, 1.0),
        ('UT 03', 'Tren', 'Falla de puertas del tren', 'Una puerta del tren no cierra; se evacua y se retira a talleres.', 4, 0.5),
        ('Telecomunicaciones', 'Sistema', 'Pérdida de comunicación por radio', 'Se pierde la comunicación por radio con el tren durante 10 minutos.', 0, 0.0),
    )
    for d in range(dias):
        dia = inicio + timedelta(days=d)
        eventos = [dict(fuente='Informe diario', codigo=f'EJ-{d:02d}-1', hora_inicio='05:30', hora_fin='05:30',
                        minutos_atraso=0.0, vueltas_canceladas=0.0, vueltas_adicionales=0.0, ubicacion='PCC',
                        tren_o_sistema='Sistema', especificacion='Operacional', persona='Supervisor de prueba',
                        evento='Apertura del servicio comercial', descripcion='Inicia la operación comercial.')]
        if d % 2 == 0:
            eventos.append(dict(fuente='Informe diario', codigo=f'EJ-{d:02d}-2', hora_inicio='07:20', hora_fin='07:20',
                                minutos_atraso=0.0, vueltas_canceladas=0.0, vueltas_adicionales=0.5,
                                ubicacion=estaciones[0], tren_o_sistema='Tren', especificacion=f'UT {10 + d % 4:02d}',
                                persona='Supervisor de prueba', evento='Otro Tren de estrategia en hora pico AM',
                                descripcion='El tren de reserva toma el servicio como tren de estrategia.'))
        if d % 3 == 1:
            equipo, clase, resumen, detalle, atraso, canceladas = fallas[(d // 3) % len(fallas)]
            evento = dict(fuente='Informe diario', codigo=f'EJ-{d:02d}-3', hora_inicio='14:10', hora_fin='14:40',
                          minutos_atraso=float(atraso), vueltas_canceladas=canceladas, vueltas_adicionales=0.0,
                          ubicacion=estaciones[d % len(estaciones)], tren_o_sistema=clase, especificacion=equipo,
                          persona='Supervisor de prueba', evento=f'Otro {resumen}', descripcion=detalle)
            # registros con huecos a propósito, para que la revisión tenga algo que mostrar
            if d == 4:
                evento.update(hora_fin='', persona='')
            if d == 10:
                evento.update(hora_fin='13:50')
            eventos.append(evento)
        if d % 9 == 5:
            eventos.append(dict(fuente='Bitácora', codigo=f'EJ-R{d:02d}', hora_inicio='12:13',
                                ubicacion=estaciones[1], persona='Supervisor de prueba', clave='Clave U',
                                evento='Persona descompensada', especificacion='Desmayo', riesgo='Urgencia',
                                afectacion='Sin afectación', iae='Policía Metro',
                                descripcion='Un usuario se desmaya en el andén y recibe atención.'))
        for e in eventos:
            e.update(fecha=dia.isoformat(), archivo=f'ejemplo-{dia.isoformat()}.pdf')
        suma = lambda campo: sum(e.get(campo) or 0 for e in eventos)
        totales = dict(vueltas_programadas=163.0, vueltas_canceladas=suma('vueltas_canceladas'),
                       vueltas_adicionales=suma('vueltas_adicionales'),
                       minutos_atraso=suma('minutos_atraso') + (5 if d == 16 else 0),
                       trenes_con_atraso=float(suma('minutos_atraso') > 0), trenes_evacuados=0.0, pasajeros=200000.0)
        informes.append(dict(archivo=f'ejemplo-{dia.isoformat()}.pdf', fecha=dia.isoformat(),
                             codigo=f'IDO-EJEMPLO-{d + 1:03d}', totales=totales, eventos=eventos))
    # La exportación de prueba aporta filas ya clasificadas para estos informes.
    import json
    muestra = json.loads((Path(__file__).resolve().parents[1] / "data/incidentes-prueba.json").read_text(encoding="utf-8"))
    for informe in informes:
        for evento in informe["eventos"]:
            if evento.get("codigo") in muestra:
                evento["registro_exportado"] = muestra[evento["codigo"]]
    return informes


def cargar(modo):
    """Informes del modo pedido más los PDF agregados; los que no se pueden leer se informan, no se esconden."""
    origen, agregados = fuentes()
    informes, ilegibles = ([] if modo == 'real' else ejemplo()), []
    for ruta in ([*origen, *agregados] if modo == 'real' else agregados):
        try:
            informes.append(leer(ruta))
        except Exception as error:
            ilegibles.append(dict(archivo=ruta.name, motivo=str(error)))
    return informes, ilegibles


def firma():
    """Huella de los PDF: cambia si se agrega, quita o reemplaza alguno."""
    origen, agregados = fuentes()
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in (*origen, *agregados) if p.exists())
