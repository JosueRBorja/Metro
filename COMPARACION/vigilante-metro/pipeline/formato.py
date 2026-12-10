"""Formato común de los libros Excel y los informes Word: que se lean sin esfuerzo."""

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# colores de la página: azul marino del Metro, celeste suave y gris de notas
MARINO = '17295F'
CELESTE = 'E8F1FA'
GRIS = '5B6478'
ENCABEZADO = Font(bold=True, color='FFFFFF')
FONDO_ENCABEZADO = PatternFill('solid', fgColor=MARINO)
FONDO_PREDICCION = PatternFill('solid', fgColor=CELESTE)
LINEA = Border(bottom=Side(style='thin', color='C9D3E3'))
MINUTOS = '#,##0.0'


def encabezado_excel(hoja, ancho_columna=16, ancho_primera=24, alto_linea=15, columnas_texto=1):
    """Primera fila en azul marino y con el texto ajustado; la altura alcanza para el título más largo."""
    lineas = 1
    for celda in hoja[1]:
        celda.font = ENCABEZADO
        celda.fill = FONDO_ENCABEZADO
        celda.alignment = Alignment(wrap_text=True, vertical='center',
                                    horizontal='left' if celda.column <= columnas_texto else 'center')
        ancho = ancho_primera if celda.column == 1 else ancho_columna
        hoja.column_dimensions[get_column_letter(celda.column)].width = ancho
        # caracteres por línea ≈ ancho de la columna; se redondea hacia arriba
        lineas = max(lineas, -(-len(str(celda.value or '')) // max(int(ancho) - 2, 1)))
    hoja.row_dimensions[1].height = alto_linea * min(lineas, 6) + 6
    hoja.freeze_panes = 'B2'


def filas_excel(hoja, desde=2, formato=None, fondo=None, negrita=False):
    """Da formato a las filas de datos: línea fina abajo, números alineados y, si se pide, un fondo."""
    for fila in hoja.iter_rows(min_row=desde, max_row=hoja.max_row):
        for celda in fila:
            celda.border = LINEA
            if fondo is not None:
                celda.fill = fondo
            if negrita:
                celda.font = Font(bold=True)
            if celda.column > 1 and formato and isinstance(celda.value, (int, float)):
                celda.number_format = formato


def nota_excel(hoja, texto):
    """Nota al pie, separada por una fila en blanco y en gris."""
    hoja.append([])
    hoja.append([texto])
    hoja.cell(hoja.max_row, 1).font = Font(italic=True, color=GRIS)


def duracion(minutos):
    """Minutos → «45 s», «12,5 min», «5 h 20 min» o «2 d 3 h»."""
    if minutos is None:
        return '—'
    if minutos < 1:
        return f'{round(minutos * 60)} s'
    if minutos < 60:
        return f'{minutos:.1f} min'.replace('.', ',')
    if minutos < 1440:
        horas, resto = divmod(round(minutos), 60)
        return f'{horas} h {resto} min' if resto else f'{horas} h'
    dias, resto = divmod(round(minutos / 60), 24)
    return f'{dias} d {resto} h' if resto else f'{dias} d'


def documento_word(doc):
    """Letra sans de 11 puntos, títulos en azul marino y márgenes de 2 cm."""
    for estilo in ('Normal', 'List Bullet'):
        doc.styles[estilo].font.name = 'Calibri'
        doc.styles[estilo].font.size = Pt(11)
    for estilo in ('Title', 'Heading 1', 'Heading 2'):
        doc.styles[estilo].font.name = 'Calibri'
        doc.styles[estilo].font.color.rgb = RGBColor.from_string(MARINO)
    doc.styles['Normal'].paragraph_format.space_after = Pt(4)
    doc.styles['Heading 1'].paragraph_format.space_before = Pt(18)
    doc.styles['Heading 2'].paragraph_format.space_before = Pt(10)
    for seccion in doc.sections:
        seccion.left_margin = seccion.right_margin = Pt(57)
        seccion.top_margin = seccion.bottom_margin = Pt(57)


def _sombrear(celda, color):
    propiedades = celda._tc.get_or_add_tcPr()
    sombra = OxmlElement('w:shd')
    sombra.set(qn('w:val'), 'clear')
    sombra.set(qn('w:color'), 'auto')
    sombra.set(qn('w:fill'), color)
    propiedades.append(sombra)


def tabla_word(doc, cabecera, filas, anchos=None):
    """Tabla con encabezado azul marino, filas alternadas en celeste y letra de 9,5 puntos."""
    tabla = doc.add_table(rows=1, cols=len(cabecera))
    tabla.style = 'Table Grid'
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    # anchos fijos: Word respeta el ancho de cada celda solo si la tabla no se ajusta sola
    tabla.autofit = False
    for celda, texto in zip(tabla.rows[0].cells, cabecera):
        celda.text = ''
        corrida = celda.paragraphs[0].add_run(str(texto))
        corrida.bold = True
        corrida.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _sombrear(celda, MARINO)
    # el encabezado se repite si la tabla pasa a otra página
    repetir = OxmlElement('w:tblHeader')
    repetir.set(qn('w:val'), 'true')
    tabla.rows[0]._tr.get_or_add_trPr().append(repetir)
    for i, valores in enumerate(filas):
        celdas = tabla.add_row().cells
        for celda, valor in zip(celdas, valores):
            celda.text = '' if valor is None else str(valor)
            if i % 2:
                _sombrear(celda, CELESTE)
    for fila in tabla.rows:
        for j, celda in enumerate(fila.cells):
            for parrafo in celda.paragraphs:
                parrafo.paragraph_format.space_after = Pt(0)
                for corrida in parrafo.runs:
                    corrida.font.size = Pt(9.5)
            if anchos:
                celda.width = Pt(anchos[j])
    if anchos:
        for columna, ancho in zip(tabla.columns, anchos):
            columna.width = Pt(ancho)
    doc.add_paragraph()
    return tabla
