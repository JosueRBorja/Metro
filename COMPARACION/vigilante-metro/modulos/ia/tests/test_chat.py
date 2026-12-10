"""Pruebas de la conversación: python -m unittest modulos/ia/tests/test_chat.py"""

import unittest

from modulos.ia.modelo.chat import conversar, duracion, tema
from modulos.ia.tests.test_incidentes import aviso, evento, informe
from modulos.ia.modelo.incidentes import historial


def serie(semana, n, resp, total):
    return dict(semana=semana, prioridad="TOTAL", n=n, respuesta=dict(mediana_min=resp),
                ejecucion=dict(mediana_min=total - resp), total=dict(mediana_min=total))


TIEMPOS = {m: dict(series=[serie("2026_44", 5, r, r + 60)], hallazgo=dict(umbral_min=2, por_mantenedor=[
    dict(mantenedor=m, prioridad="TOTAL", n=50, evaluable=True, pct_le_umbral=p)]))
    for m, r, p in (("TODOS", 30, 0.2), ("ALSTOM", 600, 0.0), ("CAF", 1, 0.9), ("SIEMENS", 30, 0.1), ("EOMMT", 2, 0.5), ("CFMQ", 40, 0.0))}
FALLAS = dict(top=[dict(falla="Monedas trabadas", clase_elemento="SIR", n=50, tendencia="estable", esperados=12.4,
                        por_ubicacion=[dict(ubicacion="ESTACIÓN QUITUMBE", n=20)], por_franja_horaria=[dict(franja="09-12", n=30)],
                        prediccion=[dict(semana="2026_45", p_ocurrencia=0.9)])],
              backtest=dict(aciertos=0.72, aciertos_base=0.64, brier=0.17, brier_base=0.34, pronosticos=100, dias=28))
FILAS = historial([informe([evento()])], [aviso(i) for i in range(4)])


def preguntar(q, mantenedor="TODOS"):
    return conversar(q, mantenedor, TIEMPOS, FALLAS, FILAS)


class ChatTest(unittest.TestCase):
    def test_cada_pregunta_va_a_su_tema(self):
        casos = {"¿Qué tan creíbles son los tiempos?": "confianza", "¿Qué tan bien acierta la predicción?": "modelo",
                 "¿Qué falla tiene más probabilidad la próxima semana?": "prediccion", "¿Qué falla se repite más?": "repetidas",
                 "¿Qué mantenedor responde más rápido?": "tiempos", "hola": "ayuda", "fallas del UT-05": "incidentes"}
        for q, esperado in casos.items():
            self.assertEqual(tema(q), esperado, q)

    def test_tiempos(self):
        r = preguntar("¿Qué mantenedor responde más rápido?")
        self.assertIn("CAF es quien menos tarda en responder: 1 min", r["respuesta"])
        self.assertIn("ALSTOM es quien más tarda (10 h)", r["respuesta"])
        self.assertTrue(preguntar("¿Quién es el más lento?")["respuesta"].startswith("Última semana con datos: ALSTOM"))
        self.assertIn("CFMQ, semana 44", preguntar("¿Cuánto tarda CFMQ?")["respuesta"])
        self.assertIn("EOMMT", preguntar("¿Cuánto tarda?", "EOMMT")["respuesta"])

    def test_fallas_prediccion_y_modelo(self):
        self.assertIn("Monedas trabadas", preguntar("¿Qué falla se repite más?")["respuesta"])
        self.assertIn("90 %", preguntar("¿Qué tiene más probabilidad la próxima semana?")["respuesta"])
        self.assertIn("entre las 09 y las 12", preguntar("¿A qué hora pasa la falla que más se repite?")["respuesta"])
        self.assertIn("72 %", preguntar("¿Qué tan bien acierta?")["respuesta"])

    def test_confianza_e_incidentes(self):
        self.assertIn("90 %", preguntar("¿Son creíbles los tiempos?", "CAF")["respuesta"])
        r = preguntar("¿Qué tren tiene más fallas?")
        self.assertTrue(r["excel"])
        self.assertEqual(r["tabla"]["filas"][0][0], "UT-05")

    def test_saludo_corto_y_lo_que_no_entiende(self):
        self.assertTrue(preguntar("hola")["respuesta"].startswith("Hola."))
        r = preguntar("precio del dólar")
        self.assertIn("No entendí", r["respuesta"])
        self.assertTrue(r["lista"])
        self.assertNotIn("excel", r)

    def test_mantenedor_nombrado_en_la_pregunta(self):
        self.assertTrue(preguntar("¿Qué falla se repite más en CAF?")["respuesta"].startswith("CAF:"))

    def test_vacio_da_ayuda_y_sugerencias(self):
        r = preguntar("")
        self.assertEqual(r["tema"], "ayuda")
        self.assertTrue(r["sugerencias"])

    def test_duracion_como_la_pagina(self):
        self.assertEqual([duracion(x) for x in (0.5, 72, 60, 1943)], ["30 s", "1 h 12 min", "1 h", "1 d 8 h"])


if __name__ == "__main__":
    unittest.main()
