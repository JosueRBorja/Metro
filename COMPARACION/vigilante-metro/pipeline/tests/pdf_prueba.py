"""PDF mínimo con forma de Informe Diario de Operaciones, para probar sin datos del Metro."""

ENCABEZADO = ['Código de reporte', 'Hora de inicio evento/incidente', 'Hora de fin evento/incidente',
              'Minutos de atraso', 'Vueltas canceladas', 'Vueltas adicionales', 'Ubicación', 'Tren o sistema',
              'Especificación', 'Persona que reporta', 'Evento', 'Descripción']
TOTALES = ['Pasajeros transportados [pax]', 'Kilómetros', 'Consumo', 'Vueltas Programadas [VP]',
           'Vueltas Canceladas [VC]', 'Vueltas Adicionales [VA]', 'Minutos de atraso [min]',
           'No. Trenes con atraso', 'No. Trenes evacuados', 'Pax/km', 'kWh/pax', 'Grado']


def informe(eventos, fecha='15/10/2026', codigo='IDO-2026-999', totales=None):
    """`eventos`: filas de 12 celdas, en el orden del encabezado."""
    totales = totales or ['200000', '7000', '90000', '163', '0.50', '0.50', '7', '1', '0', '28', '0.4', '100%']
    filas = [[f'INFORME DIARIO DE OPERACIONES PLMQ (IDO) {codigo}'], [f'Fecha {fecha}', 'Dia miércoles'],
             TOTALES, totales, ENCABEZADO, *eventos]
    return pdf(filas)


def pdf(filas, x0=50.0, x1=770.0, alto=20.0, arriba=560.0):
    """Cada fila se dibuja entre rayas de borde a borde; sus celdas reparten el ancho por igual."""
    ops = []
    for i, fila in enumerate(filas):
        y = arriba - i * alto
        ops.append(f'{x0} {y} m {x1} {y} l S')
        ancho = (x1 - x0) / len(fila)
        for j in range(len(fila) + 1):
            ops.append(f'{x0 + j * ancho:.2f} {y} m {x0 + j * ancho:.2f} {y - alto} l S')
        for j, celda in enumerate(fila):
            ops.append(f'BT {x0 + j * ancho + 1:.2f} {y - 12} Td /F1 4 Tf <{celda.encode("latin-1").hex()}> Tj ET')
    fondo = arriba - len(filas) * alto
    ops.append(f'{x0} {fondo} m {x1} {fondo} l S')
    contenido = '\n'.join(ops).encode('latin-1')
    cmap = b'begincmap\n1 beginbfrange\n<00> <FF> <0000>\nendbfrange\nendcmap'
    objetos = [
        b'<</Type/Catalog/Pages 2 0 R>>',
        b'<</Type/Pages/Kids[3 0 R]/Count 1>>',
        b'<</Type/Page/Parent 2 0 R/Resources<</Font<</F1 5 0 R>>>>/MediaBox[0 0 842 595]/Contents 4 0 R>>',
        b'<</Length %d>>stream\n' % len(contenido) + contenido + b'\nendstream',
        b'<</Type/Font/Subtype/Type1/BaseFont/Helvetica/FirstChar 0/Widths[' + b' 500' * 256 + b']/ToUnicode 6 0 R>>',
        b'<</Length %d>>stream\n' % len(cmap) + cmap + b'\nendstream',
    ]
    cuerpo = b'%PDF-1.4\n' + b''.join(b'%d 0 obj\n' % (i + 1) + o + b'\nendobj\n' for i, o in enumerate(objetos))
    return cuerpo + b'trailer<</Root 1 0 R>>\n%%EOF\n'
