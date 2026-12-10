"""Fallas repetidas con un solo nombre y su histograma: python -m unittest modulos/ia/tests/test_frecuencia.py"""

import unittest

from modulos.ia.modelo.fallas import clave, por_clave, unificar
from modulos.ia.modelo.incidentes import frecuencia, historial


def aviso(falla, fecha):
    return dict(id_ot="1", fecha_falla=f"{fecha}T10:00:00", falla=falla, sistema="SIR", mantenedor="EOMMT")


class UnificarTest(unittest.TestCase):
    def test_la_misma_falla_escrita_distinto_es_una(self):
        self.assertEqual(clave("CT Monedas trabadas"), clave("Monedas trabadas"))
        self.assertEqual(clave("Fallo ventilación"), clave("Falla de ventilación"))
        self.assertEqual(clave("Fallo TETRA en tren"), clave("Fallo tetra"))
        self.assertNotEqual(clave("Fallo comunicación SCE"), clave("Fallo comunicación SIV"))

    def test_nombre_unico(self):
        n = unificar(["CT Monedas trabadas", "Monedas trabadas", "Fallo tetra"])
        self.assertEqual(n, {"CT Monedas trabadas": "Monedas trabadas", "Monedas trabadas": "Monedas trabadas", "Fallo tetra": "Fallo TETRA"})
        self.assertEqual(por_clave(["CT Monedas trabadas", "Monedas trabadas"]), {"Monedas trabadas": 2})

    def test_historial_guarda_el_texto_original(self):
        filas = historial([], [aviso("CT Monedas trabadas", "2026-10-05"), aviso("Monedas trabadas", "2026-10-06")])
        self.assertEqual({f["tipo"] for f in filas}, {"Monedas trabadas"})
        self.assertEqual([f.get("tipo_registrado") for f in filas], [None, "CT Monedas trabadas"])


class FrecuenciaTest(unittest.TestCase):
    def test_cuenta_por_semana_del_metro_de_miercoles_a_martes(self):
        # el miércoles 7 y el martes 13 son la misma semana del Metro
        filas = historial([], [aviso("Monedas trabadas", d) for d in ("2026-10-07", "2026-10-13", "2026-10-21")]
                          + [aviso("Fallo ATO", "2026-10-15")])
        h = frecuencia(filas)
        self.assertEqual(h["semanas"], ["2026-10-07", "2026-10-14", "2026-10-21"])
        self.assertEqual(h["fallas"][0], dict(tipo="Monedas trabadas", n=3, por_semana=[2, 0, 1]))
        self.assertEqual(h["fallas"][1]["por_semana"], [0, 1, 0])
        self.assertEqual((h["desde"], h["hasta"]), ("2026-10-07", "2026-10-21"))

    def test_los_bordes_salen_de_las_fallas_mostradas(self):
        filas = historial([], [aviso("Otra", "2026-09-01")] + [aviso("Monedas trabadas", d) for d in ("2026-10-09", "2026-10-13")])
        h = frecuencia(filas, top=1)
        self.assertEqual((h["semanas"][0], h["desde"]), ("2026-10-07", "2026-10-09"))

    def test_sin_fallas(self):
        self.assertEqual(frecuencia([])["fallas"], [])


if __name__ == "__main__":
    unittest.main()
