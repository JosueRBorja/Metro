from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from io import BytesIO
from math import isfinite
from pathlib import Path
import shutil
from statistics import mean, median
from tempfile import NamedTemporaryFile, mkdtemp
import re
from threading import Event, Lock, Thread
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from pipeline import escenarios, ido
from pipeline.eventos import EMPRESAS, INTERVALOS, PRIORIDADES, ROOT, cargar, firma, guardar, leer_calibracion, libros, real, subidos

try:
    from modulos.ia.modelo import resumen_fallas
    from modulos.ia.modelo.fallas import filtrar, opciones, semanas_incompletas
except ModuleNotFoundError as error:
    if error.name not in {'modulos', 'modulos.ia', 'modulos.ia.modelo'}:
        raise
    resumen_fallas = semanas_incompletas = filtrar = opciones = None
try:
    from modulos.ia.modelo import incidentes
except ModuleNotFoundError as error:
    if error.name not in {'modulos', 'modulos.ia', 'modulos.ia.modelo', 'modulos.ia.modelo.incidentes'}:
        raise
    incidentes = None

Mantenedor = Literal['TODOS','ALSTOM','CAF','SIEMENS','EOMMT','CFMQ']


def leer_filtros(falla: str | None = Query(None, max_length=150), estacion: str | None = Query(None, max_length=150),
                 semana: str | None = Query(None, pattern=r'^\d{4}_\d{2}$'),
                 desde: str | None = Query(None, pattern=r'^\d{4}-\d{2}-\d{2}$'),
                 hasta: str | None = Query(None, pattern=r'^\d{4}-\d{2}-\d{2}$')):
    """Filtros de la página: falla, estación, semana y rango de fechas. Vacíos no filtran."""
    return dict(falla=falla or None, lugar=estacion or None, semana=semana or None, desde=desde or None, hasta=hasta or None)


SIN_FILTROS = dict(falla=None, lugar=None, semana=None, desde=None, hasta=None)


def con_filtros(eventos, f):
    if not f or filtrar is None or not any(f.values()):
        return eventos
    return filtrar(eventos, **f)


def verificacion(eventos):
    columnas, muestra, aciertos, peor = [], 0, 0, None
    for tipo,nombre in zip(INTERVALOS,('aviso_inicio','inicio_fin','aviso_fin')):
        conteos = Counter()
        for fila in eventos:
            calculo, ref = fila['calc_'+tipo], fila['ref_'+tipo]
            if not isfinite(calculo):
                continue
            if not isfinite(ref):
                conteos['errores'] += 1
                continue
            diferencia = abs(calculo-ref)
            coincide = diferencia <= 1
            conteos['coinciden' if coincide else 'difieren'] += 1
            if fila['texto_'+tipo]:
                muestra += 1
                aciertos += int(coincide)
            if peor is None or diferencia > peor[0]:
                peor = diferencia, dict(id_ot=fila['id_ot'],metro_min=ref,nuestro_min=calculo,columna=nombre)
        columnas.append(dict(columna=nombre,n=sum(conteos.values()),
            **{k:conteos[k] for k in ('coinciden','difieren','errores')}))
    return dict(id='D2',tolerancia_min=1,por_columna=columnas,n_fechas_texto=muestra,
        pct_coincide_fechas_texto=aciertos/muestra if muestra else None,
        ejemplo=peor[1] if peor else None,texto='Comparación de intervalos registrados y recalculados.')


def hallazgo(eventos):
    detalle, histograma, negativos, resultados = [], [], {}, []
    for empresa in EMPRESAS:
        filas = [e for e in eventos if e['mantenedor']==empresa]
        negativos[empresa] = sum(e.get('calc_respuesta',0)<0 for e in filas)
        valores = [e['t_respuesta_min'] for e in filas if e['t_respuesta_min'] is not None]
        anterior = -1
        for etiqueta,tope in zip(('0-2','2-30','30-240','240-1440','>1440'),(2,30,240,1440,float('inf'))):
            histograma.append(dict(mantenedor=empresa,tramo=etiqueta,n=sum(anterior<v<=tope for v in valores)))
            anterior = tope
        pruebas = []
        for p in (*PRIORIDADES,'TOTAL'):
            grupo = valores if p=='TOTAL' else [e['t_respuesta_min'] for e in filas
                if e['prioridad']==p and e['t_respuesta_min'] is not None]
            pct = mean(v<=2 for v in grupo) if grupo else None
            evaluable = len(grupo)>=15
            if evaluable and p!='TOTAL':
                pruebas.append(pct>0.5)
            detalle.append(dict(mantenedor=empresa,prioridad=p,n=len(grupo),evaluable=evaluable,
                                pct_le_umbral=pct,mediana_min=median(grupo) if grupo else None))
        if pruebas:
            resultados.append(all(pruebas))
    resultado = 'confirmada' if any(resultados) else 'refutada' if resultados else 'no_evaluable'
    return dict(id='H3',resultado=resultado,umbral_min=2,por_mantenedor=detalle,histograma=histograma,
        negativos=dict(total=sum(negativos.values()),por_mantenedor=negativos),
        texto='Revisar la concentración de respuestas registradas en dos minutos o menos.')


def series(eventos,semanas):
    for s in semanas:
        for p in (*PRIORIDADES,'TOTAL'):
            filas = [e for e in eventos if e['semana']==s and (p=='TOTAL' or e['prioridad']==p)]
            datos = dict(semana=s,prioridad=p,n=len(filas))
            for k in INTERVALOS:
                v = [e['t_'+k+'_min'] for e in filas if e['t_'+k+'_min'] is not None]
                datos[k] = dict(prom_min=mean(v),acum_min=sum(v),mediana_min=median(v)) if v else dict(
                    prom_min=None,acum_min=None,mediana_min=None)
            yield datos


def huella():
    """Libros de órdenes e informes diarios en PDF: si cambia alguno, hay que recalcular."""
    return firma() + ido.firma()


def recargar():
    """Vuelve a leer los libros y recalcula todo; los informes se regeneran en la próxima descarga."""
    with app.state.recarga:
        actual = huella()
        modo,aviso,eventos,excluidos,duplicados = cargar(app.state.calibracion)
        informes, ilegibles = ido.cargar(modo)
        estado = dict(eventos=eventos, semanas=sorted({e['semana'] for e in eventos}),
            informes=informes, ilegibles=ilegibles,
            modo=dict(modo=modo,**({'aviso':aviso} if aviso else {})),
            calculado=datetime.now(timezone(timedelta(hours=-5))).isoformat(),
            excluidos=excluidos, duplicados=duplicados, h3=hallazgo(eventos),
            d2=verificacion(eventos) if modo=='real' else None, huella=actual)
        with app.state.cerrojo:
            for k, v in estado.items():
                setattr(app.state, k, v)
            # la carpeta anterior puede estar sirviendo una descarga: se borra al apagar
            if app.state.entrega:
                app.state.viejas.append(app.state.entrega)
            app.state.entrega = None


def vigilar(alto, cada=3):
    """Si un libro de origen cambia en disco, recarga sin reiniciar el servidor."""
    while not alto.wait(cada):
        try:
            # espera a subir, aplicar o quitar: en Windows un libro abierto no se puede borrar
            with app.state.mutacion:
                if huella() != app.state.huella:
                    recargar()
        except Exception as error:  # un libro a medio copiar no debe tumbar el servidor
            print('No se pudo recargar:', error)


@asynccontextmanager
async def inicio(app):
    app.state.calibracion = leer_calibracion()
    app.state.entrega, app.state.cerrojo, app.state.recarga, app.state.viejas = None, Lock(), Lock(), []
    app.state.mutacion = Lock()
    recargar()
    alto = Event()
    vigilante = Thread(target=vigilar, args=(alto,), daemon=True)
    vigilante.start()
    try:
        yield
    finally:
        alto.set()
        await run_in_threadpool(vigilante.join)
        for carpeta in (*app.state.viejas, app.state.entrega):
            if carpeta:
                shutil.rmtree(carpeta, ignore_errors=True)


app = FastAPI(lifespan=inicio,docs_url=None,redoc_url=None,openapi_url=None)


@app.middleware('http')
async def revisar_version(request: Request, call_next):
    # la página se pide de nuevo al servidor (con su ETag) para que nunca quede una versión vieja de los módulos
    respuesta = await call_next(request)
    if not request.url.path.startswith('/api/'):
        respuesta.headers.setdefault('Cache-Control', 'no-cache')
    return respuesta


def seleccionar(mantenedor, f=None):
    return con_filtros([e for e in app.state.eventos if mantenedor=='TODOS' or e['mantenedor']==mantenedor], f)


def sin_clase_registrada(evento):
    ausentes = {'', 'SIN_CLASE', '#N/A', 'N/A', 'NAN'}
    return all(str(evento.get(campo) or '').strip().upper() in ausentes
               for campo in ('clase_elemento_origen', 'clase_elemento'))


@app.get('/api/salud')
def salud(mantenedor: Mantenedor='TODOS'):
    filas = seleccionar(mantenedor)
    d2 = app.state.d2
    return dict(**app.state.modo,version_contrato='v1',generado_en=app.state.calculado,
        semanas=app.state.semanas,n_eventos=len(filas),excluidos=app.state.excluidos,
        duplicados=app.state.duplicados,calidad=dict(
        con_tiempos_validos=mean(e['t_total_min'] is not None for e in filas) if filas else None,
        sin_clase=mean(sin_clase_registrada(e) for e in filas) if filas else None,
        coincide_con_metro=d2['pct_coincide_fechas_texto'] if d2 else None))


def semanas_a_medias():
    """Semanas de los bordes que el corte de miércoles a martes deja incompletas (la misma regla de los informes)."""
    parciales = sorted({e['semana'] for e in app.state.eventos if e.get('semana_parcial')})
    if parciales or semanas_incompletas is None:
        return parciales
    return semanas_incompletas(app.state.eventos, app.state.semanas)


@app.get('/api/filtros')
def ver_filtros():
    """Lo que se puede elegir en los filtros, con los datos cargados ahora."""
    if opciones is None:
        return dict(**app.state.modo, fallas=[], estaciones=[], semanas=app.state.semanas, desde=None, hasta=None)
    return dict(**app.state.modo, **opciones(app.state.eventos))


@app.get('/api/linea')
def pronostico_linea(mantenedor: Mantenedor='TODOS', f: dict = Depends(leer_filtros)):
    from collections import Counter, defaultdict
    from modulos.ia.modelo.fallas import calendario_diario, estacion
    from modulos.ia.modelo.linea import ESTACIONES
    from modulos.ia.modelo.predictor import esperados_semana

    periodo = con_filtros(app.state.eventos, dict(f, lugar=None))
    dias = calendario_diario(periodo)
    grupos = defaultdict(list)
    for aviso in periodo:
        if mantenedor == 'TODOS' or aviso['mantenedor'] == mantenedor:
            grupos[estacion(aviso)].append(aviso)
    paradas = [f'Estación {nombre}' for nombre in ESTACIONES[1:]]
    filas = []
    for nombre in paradas + sorted(set(grupos) - set(paradas)):
        avisos = grupos[nombre]
        diario = Counter(str(e.get('fecha_falla') or '')[:10] for e in avisos)
        equipos = Counter(e['objeto'] for e in avisos if e.get('objeto'))
        filas.append(dict(nombre=nombre, parada=nombre in paradas, registrados=len(avisos),
                          alta=sum(str(e.get('prioridad')).upper() == 'ALTA' for e in avisos),
                          esperados=round(esperados_semana([diario[d.isoformat()] for d in dias]), 2) if dias else None,
                          equipos=equipos.most_common(3)))
    return dict(estaciones=filas, desde=dias[0].isoformat() if dias else None,
                hasta=dias[-1].isoformat() if dias else None)


@app.get('/api/tiempos')
def tiempos(mantenedor: Mantenedor='TODOS', f: dict = Depends(leer_filtros)):
    elegidos = seleccionar(mantenedor, f)
    # con una semana o unas fechas elegidas, la serie muestra solo esas semanas
    semanas = [s for s in app.state.semanas if s in {e['semana'] for e in elegidos}] if any(f.values()) else app.state.semanas
    resultado = dict(**app.state.modo,mantenedor=mantenedor,
        series=list(series(elegidos,semanas)),hallazgo=app.state.h3,
        semanas_incompletas=semanas_a_medias())
    if app.state.d2 is not None:
        resultado['verificacion'] = app.state.d2
    return resultado


@app.get('/api/fallas')
def fallas(mantenedor: Mantenedor='TODOS', f: dict = Depends(leer_filtros)):
    if resumen_fallas is not None:
        return dict(**app.state.modo, **resumen_fallas(
            con_filtros(app.state.eventos, f), mantenedor, app.state.calibracion))
    return dict(**app.state.modo,mantenedor=mantenedor,top=[],
        backtest=dict(semana_evaluada=None,brier=None,brier_base=None))


Archivo = Literal['fallas','mantenedores','informe-tiempos','informe-fallas','todo']


def entrega():
    """Genera los Excel y Word de la entrega en una carpeta temporal; se rehace cuando cambian los datos."""
    with app.state.cerrojo:
        if app.state.entrega is None:
            # importación tardía: mantenedores e informes importan este módulo
            from pipeline.informes import generar
            from pipeline.mantenedores import exportar_mantenedores
            from pipeline.reportes import exportar
            carpeta = Path(mkdtemp(prefix='entrega-'))
            eventos, cfg = app.state.eventos, app.state.calibracion
            exportar(eventos, cfg, carpeta/'fallas')
            exportar_mantenedores(eventos, carpeta/'mantenedores')
            generar(eventos, cfg, carpeta/'informes')
            app.state.entrega = carpeta
        return app.state.entrega


def comprimir(destino, archivos, base):
    if not destino.exists():
        def escribir(temporal):
            with ZipFile(temporal, 'w', ZIP_DEFLATED) as z:
                for ruta in archivos:
                    z.write(ruta, ruta.relative_to(base).as_posix())
        with app.state.cerrojo:
            if not destino.exists():
                guardar(destino, escribir)
    return destino


@app.get('/api/descargas/{archivo}')
def descargar(archivo: Archivo, mantenedor: Mantenedor='TODOS'):
    carpeta, modo = entrega(), app.state.modo['modo']
    libros = lambda sub: sorted((carpeta/sub).glob('*.xlsx'))
    if archivo == 'mantenedores' and mantenedor != 'TODOS':
        ruta, nombre = carpeta/'mantenedores'/f'{mantenedor}.xlsx', f'tiempos-{mantenedor}-{modo}.xlsx'
    elif archivo in ('fallas', 'mantenedores'):
        ruta = comprimir(carpeta/'zip'/f'{archivo}.zip', libros(archivo), carpeta/archivo)
        nombre = f"{'fallas-por-sistema' if archivo=='fallas' else 'tiempos-por-mantenedor'}-{modo}.zip"
    elif archivo == 'todo':
        todos = [*libros('fallas'), *libros('mantenedores'), *sorted((carpeta/'informes').glob('*.docx'))]
        ruta, nombre = comprimir(carpeta/'zip'/'todo.zip', todos, carpeta), f'entrega-completa-{modo}.zip'
    else:
        base = 'tiempos-mantenedores' if archivo == 'informe-tiempos' else 'fallas-y-pronosticos'
        ruta, nombre = carpeta/'informes'/f'{base}.docx', f'{base}-{modo}.docx'
    return FileResponse(ruta, filename=nombre)


def historial(mantenedor, f=None):
    if incidentes is None:
        raise HTTPException(503, 'El módulo de incidentes no está instalado')
    with app.state.cerrojo:
        informes, eventos = app.state.informes, con_filtros(app.state.eventos, f)
    return informes, incidentes.filtrar(incidentes.historial(informes, eventos, app.state.calibracion), mantenedor)


try:
    from modulos.ia.modelo.chat import SUGERENCIAS as SUGERENCIAS_CHAT
except ImportError:
    SUGERENCIAS_CHAT = []


@app.get('/api/incidentes')
def ver_incidentes(mantenedor: Mantenedor='TODOS', f: dict = Depends(leer_filtros)):
    informes, filas = historial(mantenedor, f)
    return dict(**app.state.modo, **incidentes.resumen_incidentes(
        informes, con_filtros(app.state.eventos, f), mantenedor, app.state.calibracion, app.state.ilegibles),
        preguntas=list(dict.fromkeys([*SUGERENCIAS_CHAT[:4], *incidentes.ejemplos_de_preguntas(filas)]))[:8])


@app.get('/api/incidentes/preguntar')
def preguntar(q: str = Query('', max_length=300), mantenedor: Mantenedor='TODOS', f: dict = Depends(leer_filtros)):
    _, filas = historial(mantenedor, f)
    respuesta = incidentes.responder(q, filas)
    return dict(**app.state.modo, **{**respuesta, 'filas': respuesta['filas'][:50]})


@app.get('/api/chat')
def chat(q: str = Query('', max_length=300), mantenedor: Mantenedor='TODOS', f: dict = Depends(leer_filtros)):
    from modulos.ia.modelo.chat import conversar, estacion_en, mantenedor_en, tema
    _, filas = historial(mantenedor, f)
    # solo se calcula lo que el tema usa: los tiempos de los seis mantenedores tardan un segundo
    t = tema(q) if q.strip() else 'ayuda'
    # «¿qué va a fallar en Iñaquito?»: la estación nombrada filtra tiempos y fallas (los incidentes la leen solos)
    estacion = estacion_en(q) if t in ('tiempos', 'prediccion', 'repetidas') and not f['lugar'] else None
    if estacion:
        f = {**f, 'lugar': estacion}
    todos = {m: tiempos(m, f) for m in ('TODOS', *EMPRESAS)} if t in ('tiempos', 'confianza') else {}
    # «la falla más común en CAF» usa CAF aunque el selector diga otro
    datos_fallas = fallas(mantenedor_en(q, mantenedor), f) if t in ('prediccion', 'repetidas', 'modelo') else {}
    r = conversar(q, mantenedor, todos, datos_fallas, filas, estacion)
    if not q.strip():
        r['sugerencias'] = list(dict.fromkeys([*r['sugerencias'][:4], *incidentes.ejemplos_de_preguntas(filas)]))[:8]
    return dict(**app.state.modo, **r)


COLUMNAS_EXCEL = {'id': 'Código', 'fuente': 'Fuente', 'fecha': 'Fecha', 'hora': 'Hora', 'categoria': 'Categoría',
    'tipo': 'Tipo de falla', 'sistema': 'Sistema', 'empresa': 'Empresa responsable', 'tren_equipo': 'Tren o equipo',
    'ubicacion': 'Ubicación', 'minutos_atraso': 'Minutos de atraso', 'vueltas_canceladas': 'Vueltas canceladas',
    'vueltas_adicionales': 'Vueltas adicionales', 'detalle': 'Detalle', 'descripcion': 'Descripción',
    'problemas': 'Por revisar', 'archivo': 'Archivo'}


@app.get('/api/incidentes/excel')
def exportar_incidentes(q: str = Query('', max_length=300), mantenedor: Mantenedor='TODOS',
                        f: dict = Depends(leer_filtros)):
    import pandas as pd
    informes, filas = historial(mantenedor, f)
    respuesta = incidentes.responder(q, filas)
    resumen = incidentes.resumen_incidentes(informes, app.state.eventos, mantenedor, app.state.calibracion)
    tabla = lambda registros: pd.DataFrame([{COLUMNAS_EXCEL[k]: '; '.join(v) if isinstance(v, list) else v
        for k, v in r.items() if k in COLUMNAS_EXCEL} for r in registros], columns=list(COLUMNAS_EXCEL.values()))
    hojas = {
        'Respuesta': pd.DataFrame([dict(Pregunta=q or '(todo el historial)', Respuesta=respuesta['respuesta'],
            Filtros=', '.join(respuesta['entendido']), Registros=respuesta['total'], Mantenedor=mantenedor)]),
        'Registros': tabla(respuesta['filas']),
        'Agrupado': pd.DataFrame(respuesta['grupos']),
        'Mayor impacto': tabla(incidentes.impacto(filas)['eventos']),
        'Recurrentes': pd.DataFrame([{**g, 'tipos': ', '.join(g['tipos']), 'fuentes': ', '.join(g['fuentes'])}
                                     for g in incidentes.recurrentes(filas)]),
        'Por revisar': tabla([f for f in filas if f['problemas']]),
        'Descuadres del día': pd.DataFrame(resumen['revisar']['dias']),
    }
    salida = BytesIO()
    with pd.ExcelWriter(salida, engine='openpyxl') as libro:
        for nombre, hoja in hojas.items():
            hoja.to_excel(libro, sheet_name=nombre, index=False)
    nombre = f"incidentes-{mantenedor.lower()}-{app.state.modo['modo']}.xlsx"
    return Response(salida.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nombre}"'})


# Libros agregados desde la página: .xlsx de órdenes o .pdf de informes diarios, con nombre limpio
LIMITE_SUBIDA = 25 * 1024 * 1024
Escenario = Literal['ola-escaleras', 'alstom-lento']


def agregados():
    return sorted(p.name for p in (*libros(subidos()), *ido.pdfs(subidos(), todos=True)))


def mismo_origen(request):
    """Solo la propia página cambia los datos: un formulario de otro sitio trae otro Origin."""
    origen = urlsplit(request.headers.get('origin', ''))
    if origen.scheme != request.url.scheme or origen.netloc != request.headers.get('host'):
        raise HTTPException(403, 'Solo la página de supervisión puede cambiar los datos')


def incorporar(temporal, destino):
    with app.state.mutacion:
        if destino.exists():
            raise HTTPException(409, 'Ya existe un archivo con ese nombre')
        temporal.replace(destino)
        try:
            recargar()
        except Exception as error:
            destino.unlink(missing_ok=True)
            recargar()
            raise HTTPException(422, 'No se pudo procesar el libro') from error


# lo que puede faltar en una orden; se cuenta, pero no entra en los tiempos
FALTAS = {
    'sin_inicio': 'sin fecha de inicio',
    'sin_fin': 'sin fecha de fin',
    'tiempo_negativo': 'con fechas en desorden',
    'prioridad_desconocida': 'con una prioridad que no se reconoce',
}


def revisar_libro(nombre, eventos, excluidos):
    """Qué trae el libro subido y qué registros vienen incompletos, para avisarlo en la página."""
    incompletos = [e for e in eventos if any(b in FALTAS for b in e['banderas'])]
    ejemplos = [dict(id_ot=f"fila {e['fila']}", faltas=['sin fecha de falla: no se usó']) for e in excluidos]
    ejemplos += [dict(id_ot=e['id_ot'], faltas=[FALTAS[b] for b in FALTAS if b in e['banderas']]) for e in incompletos]
    return dict(archivo=nombre, ordenes=len(eventos), semanas=sorted({e['semana'] for e in eventos}),
        sin_fecha_falla=len(excluidos), incompletos=len(incompletos) + len(excluidos),
        faltas=[dict(texto=t, n=n) for b, t in FALTAS.items() if (n := sum(b in e['banderas'] for e in eventos))],
        ejemplos=ejemplos[:5])


def estado_datos():
    return dict(generado_en=app.state.calculado, n_eventos=len(app.state.eventos), agregados=agregados(),
        escenarios=[dict(id=k, titulo=v['titulo'], detalle=v['detalle']) for k, v in escenarios.ESCENARIOS.items()])


@app.get('/api/datos')
def datos():
    return estado_datos()


@app.post('/api/datos')
async def subir(request: Request, nombre: str):
    mismo_origen(request)
    limpio = re.sub(r'[^\w .-]', '_', Path(nombre).name).strip(' .')
    extension = Path(limpio).suffix.lower()
    if extension not in ('.xlsx', '.pdf'):
        raise HTTPException(422, 'Solo se aceptan libros .xlsx o informes diarios en .pdf')
    longitud = request.headers.get('content-length')
    if longitud is not None and not longitud.isdecimal():
        raise HTTPException(422, 'Tamaño de archivo inválido')
    if longitud is not None and int(longitud) > LIMITE_SUBIDA:
        raise HTTPException(413, 'El libro pasa de 25 MB')
    carpeta = subidos()
    carpeta.mkdir(parents=True, exist_ok=True)
    temporal = None
    revision = None
    try:
        with NamedTemporaryFile(dir=carpeta, prefix='.subiendo-', suffix=extension, delete=False) as archivo:
            temporal = Path(archivo.name)
            total = 0
            async for bloque in request.stream():
                total += len(bloque)
                if total > LIMITE_SUBIDA:
                    raise HTTPException(413, 'El libro pasa de 25 MB')
                archivo.write(bloque)
        if extension == '.pdf':
            try:
                informe = await run_in_threadpool(ido.leer, temporal)
            except Exception as error:
                raise HTTPException(422, f'El PDF no se puede leer como un informe diario: {error}') from error
            if not informe['eventos']:
                raise HTTPException(422, 'El informe diario no trae eventos')
        else:
            try:
                eventos, excluidos, _ = await run_in_threadpool(real, [temporal], app.state.calibracion)
            except Exception as error:
                raise HTTPException(422, 'El archivo no se puede leer como un libro de órdenes') from error
            if not eventos:
                raise HTTPException(422, 'El libro necesita las tres columnas de fecha y al menos un aviso válido')
            revision = revisar_libro(limpio, eventos, excluidos)
        await run_in_threadpool(incorporar, temporal, carpeta / limpio)
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)
    return dict(estado_datos(), revision=revision)


@app.delete('/api/datos')
def quitar(request: Request):
    mismo_origen(request)
    with app.state.mutacion:
        for ruta in (*libros(subidos()), *ido.pdfs(subidos(), todos=True)):
            ruta.unlink(missing_ok=True)
        recargar()
    return estado_datos()


@app.get('/api/escenarios/{clave}')
def ver_escenario(clave: Escenario):
    with app.state.cerrojo:
        eventos = list(app.state.eventos)
    libro = escenarios.escribir(clave, [e for e in eventos if not str(e['id_ot']).startswith('ESC-')], BytesIO())
    return Response(libro.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="escenario-{clave}.xlsx"'})


@app.post('/api/escenarios/{clave}')
def aplicar_escenario(clave: Escenario, request: Request):
    mismo_origen(request)
    carpeta = subidos()
    carpeta.mkdir(parents=True, exist_ok=True)
    with app.state.mutacion:
        base = [e for e in app.state.eventos if not str(e['id_ot']).startswith('ESC-')]
        guardar(carpeta / f'escenario-{clave}.xlsx', lambda temporal: escenarios.escribir(clave, base, temporal))
        recargar()
    return estado_datos()


if (ROOT/'modulos/viz/index.html').is_file():
    app.mount('/modulos',StaticFiles(directory=ROOT/'modulos'))
    if (ROOT/'modulos/ia/ui').is_dir():
        app.mount('/ia/ui',StaticFiles(directory=ROOT/'modulos/ia/ui'))
    app.mount('/',StaticFiles(directory=ROOT/'modulos/viz',html=True))
