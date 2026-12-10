# `modulos/ia/`: fallas que se repiten y su predicción

Esta carpeta responde la segunda pregunta de la página: **¿qué fallas se repiten, dónde,
a qué hora y qué tan probable es que vuelvan la semana que viene?**

Tiene dos partes:

| Carpeta | Lenguaje | Qué hace |
|---|---|---|
| `modelo/` | Python 3.11, solo biblioteca estándar | Clasifica cada falla, cuenta sus avisos por semana, predice la próxima semana y mide si la predicción acierta |
| `ui/` | JavaScript (módulo ES) y CSS | Dibuja la sección 2 de la página con lo que devuelve `/api/fallas` |
| `tests/` | Python, `unittest` | 30 pruebas del modelo |

No usa servicios externos ni librerías de terceros: todo se calcula en la máquina, con
reglas que se pueden leer y explicar.

## Cómo fluye la información

```
Libro de Excel del Metro ──► pipeline/ (lee y normaliza) ──► eventos
                                                               │
                                     modulos/ia/modelo/resumen_fallas(eventos, mantenedor)
                                                               │
                                     api/  GET /api/fallas?mantenedor=X  ──► JSON
                                                               │
                                     modulos/ia/ui/fallas.js  ──► sección 2 de la página
```

Un **evento** es una orden de trabajo ya normalizada por `pipeline/`. El modelo usa estos
campos: `falla` (el nombre de la falla), `ubicacion`, `fecha_falla` (ISO 8601), `semana`
(`AAAA_SS`), `mantenedor`, `sistema`, `clase_elemento` y, si existe, `descripcion` (las
columnas «Desc. breve falla» y «Desc. detallada de falla» del libro, unidas).

## Qué hace cada paso

### 1. Clasificar la falla (`modelo/clasificador.py`)

El reto pide una «clase de elemento» para cada falla, y advierte que categorías como
«Infraestructura» son demasiado generales para ver qué se repite.

Al revisar el libro se vio cómo usa el Metro la columna «Clase elemento»:

- Casi todas las fallas tienen un nombre específico («Monedas trabadas», «Fallo ATO») y la
  columna repite ese mismo nombre. Esas fallas ya dicen qué falló.
- Solo la falla genérica «Infraestructura» trae una categoría de verdad, en mayúsculas
  («PUERTAS, CERRADURAS Y ACCESOS», «FILTRACIONES, HUMEDAD Y AGUA»…). Cuando el operador
  no eligió ninguna, queda como «Otra falla».

Por eso la regla es:

| Caso | Clase que se asigna |
|---|---|
| Falla específica | Su sistema (SIR, señalización ferroviaria, material rodante…) |
| Falla genérica con categoría del Metro | Esa categoría |
| Falla genérica sin categoría («Otra falla») | La categoría cuyas palabras clave más se mencionan en su descripción |
| Ninguna palabra coincide | `SIN_CLASE` |

La descripción se escribe a mano, así que la búsqueda compara palabra por palabra y tolera
lo que suele salir mal al tipear:

- mayúsculas y tildes: «FILTRACION» encuentra «filtración»;
- plurales y derivados: «puerta» encuentra «puertas»;
- errores de tipeo: «filtarcion» o «cerrdura» encuentran la palabra correcta. Se tolera una
  letra de más, de menos, cambiada o invertida en claves de 6 letras o más, y dos en claves
  de 9 o más. Siempre debe coincidir la primera letra. Las claves cortas no toleran errores,
  porque un error cambia el sentido («malla» y «falla», «techo» y «hecho»);
- partes de otra palabra no cuentan: «puerta» no encuentra «compuerta».

Gana la categoría con más menciones. En empate gana la que aparece primero en la lista.

Las palabras clave están en `modelo/palabras_clave.json`, una lista por cada categoría del
Metro. Si `data/calibracion.example.json` trae la clave `palabras_clave`, se usa esa. Agregar
una palabra o una categoría es editar el JSON, sin tocar código.

**Cómo se comprobó:** las fallas genéricas que sí traen categoría del Metro sirven de examen.
Se les borró la categoría, se clasificaron solo con su descripción y se comparó el
resultado con lo que había puesto el Metro: coincidieron en casi todas. Para medir los
errores de tipeo se repitió la prueba alterando al azar letras en las descripciones: con la
tolerancia, el acierto casi no cambia aunque 4 de cada 10 palabras largas estén mal
escritas; sin ella, cae de forma notoria. Con el lote de prueba, las fallas genéricas que
quedan sin clase están por debajo de la meta de 15 %. Las palabras se ajustaron mirando ese
mismo lote, así que con un lote nuevo conviene repetir la comprobación.

### 2. Agrupar y contar (`modelo/fallas.py`)

Para el mantenedor elegido (o todos):

- Se agrupan los avisos por nombre de la falla. Las genéricas se separan por su clase
  («Infraestructura: puertas, cerraduras y accesos»), para que no se mezclen en una sola fila.
- Cada grupo cuenta sus avisos por semana. Las semanas son las mismas para todos los grupos,
  así que una semana sin avisos cuenta como 0.
- **Dónde:** las 5 ubicaciones con más avisos.
- **Cuándo:** los avisos por franja de 3 horas (`00-03`, `03-06`, …) según la hora local de Quito (-05:00, sin cambio de horario); una fecha que llegue en otra zona se convierte antes. En pantalla se lee «6:00 a 9:00».
- **Mismo nombre, distinta escritura:** fallas y ubicaciones que solo cambian en mayúsculas, tildes, signos o espacios se cuentan juntas y se muestran con la forma más frecuente. En los nombres de falla también da igual «Falla de», «Fallo de» o «Fallo» al inicio, y los sinónimos de `SINONIMOS` («impresora» e «impresión»).
- **Tendencia:** se compara el promedio de la segunda mitad de las semanas con el de la
  primera. Si sube más de 25 % es `creciente`, si baja más de 20 % es `decreciente`; si no,
  `estable`. Se pide además una diferencia de al menos medio aviso por semana, para que
  pasar de 0 a 1 no cuente como tendencia.
- Se ordenan por número de avisos y se devuelven las 10 primeras.

### 3. Predecir la próxima semana (`predecir_dias` en `modelo/predictor.py`)

La pregunta es binaria: ¿habrá al menos un aviso de esta falla la semana que viene? Por eso
se cuentan **días con aviso**, no avisos: una falla que dispara diez avisos en una mañana
no es diez veces más probable la semana siguiente.

1. **Probabilidad diaria:** días con al menos un aviso entre los días del libro, sumando
   14 días ficticios con una probabilidad base de 5 % (`DIAS_BASE`, `Q_BASE`). El ajuste
   evita dar por segura una falla vista una sola vez o hace pocos días. Ejemplo: 3 días con
   aviso en 28 → `q = (3 + 0,7) / 42 ≈ 0,088`.
2. **Probabilidad semanal:** `p = 1 − (1 − q)^7`. Con `q ≈ 0,088`, `p ≈ 0,48`.
3. **Límites:** `p` se limita a [0,02; 0,98]. Con unas semanas de historia ninguna certeza
   absoluta está justificada.

Se usan todos los días del libro, también los de las semanas que el corte deja a medias:
contar por días no se confunde con una semana incompleta. Se devuelven dos semanas futuras
con la misma probabilidad; el formato deja lugar para agregar tendencia. Cada ficha trae
también `esperados`, los avisos por semana al ritmo observado, con más peso para los días
recientes (el peso de un día se reduce a la mitad cada 14 días, `VIDA_MEDIA`). Lo usan los Excel.

**Cómo se eligió.** Se compararon, con los datos reales, la media móvil semanal de Poisson
de la versión anterior (`predecir`, se conserva), una tasa diaria de Poisson con y sin
olvido, y días con aviso con y sin ajuste, variando sus parámetros. Días con aviso y ajuste
tuvo el menor error en todos los cortes. La mejora frente a la versión anterior se muestra
en la presentación con los datos del Metro; no se publica aquí.

**Por qué no un modelo más complejo:** con unas semanas de datos no hay cómo validar una
red neuronal ni un modelo de series de tiempo. Un modelo simple que se puede comprobar vale
más que uno sofisticado que no.

### 4. Comprobar si la predicción sirve (`backtest_dias` en `modelo/predictor.py`)

1. **Origen móvil:** para cada día del libro, desde el día 14 hasta 7 días antes del final,
   se predice con los días anteriores la probabilidad de cada falla para los 7 días
   siguientes. Solo entran las fallas que ya habían aparecido.
2. Se compara con lo que pasó: 1 si hubo algún aviso en esos 7 días, 0 si no.
3. Se mide el error con el **puntaje de Brier**: el promedio de `(p − resultado)²`. 0 es
   acertar siempre; 0,25 es lo que se obtiene diciendo 50 % a todo.
4. Se hace lo mismo con un **modelo ingenuo**: «si hubo aviso en los últimos 7 días, habrá;
   si no, no» (también limitado a [0,02; 0,98]).

La página muestra los dos puntajes y cuántos pronósticos se compararon. Si el modelo no
mejora al ingenuo, la página lo dice tal cual.

**Semanas del Metro.** Las semanas van de miércoles a martes, igual que la columna
SEMANA EOMMT del libro: es `WEEKNUM(fecha; 2)` del día dos días antes (el miércoles 7/10/2026
y el martes 13/10 son la `2026_41`). La regla se comprobó contra las 2.883 órdenes del libro,
sin una sola diferencia, y sirve también para libros que no traen esa columna.

**Semanas a medias.** Si un libro empieza otro día que miércoles o termina otro día que
martes, esa semana del borde queda a medias. Sale de la serie semanal y de la tendencia:
con días faltantes parece una caída de avisos que no existe. Sus avisos
sí se cuentan en el total, el lugar, la hora y la predicción, que va por días. La
predicción es para las dos semanas que siguen a la última del libro (si el libro termina el
martes de la semana 44, se predicen la 45 y la 46). La API lo indica en
`semanas_incompletas` y la página lo explica bajo la tabla.

**Debilidad conocida.** Las fallas llegan en rachas. Contar días con aviso lo suaviza, pero
una racha larga reciente todavía puede pesar menos de lo que debería, porque todos los días
del libro pesan igual (con olvido el error fue mayor en los datos reales).

## Lo que devuelve (`/api/fallas`)

```json
{ "modo": "stub", "mantenedor": "SIEMENS",
  "top": [ { "falla": "Fallo rectificador batería", "clase_elemento": "ENERGÍA", "n": 8,
             "serie": [ {"semana": "2026_41", "n": 0} ],
             "por_ubicacion": [ {"ubicacion": "…", "n": 3} ],
             "por_franja_horaria": [ {"franja": "06-09", "n": 2} ],
             "prediccion": [ {"semana": "2026_46", "p_ocurrencia": 0.12},
                             {"semana": "2026_47", "p_ocurrencia": 0.12} ],
             "tendencia": "creciente" } ],
  "backtest": { "semana_evaluada": null, "dias": 28, "pronosticos": 1000, "brier": 0.18, "brier_base": 0.34,
                "aciertos": 0.72, "aciertos_base": 0.64 },
  "semanas_incompletas": [] }
```

`top` tiene como máximo 10 fallas; `p_ocurrencia` está entre 0,02 y 0,98. Las semanas
futuras siguen la misma numeración que el Metro (SEMANA EOMMT) y cruzan bien el fin
de año: después de la `2026_53` viene la `2027_01`.

Para conectarlo en la API basta con:

```python
from modulos.ia.modelo import resumen_fallas

@app.get('/api/fallas')
def fallas(mantenedor: Mantenedor = 'TODOS'):
    return dict(**app.state.modo, **resumen_fallas(app.state.eventos, mantenedor, CALIBRACION))
```

`CALIBRACION` es el JSON de `data/calibracion.example.json` ya leído. Para clasificar las fallas
genéricas sin categoría, cada evento necesita `descripcion`: las columnas «Desc. breve falla» y
«Desc. detallada de falla» unidas con un espacio. Con 3 000 avisos el
cálculo tarda unos milisegundos, así que no hace falta guardarlo en caché.

## La sección 2 en la página (`ui/`)

`ui/fallas.js` sigue el mismo formato que las demás secciones: exporta
`{ id, titulo, mount(el, api), unmount() }`. Al montarse pide `/api/fallas` con el
mantenedor elegido y vuelve a pedirlo cuando el selector cambia.

Muestra:

- Una frase arriba de la tabla, escrita sola a partir de los datos: cuántas fallas van en
  aumento, cuál sube más (con su promedio semanal en la primera y la segunda mitad del
  periodo) y cuántas van a la baja. Ejemplo: «Van en aumento 3 de las 10 fallas. La que más
  sube es «Fallo ATO»: de 6 a 8 avisos por semana en promedio, de la primera a la segunda
  mitad del periodo. Una va a la baja.» Usa la misma comparación que la columna Tendencia,
  así que la frase y la tabla nunca se contradicen.
- Una tabla con las 10 fallas: avisos, mini gráfico por semana, tendencia (flecha y
  palabra, nunca solo color), la ubicación y la franja horaria con más avisos, y la
  probabilidad para la próxima semana.
- Debajo, «¿Acierta la predicción?»: los dos puntajes de Brier y una frase con el resultado.
- En pantallas angostas, cada falla pasa a ser una ficha para que no haya que desplazarse
  de lado.

Los textos que vienen del libro (descripciones, ubicaciones) se escapan antes de mostrarse.
Los estilos están en `ui/fallas.css`, que el módulo carga solo, y usan los colores y
espacios definidos en `modulos/viz/estilos.css`.

## Cómo probarlo

Desde la raíz del repositorio:

```
python -m unittest discover -s modulos/ia/tests -t .
```

Las pruebas cubren la clasificación (falla específica, categoría del Metro, tildes, errores
de tipeo, palabras cortas, menciones, sin coincidencia, separación de las genéricas), los
nombres de falla equivalentes,
la predicción por días con aviso, la de Poisson, los límites, el Brier, los dos backtest, las semanas que
cruzan el fin de año, las franjas, la tendencia, el máximo de 10 fallas, la semana a medias y el caso sin datos.

## Incidentes de la operación (`modelo/incidentes.py`)

Junta en un solo historial los eventos del Informe Diario de Operaciones (IDO), la bitácora
de incidencias del mismo PDF y los avisos de falla de las órdenes de trabajo. Todo con reglas
locales, sin servicios externos.

- **Clasificación.** Cada registro sale con tipo de falla, sistema, tren o equipo, ubicación y
  empresa responsable. El tipo se busca primero en el resumen del evento y luego en la
  descripción («agujas» gana a «freno», porque el freno es la consecuencia). La empresa sale
  del sistema, y `mapa_mantenedor` de la calibración manda sobre la tabla del módulo. El tren
  se reconoce escrito como «UT 08», «T508/UT08» o «UT-8». Apertura, cierre y tren de estrategia
  quedan como operación, no como falla.
- **Registros por revisar.** Sin código, sin hora o con la hora de fin antes que la de inicio,
  sin minutos o vueltas, atraso mayor que la duración, sin ubicación, sin persona que reporta,
  evento «Otro» sin detalle; en los avisos, las fechas que faltan. Además, los días cuyo total
  de atraso o vueltas no coincide con la suma de sus eventos.
- **Impacto.** Eventos y tipos de falla ordenados por minutos de atraso y vueltas canceladas.
- **Recurrencia.** El mismo tren o equipo con 3 fallas o más en un mes.
- **Preguntas.** `responder` reconoce tren, mes, año, empresa, fuente, estación, sistema y tipo
  de falla; sabe contar, sumar atraso o vueltas canceladas, agrupar («¿qué tren…?», «¿qué
  estación…?») y listar recurrentes o incompletos. Dice en palabras qué entendió, y si no
  reconoce nada lo avisa en vez de inventar.

Pruebas: `python -m unittest modulos/ia/tests/test_incidentes.py`.

## La línea (`modelo/linea.py`)

Las 15 estaciones de la Primera Línea de sur a norte, más Talleres y Cocheras, y en qué tramo está
cada pozo de bombeo, pozo de ventilación y salida de emergencia, tomado del plano de la línea.
`en_la_linea` cuenta los registros por estación y por tramo del túnel; lo que no está en el plano
(PCC, «Túnel» sin más detalle) se lista aparte. Pruebas: `python -m unittest modulos/ia/tests/test_linea.py`.

## Conversación (`modelo/chat.py`, ruta `/api/chat`)

Una sola caja de preguntas para todo lo que muestra la página. `conversar` busca el tema que nombra la
pregunta (confiabilidad de los tiempos, aciertos de la predicción, probabilidad de la próxima semana,
fallas que se repiten, tiempos de atención) y, si no nombra ninguno, la responde con el historial de
incidentes. Devuelve la frase, una tabla con el detalle y preguntas de ejemplo; las de incidentes se
pueden bajar a Excel. Son reglas locales: no hay un modelo de lenguaje detrás.

Pruebas: `python -m unittest modulos/ia/tests/test_chat.py`.

## Límites conocidos

- Las preguntas se entienden con reglas: una pregunta con palabras que no están en las reglas
  devuelve todo el historial y lo avisa.

- Con unas semanas de datos, el backtest compara cerca de un millar de pronósticos, pero
  todos del mismo mes. Es una señal, no una prueba estadística.
- Una racha larga reciente pesa igual que una vieja (ver la debilidad conocida).
- Fallas con la misma causa pero distinta redacción cuentan como fallas distintas (las que
  solo cambian en mayúsculas, tildes, signos, espacios, el arranque «Falla de/Fallo» o un
  sinónimo de la lista sí se juntan). No se unen nombres solo por parecerse: «Fallo
  comunicación SCE» y «Fallo comunicación SIV» son equipos distintos.
- Sin el campo `descripcion`, las fallas genéricas sin categoría del Metro quedan sin clase.
- La probabilidad no usa la estación del año ni el día de la semana: con 5 semanas no hay
  cómo estimarlos.
