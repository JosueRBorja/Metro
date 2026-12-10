import csv
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

ROOT = Path(__file__).resolve().parents[1]
EMPRESAS = ('ALSTOM', 'CAF', 'SIEMENS', 'EOMMT', 'CFMQ')
PRIORIDADES = ('ALTA', 'MEDIA', 'BAJA', 'REQ_MANTENIMIENTO', 'OTRA')
FECHAS = {'falla': 'fecha y hora de falla', 'inicio': 'fecha y hora inicio', 'fin': 'fecha y hora fin'}
INTERVALOS = {'respuesta': ('falla','inicio'), 'ejecucion': ('inicio','fin'), 'total': ('falla','fin')}
REFERENCIAS = ('tiempo entre aviso e inicio','tiempo entre inicio y fin','tiempo entre aviso y fin')


def fecha(valor, invertir):
    if isinstance(valor, datetime):
        if invertir and valor.day <= 12:
            valor = valor.replace(month=valor.day, day=valor.month)
        return pd.Timestamp(valor)
    if isinstance(valor, str):
        return pd.to_datetime(valor.strip().upper(), format='%m/%d/%Y %I:%M:%S %p', errors='coerce')
    return pd.NaT


def semana(fecha):
    enero = fecha.replace(month=1, day=1)
    return f'{fecha.year}_{1 + (fecha.dayofyear - 1 + enero.weekday()) // 7:02}'


def semana_metro(fecha):
    """Semana del Metro, de miércoles a martes (columna SEMANA EOMMT): la de lunes del día dos días antes."""
    return semana(fecha - pd.Timedelta(days=2))


def minutos_excel(valor):
    if hasattr(valor, 'total_seconds'):
        return valor.total_seconds() / 60
    try:
        return float(valor) * 1440
    except (TypeError, ValueError):
        return float('nan')


def libro(ruta):
    if ruta.suffix.lower() != '.rar':
        return ruta, ruta.name
    lista = subprocess.check_output(['tar','-tf',str(ruta)]).decode().splitlines()
    nombre, = [n for n in lista if n.lower().endswith('.xlsx')]
    return BytesIO(subprocess.check_output(['tar','-xOf',str(ruta),nombre])), Path(nombre).name


def leer(ruta, config):
    fuente, nombre = libro(ruta)
    invertir = nombre in config['lectura']['invertir_fechas_nativas']
    with pd.ExcelFile(fuente, engine='openpyxl') as excel:
        for hoja in excel.sheet_names:
            cabecera = excel.parse(hoja, nrows=0).columns.map(lambda c: str(c).strip().casefold())
            if not set(FECHAS.values()).issubset(cabecera):
                continue
            tabla = excel.parse(hoja, dtype=object, keep_default_na=False)
            tabla.columns = tabla.columns.map(lambda c: str(c).strip().casefold())
            tabla = tabla.rename(columns={'estado':'estado_origen','estado.1':'estado_aviso','fallas.1':'fallas_secundaria'})
            tabla.attrs['semanas_parciales'] = config['lectura'].get(
                'semanas_parciales_por_archivo', {}
            ).get(nombre, ())
            yield hoja, tabla, invertir


def real(rutas, config, tolerar=()):
    eventos, excluidos = [], []
    duplicados, vistos = 0, set()
    for ruta in rutas:
        try:
            hojas = list(leer(ruta, config))
        except (OSError, ValueError, KeyError, BadZipFile, InvalidFileException):
            if ruta not in tolerar:
                raise
            continue
        for hoja, tabla, invertir in hojas:
            ordenes = tabla.to_dict('records')
            for i, orden in enumerate(ordenes, start=2):
                oid = str(orden.get('n° ot') or orden.get('nº ot') or '').strip()
                sistema = str(orden.get('sistema','')).strip().upper()
                if not (oid or sistema or orden.get(FECHAS['falla'])):
                    continue
                if oid:
                    duplicados += int(oid in vistos)
                    vistos.add(oid)
                if oid:
                    clave = oid
                else:
                    clave = f'{ruta.name}:{hoja}:{i}'
                marcas = {k: fecha(orden[v], invertir) for k,v in FECHAS.items()}
                aviso = marcas['falla']
                if pd.isna(aviso):
                    excluidos.append(dict(archivo=ruta.name, hoja=hoja, fila=i, id_ot=oid, clave=clave))
                    continue
                prioridad = str(orden.get('prioridad','')).strip().upper().replace(' ','_')
                prioridad = {
                    'REQUERIMIENTO_DE_MANTENIMIENTO': 'REQ_MANTENIMIENTO',
                    'MNTO._PREVENTIVO': 'REQ_MANTENIMIENTO',
                    'MANTENIMIENTO': 'REQ_MANTENIMIENTO',
                }.get(prioridad, prioridad)
                banderas = [f'sin_{k}' for k in ('inicio','fin') if pd.isna(marcas[k])]
                if prioridad not in PRIORIDADES:
                    prioridad = 'OTRA'
                    banderas.append('prioridad_desconocida')
                if str(orden.get('organización','')).strip().upper() in ('','#N/A','N/A'):
                    banderas.append('organizacion_na')
                evento = dict(id_ot=oid or clave, clave=clave, semana=semana_metro(aviso),
                              sistema=sistema or 'SIN_SISTEMA', mantenedor=config['mapa_mantenedor'].get(sistema,'CFMQ'),
                              prioridad=prioridad, ubicacion=str(orden.get('ubicación') or ''),
                              organizacion=str(orden.get('organización') or '').strip().upper(),
                              falla=str(orden.get('fallas') or orden.get('fallas_secundaria') or ''),
                              objeto=' '.join(str(orden.get('objeto') or '').split()),
                              clase_elemento='SIN_CLASE',
                              clase_elemento_origen=str(orden.get('clase elemento') or ''),
                              banderas=banderas)
                descripciones = (orden.get('desc. breve falla'), orden.get('desc. detallada de falla'))
                evento['descripcion'] = ' '.join(
                    valor.strip() for valor in descripciones if isinstance(valor, str) and valor.strip()
                )
                evento['semana_parcial'] = evento['semana'] in tabla.attrs.get('semanas_parciales', ())
                for k,v in marcas.items():
                    evento['fecha_'+k] = None if pd.isna(v) else v.isoformat() + '-05:00'
                for (k,(a,b)),ref in zip(INTERVALOS.items(),REFERENCIAS):
                    valor = (marcas[b]-marcas[a]).total_seconds()/60
                    if valor < 0:
                        banderas.append('tiempo_negativo')
                        if k == 'ejecucion':
                            banderas.append('fin_antes_inicio')
                    evento['t_'+k+'_min'] = valor if valor >= 0 else None
                    evento['calc_'+k] = valor
                    evento['ref_'+k] = minutos_excel(orden.get(ref))
                    evento['texto_'+k] = all(isinstance(orden[FECHAS[x]],str) for x in (a,b))
                eventos.append(evento)
                excluidos = [e for e in excluidos if e['clave'] != clave]
    omitidas = {e.pop('clave'):e for e in excluidos}
    ultimos = {e.pop('clave'):e for e in eventos}
    return [e for k,e in ultimos.items() if k not in omitidas], list(omitidas.values()), duplicados


def stub(config):
    filas = []
    calendario = config['stub']
    fallas = (
        'Puerta bloqueada', 'Sensor de puerta intermitente', 'Alarma del rectificador',
        'Ventilador detenido', 'Falla de iluminación', 'Ascensor detenido',
        'Escalera mecánica detenida', 'Validador sin comunicación',
        'Freno con desgaste', 'Filtración en andén',
    )
    from modulos.ia.modelo.linea import ESTACIONES
    estaciones = [f'Estación {nombre}' for nombre in ESTACIONES[1:]]
    sistemas = {
        'ALSTOM': ('SEÑALIZACIÓN FERROVIARIA',), 'CAF': ('MATERIAL RODANTE',),
        'SIEMENS': ('ENERGÍA',), 'EOMMT': ('MIN', 'SIR'),
        'CFMQ': ('INFRAESTRUCTURA', 'TELECOMUNICACIONES', 'ELECTROMECÁNICA'),
    }
    for i,dia in enumerate(pd.date_range(calendario['inicio'], periods=7 * calendario['semanas'])):
        for j,empresa in enumerate(EMPRESAS):
            aviso = dia + pd.Timedelta(hours=(5 + i * 3 + j * 2) % 24)
            valores = dict(respuesta=12+i%9, ejecucion=35+j*4)
            valores['total'] = sum(valores.values())
            filas.append(dict(id_ot=f'STUB-{i}-{j}', semana=semana_metro(dia), mantenedor=empresa,
                prioridad=PRIORIDADES[i%5], sistema=sistemas[empresa][i % len(sistemas[empresa])],
                ubicacion=estaciones[(i+2*j)%len(estaciones)],
                falla=fallas[(i+j+i//7)%len(fallas)], objeto=f'Equipo {j+1}', clase_elemento='SIN_CLASE', banderas=[],
                fecha_falla=aviso.isoformat()+'-05:00',
                fecha_inicio=(aviso+pd.Timedelta(minutes=valores['respuesta'])).isoformat()+'-05:00',
                fecha_fin=(aviso+pd.Timedelta(minutes=valores['total'])).isoformat()+'-05:00',
                **{f't_{k}_min':v for k,v in valores.items()}))
    return filas


def guardar(destino, escribir):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destino.parent, suffix=destino.suffix, delete=False) as f:
        temporal = Path(f.name)
    try:
        escribir(temporal)
        temporal.replace(destino)
    finally:
        temporal.unlink(missing_ok=True)


def subidos():
    """Carpeta de libros agregados desde la página; nunca se versiona."""
    return Path(os.getenv('METRO_SUBIDOS', ROOT/'data/subidos'))


def libros(carpeta):
    """Libros .xlsx de una carpeta, sin los bloqueos de Excel (~$) ni los temporales ocultos."""
    return [p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower()=='.xlsx'
            and not p.name.startswith(('~$', '.'))] if carpeta.is_dir() else []


def fuentes():
    """Libros que se leen: los del Metro (solo en modo real) y los agregados, del más viejo al más nuevo."""
    ruta = Path(os.getenv('METRO_ORIGEN', ROOT/'data/raw'))
    orden = lambda ps: sorted(ps, key=lambda p: (p.stat().st_mtime_ns, p.name))
    return ([ruta] if ruta.is_file() else orden(libros(ruta))), orden(libros(subidos()))


def firma():
    """Huella de los libros de origen: cambia si se agrega, quita o edita alguno."""
    origen, agregados = fuentes()
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in (*origen, *agregados) if p.exists())


def leer_calibracion():
    return json.loads((ROOT/'data/calibracion.example.json').read_text(encoding='utf-8'))


def cargar(config=None):
    if config is None:
        config = leer_calibracion()
    modo = os.getenv('MODO','stub')
    if modo not in ('stub','real'):
        raise ValueError('MODO debe ser stub o real')
    rutas, agregados = fuentes()
    aviso = None
    if modo == 'real' and not rutas:
        modo, aviso = 'stub', 'sin datos reales'
    if modo == 'real':
        eventos, descartes, duplicados = real([*rutas, *agregados], config, tolerar=agregados)
    else:
        # con datos de prueba, los libros agregados se suman a los generados
        extra, descartes, duplicados = real(agregados, config, tolerar=agregados) if agregados else ([], [], 0)
        eventos = stub(config) + extra
    try:  # fallas con siglas (ATP, ATO, API…) en palabras simples, según su descripción
        from modulos.ia.modelo.simple import simplificar
        simplificar(eventos)
    except ModuleNotFoundError as error:
        if error.name not in {'modulos', 'modulos.ia', 'modulos.ia.modelo', 'modulos.ia.modelo.simple'}:
            raise
    procesado = Path(os.getenv('METRO_PROCESADO', ROOT/'data/procesado'))
    columnas = ('archivo','hoja','fila','id_ot')
    guardar(procesado/'excluidos.csv', lambda p: pd.DataFrame(descartes,columns=columnas).to_csv(p,index=False))
    guardar(procesado/'eventos.parquet', lambda p: pd.DataFrame(eventos).to_parquet(p,index=False))
    return modo,aviso,eventos,len(descartes),duplicados


