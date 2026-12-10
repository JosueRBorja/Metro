"""Pruebas de la línea: python -m unittest modulos/ia/tests/test_linea.py"""

import unittest

from modulos.ia.modelo.linea import ESTACIONES, en_la_linea, ubicar


class LineaTest(unittest.TestCase):
    def test_estaciones_de_sur_a_norte(self):
        self.assertEqual((ESTACIONES[1], ESTACIONES[-1], len(ESTACIONES)), ("Quitumbe", "El Labrador", 16))

    def test_ubicar_estaciones_y_equipos_del_tunel(self):
        self.assertEqual(ubicar("Estación San Francisco"), ("estacion", 7))
        self.assertEqual(ubicar("Estación Cardenal de La Torre"), ("estacion", 4))
        self.assertEqual(ubicar("Talleres y Cocheras"), ("estacion", 0))
        self.assertEqual(ubicar("Pozo de Bombeo 6"), ("tramo", 6, "Pozo de bombeo 6"))
        self.assertEqual(ubicar("Salida de Emergencia 13 / Pozo de Bombeo 12"), ("tramo", 13, "Salida de emergencia 13"))
        for otro in ("Túnel", "PCC", "Salida de Emergencia 16 (Pozo Santa Clara)", "", None):
            self.assertIsNone(ubicar(otro))

    def test_cuenta_por_estacion_y_tramo(self):
        filas = [dict(ubicacion="Estación Quitumbe", minutos_atraso=7), dict(ubicacion="Estación Quitumbe"),
                 dict(ubicacion="Pozo de Bombeo 6"), dict(ubicacion="PCC")]
        r = en_la_linea(filas)
        self.assertEqual((r["estaciones"][1]["n"], r["estaciones"][1]["minutos_atraso"]), (2, 7))
        self.assertEqual((r["tramos"][6]["desde"], r["tramos"][6]["hasta"], r["tramos"][6]["n"]), ("La Magdalena", "San Francisco", 1))
        self.assertEqual(r["tramos"][6]["equipos"], [dict(nombre="Pozo de bombeo 6", n=1)])
        self.assertEqual(r["fuera"], [dict(lugar="PCC", n=1)])


if __name__ == "__main__":
    unittest.main()
