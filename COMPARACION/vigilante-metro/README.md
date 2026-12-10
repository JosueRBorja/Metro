# Vigilante Metro

Seguimiento de mantenedores y predicción de fallas para la Primera Línea del Metro de Quito
(hackatón, Track 1 Inteligencia Artificial).

- Funciona con datos sintéticos hasta que haya datos oficiales autorizados.
- Los datos del Metro no se versionan en este repositorio (`data/raw/` está ignorado).

## Pipeline y API local

Desde la carpeta del proyecto, instale las dependencias y arranque con:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MODO = 'stub'
& .\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 18654
```

Abra [la demo local](http://127.0.0.1:18654/?demo). Use **Pronóstico** para revisar
fallas recurrentes, **Mantenedores** para consultar tiempos y descargar informes,
**Asistente IA** para preguntas e incidentes, **Ingresar datos** para subir archivos,
y **Modelo** para revisar la validación. El parámetro `?demo` muestra los escenarios
hipotéticos en **Ingresar datos**.
La API usa datos sintéticos por defecto. Consulte `/api/salud` y
`/api/tiempos?mantenedor=CAF`. La ruta `/api/fallas?mantenedor=CAF` entrega
las 10 fallas más recurrentes con su probabilidad para las dos semanas siguientes.

El tablero compara el Brier del modelo y el de una regla de persistencia para
cada horizonte. El detalle por fecha de corte incluye el número de pronósticos
y el acierto con umbral de 50 %. La segunda semana exige catorce días observados
después del corte. La validación usa solo las fallas que ya habían aparecido
antes de cada corte y responde a los filtros del tablero.

Los Informes Diarios de Operaciones (IDO) en PDF se leen con `pipeline/ido.py`, sin
programas externos: cualquier `*IDO*.pdf` dentro de `METRO_ORIGEN` (también en subcarpetas)
entra solo, y en modo de prueba se usan informes inventados. `pipeline/pdf.py` reconstruye las
tablas del PDF por sus bordes; no lee PDF escaneados.

Para probar con un libro local, configure `MODO=real` y `METRO_ORIGEN` con
la ruta al XLSX, RAR o carpeta de XLSX. La apertura de RAR requiere un
`tar` con soporte para ese formato. Para exportaciones repetidas se usa
la fecha de modificación del archivo, con el nombre como desempate.
El Parquet y el CSV de exclusiones se guardan en `data/procesado/`.
Configure `METRO_PROCESADO` para guardarlos en otra carpeta local.

Ejecute `python -m pipeline.reportes` para generar los libros Excel en
`salida/stub/` o `salida/real/` (configure `METRO_SALIDA` para cambiar la
carpeta). Se conserva la semana del libro cuando está disponible.

- **Fallas por sistema:** ocho libros (`ENERGÍA_MEX`, …, `MIN`, `SIR`). Las
  hojas ALTA, MEDIA, BAJA, MANTENIMIENTO y TOTAL tienen una fila por semana y
  una columna por falla con su frecuencia. Debajo van las filas `AAAA_SS_p`
  con los avisos esperados de las dos semanas siguientes y
  `Probabilidad_semSS (%)` con la probabilidad de que ocurra al menos uno.
  La hoja ANÁLISIS resume las 10 fallas más recurrentes: ubicación y franja
  horaria principal (hora de Quito), primera y última fecha, tendencia y
  probabilidad.
- **Tiempos por mantenedor:** un libro por empresa en `mantenedores/`, con una
  hoja por semana y, por sistema y prioridad, las órdenes y el promedio y el
  acumulado de respuesta, ejecución y atención total en minutos.

Ejecute `python -m pipeline.informes` para generar en `informes/` los dos
informes Word: evolución de tiempos por mantenedor y prioridad, y fallas por
sistema y prioridad con tendencias, ubicaciones, franjas, pronósticos y
recomendaciones de mantenimiento según reglas explícitas.

Cada aviso se asigna a un solo libro de sistema. Los sistemas que el reto no
nombra se agrupan de forma provisional según
`reportes.electromecanica_provisional` y
`reportes.telecomunicaciones_provisional` de la calibración. El comando informa
cuántos quedan fuera de los ocho grupos.

Las semanas son las del Metro, de miércoles a martes (columna SEMANA EOMMT),
calculadas desde la fecha del aviso. Si un libro empieza o termina a mitad de
semana, la semana parcial queda fuera de la tendencia semanal. El pronóstico
diario sí usa los días observados del libro. En `/api/salud`,
`calidad.sin_clase` es la proporción sin etiqueta registrada en el origen o en
el evento, y sirve como indicador de completitud del registro.

Pendientes de validación operativa: la asignación de PCI, control de acceso,
CCTV e información al viajero, el alcance de Electromecánica y el tratamiento
de «MNTO. PREVENTIVO» dentro de «MANTENIMIENTO».

Bibliotecas del producto: pandas, openpyxl, PyArrow, FastAPI, Uvicorn,
Chart.js, Montserrat y Public Sans. HTTPX se usa para pruebas.

## Demo de seis minutos

1. **0:00–0:45.** Explique cómo el supervisor compara los tiempos de cinco
   empresas a partir de las órdenes semanales.
2. **0:45–2:00.** Elija un mantenedor y una prioridad. Compare respuesta,
   ejecución y atención total entre dos semanas.
3. **2:00–3:20.** Abra una falla recurrente y señale su ubicación y franja.
   Muestre las dos semanas de pronóstico y abra los cortes de validación.
4. **3:20–5:05.** Cargue un segundo libro autorizado desde «Agregar datos».
   Para ensayar en modo sintético, descargue primero el libro de un escenario
   con «Ver el libro» y súbalo desde «Elegir archivos».
5. **5:05–6:00.** Descargue la entrega y cierre con una decisión concreta,
   como revisar el preventivo del equipo que vuelve a fallar en el mismo lugar.

Para ensayar con datos autorizados, guárdelos fuera del repositorio, configure
`MODO=real` y `METRO_ORIGEN`, y use un segundo libro autorizado para la carga.
Las métricas de la demo sintética describen solamente los datos de prueba.
