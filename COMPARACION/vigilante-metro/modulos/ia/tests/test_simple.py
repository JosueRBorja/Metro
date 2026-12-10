"""Fallas con siglas en palabras simples y estación en el chat: python -m unittest modulos/ia/tests/test_simple.py"""

import unittest

from modulos.ia.modelo.chat import conversar, estacion_en
from modulos.ia.modelo.simple import nombre_simple, simplificar


class NombreSimpleTest(unittest.TestCase):
    def test_la_descripcion_decide_el_nombre(self):
        self.assertEqual(nombre_simple("Fallo ATO", "Orden de salida ATO no recibida UT-04"), "El tren no recibe la orden de salida")
        self.assertEqual(nombre_simple("Fallo ATO", "Error comunicación ATO-WATO UT-02"), "Se corta la comunicación de la conducción automática")
        self.assertEqual(nombre_simple("Fallo ATO", "Freno de Servicio en pantalla ATC"), "El tren frena solo")
        self.assertEqual(nombre_simple("Fallo sin conexión ATP", "Sinn conexión con ATP UT-07"), "El tren pierde conexión con la señalización")

    def test_sin_descripcion_util_usa_la_falla(self):
        self.assertEqual(nombre_simple("Fallo ATO", "UT-03 CVQU101"), "Falla de la conducción automática")
        self.assertEqual(nombre_simple("Error de conexión del concentrador con API", ""), "Recarga sin conexión al sistema central")
        self.assertEqual(nombre_simple("Fallo software ATP", "Fallo software ATP UT-15, ATO"), "Error del software de señalización del tren")

    def test_las_demas_fallas_no_cambian(self):
        self.assertIsNone(nombre_simple("Monedas trabadas", "comunicación ATO"))

    def test_guarda_el_nombre_registrado(self):
        e = simplificar([dict(falla="Fallo ATO", descripcion="Botones arranque ATO apagados")])[0]
        self.assertEqual((e["falla"], e["falla_registrada"]), ("Botones de arranque automático apagados", "Fallo ATO"))


class EstacionEnLaPreguntaTest(unittest.TestCase):
    def test_reconoce_la_estacion_sin_tildes_ni_articulo(self):
        self.assertEqual(estacion_en("que va a fallar en la estacion iñaquito"), "Estación Iñaquito")
        self.assertEqual(estacion_en("fallas en carolina"), "Estación La Carolina")
        self.assertIsNone(estacion_en("¿qué falla se repite más?"))

    def test_la_respuesta_dice_la_estacion(self):
        fallas = dict(top=[dict(falla="Monedas trabadas", sistema="SIR", clase_elemento="SIR", serie=[], tendencia="estable", esperados=5, n=9,
                                por_ubicacion=[], prediccion=[dict(semana="2026_45", p_ocurrencia=0.9)])])
        r = conversar("¿Qué fallas tienen más probabilidad la próxima semana?", "TODOS", {}, fallas, [], "Estación Iñaquito")
        self.assertTrue(r["respuesta"].startswith("En Estación Iñaquito, la más probable"), r["respuesta"])
        self.assertIn("semana 45", r["respuesta"])


if __name__ == "__main__":
    unittest.main()
