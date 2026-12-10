"""Reglas de priorización para la revisión de mantenimiento."""


def agregar_recomendaciones(doc, sistemas):
    from modulos.ia.modelo.incidentes import lugar as legible

    doc.add_heading('Recomendaciones de mantenimiento', 1)
    doc.add_paragraph(
        'Estas reglas generan propuestas para revisión técnica. Las probabilidades corresponden '
        'a la recurrencia semanal de los avisos observados.'
    )
    reglas = (
        'Tendencia creciente y probabilidad de al menos 70 % en cualquiera de las dos semanas. '
        'Evaluar aumentar la frecuencia preventiva en la ubicación más recurrente.',
        'Tendencia decreciente y probabilidad de 20 % o menos en ambas semanas. '
        'Evaluar espaciar las tareas preventivas tras revisar criticidad e historial.',
        'Una ubicación concentra más del 30 % de los avisos de la falla. Revisar ese punto.',
    )
    for regla in reglas:
        doc.add_paragraph(regla, 'List Bullet')
    for sistema, fichas in sistemas.items():
        doc.add_heading(sistema.replace('_', ' '), 2)
        acciones = []
        for ficha in fichas:
            probs = [p['p_ocurrencia'] for p in ficha['prediccion']]
            principales = [u for u in ficha['por_ubicacion'] if u['ubicacion'] != 'Sin ubicación']
            ubicacion = max(principales, key=lambda u: u['n'], default=None)
            lugar = legible(ubicacion['ubicacion']) if ubicacion else 'ubicación por verificar'
            falla = ficha['falla']
            if probs and ficha['tendencia']=='creciente' and max(probs)>=.70:
                acciones.append(f'{falla}. Evaluar mayor frecuencia preventiva en {lugar}.')
            if len(probs)==2 and ficha['tendencia']=='decreciente' and max(probs)<=.20:
                acciones.append(f'{falla}. Evaluar espaciar las tareas en {lugar} según la criticidad.')
            if ubicacion and ficha['n'] and ubicacion['n']/ficha['n']>.30:
                cuota = ubicacion['n']/ficha['n']
                acciones.append(f'{falla}. Revisar {lugar}, que concentra el {cuota:.0%} de los avisos.')
        for accion in acciones:
            doc.add_paragraph(accion, 'List Bullet')
        if not acciones:
            doc.add_paragraph('Ninguna falla del top 10 cumple las reglas con los datos disponibles.')
