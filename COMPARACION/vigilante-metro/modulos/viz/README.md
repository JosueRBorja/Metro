# `modulos/viz/`: la página

Una sola página web, sin framework, que muestra el seguimiento de los mantenedores del Metro
de Quito. Funciona sin internet: las librerías y las fuentes están dentro de esta carpeta.

## Qué ve el usuario

1. **Portada**, con la pregunta «¿Qué mantenedor atiende más rápido?» y el **único control**
   de la página: el selector de mantenedor (Todos, ALSTOM, CAF, SIEMENS, EOMMT, CFMQ). Al
   cambiarlo, las secciones se vuelven a cargar con ese mantenedor. La portada tiene una trama
   de puntos y un tren que avanza al bajar por la página, y dos accesos («Hacer una pregunta» y
   «Bajar la entrega»). Los colores son los del sitio del Metro de Quito: azul marino, rojo,
   celeste y fondos gris azulado.
   **Pregunte lo que quiera** (`secciones/preguntas.js`) va primero: una caja para preguntar
   sobre toda la página (tiempos, fallas que se repiten y su predicción, qué tan creíbles son los
   datos e incidentes), con ejemplos. La respuesta sale con su tabla a todo el ancho, y las de
   incidentes con el botón «Exportar a Excel».
2. **Tiempos de atención** (`secciones/tiempos.js`): órdenes del periodo, respuesta y
   atención total medianas de la última semana, y tres gráficos de línea semana a semana:
   - respuesta: del aviso al inicio del trabajo;
   - ejecución: del inicio al fin;
   - atención total: del aviso al fin.

   Cada gráfico tiene una línea por prioridad (todas, alta, media, baja, requerimiento de
   mantenimiento). Se usa la **mediana** porque unos pocos casos de varios días disparan el
   promedio, y el eje es **logarítmico** porque hay mantenedores que responden en minutos y
   otros en días.
3. **Fallas que se repiten**: la dibuja `modulos/ia/ui/fallas.js` (ver `modulos/ia/README.md`).
4. **Qué tan creíbles son los tiempos** (`secciones/hallazgo.js`):
   - el hallazgo principal: qué parte de los avisos de cada mantenedor se responde en
     2 minutos o menos, en barras apiladas por tramo de tiempo;
   - el segundo hallazgo, si la API lo envía: cuántas veces el tiempo que calcula el libro
     del Metro no coincide con el que sale de sus propias fechas, con un ejemplo.

5. **Incidentes de la operación** (`secciones/incidentes.js`), con los Informes Diarios de
   Operaciones (IDO) del operador:
   - cifras del periodo: minutos de atraso, vueltas canceladas, trenes o equipos con 3 o más
     fallas en un mes y registros por revisar;
   - un histograma de las fallas que más se repiten, semana a semana, con la misma falla escrita
     de otra forma contada como una sola;
   - «¿El arreglo aguanta?»: después de cerrar una orden, cuántas veces vuelve la misma falla al
     mismo equipo y a los cuántos días (histograma por plazo, tasa por mantenedor y los equipos
     donde más vuelve);
   - la línea de norte a sur: registros por estación y, entre estaciones, los del túnel ubicados
     por su pozo o salida de emergencia, según el plano de la Primera Línea;
   - los eventos que más afectaron los viajes, las fallas recurrentes y la clasificación de
     cada incidente (tipo de falla, sistema, tren o equipo, ubicación y empresa);
   - los registros incompletos o que no cuadran con el total del día (plegados, se abren al tocar);
   - un botón para cargar el PDF de un informe diario.

   La caja de preguntas y la carga del PDF son controles propios de esta sección: los pide la
   historia de usuario del reto.

Cada gráfico tiene debajo una tabla con los mismos datos («Ver los datos en tabla»), para
quien no pueda o no quiera leer el gráfico.

## Cómo está armada

| Archivo | Qué hace |
|---|---|
| `index.html` | Estructura: cabecera, portada con el selector, las 3 secciones y el pie |
| `estilos.css` | Colores, tipografía y espacios, tomados del sitio del Metro de Quito |
| `carcasa.js` | Crea el selector, habla con la API y monta cada sección |
| `secciones/comun.js` | Lo que comparten las secciones: estados de carga y error, formato de números, lectura de colores, escape de textos |
| `secciones/tiempos.js` | Sección 1 |
| `secciones/hallazgo.js` | Sección 3 |
| `vendor/` | Chart.js 4.6.3 y las fuentes Montserrat y Public Sans, con sus licencias |

### Las secciones son módulos intercambiables

Cada sección es un módulo de JavaScript que exporta:

```js
export default { id, titulo, async mount(el, api), unmount() }
```

`carcasa.js` busca en la página los elementos con `data-modulo="ruta/al/modulo.js"`, importa
cada módulo y llama a `mount` con el elemento donde dibujar y un objeto `api`:

- `api.get(ruta, params)`: pide JSON a la API. Solo acepta `/api/salud`, `/api/tiempos` y
  `/api/fallas`.
- `api.estado.mantenedor`: el mantenedor elegido.
- `api.alCambiar(fn)`: avisa cuando cambia el selector.

Si un módulo falla al cargarse, su sección muestra «Sección no disponible» y el resto de la
página sigue funcionando.

### Datos de prueba y datos reales

Al cargar, la página pide `/api/salud`. Si la API responde en modo de prueba (`"modo":
"stub"`), el pie dice en rojo «Datos generados para pruebas, no son del Metro», para que
nadie confunda los datos de prueba con datos reales.

### Datos vivos y modo demostración

La página consulta `/api/salud` cada 4 segundos. Si la API recalculó (porque alguien editó,
agregó o quitó un libro en la carpeta de datos), los gráficos, la tabla y las descargas se
vuelven a pintar solos.

Con `?demo` en la dirección (`http://localhost:8000/?demo`) aparece además la sección
«Agregar datos»: subir un libro `.xlsx`, quitar lo agregado y probar dos escenarios
hipotéticos. Sin `?demo` la página tiene un solo control, el selector de mantenedor.

### Seguridad

Los textos que llegan de la API, como las descripciones de falla o los números de orden,
salen de celdas del libro de Excel. Antes de ponerlos en la página se escapan con `texto()`
(`secciones/comun.js`), así que una celda con HTML se muestra como texto y no se ejecuta.

## Diseño

- Paleta del sitio del Metro: azul marino `#17295F`, azul `#204784`, rojo `#EC253A`,
  celeste `#6EBCE9`. Están como variables en `estilos.css` y los gráficos las leen de ahí,
  así que un cambio de color se hace en un solo lugar.
- Títulos en Montserrat, texto en Public Sans.
- Los colores de los gráficos se comprobaron para que se distingan también con daltonismo.
  Ninguna información depende solo del color: hay leyenda, etiquetas y tabla.
- Controles de al menos 44 px de alto, foco visible con teclado, y sin animaciones si el
  sistema pide movimiento reducido.
- En celular la cabecera deja de estar fija y las tablas anchas pasan a fichas o se
  desplazan dentro de su caja.

## Cómo verla

La sirve la API (ver el README de la raíz): con la API corriendo, se abre
`http://127.0.0.1:8000/`. Para apuntar a otra API se agrega `?api=http://host:puerto` a la
dirección.
