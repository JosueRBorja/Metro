import unittest

from modulos.ia.modelo.incidentes import tras_arreglo


def orden(falla, aviso, fin, objeto="ATM 1", mantenedor="CFMQ"):
    return dict(falla=falla, objeto=objeto, ubicacion="ESTACIÓN X", mantenedor=mantenedor,
                fecha_falla=f"2026-10-{aviso}T08:00:00-05:00", fecha_fin=fin and f"2026-10-{fin}T10:00:00-05:00")


class TrasArregloTest(unittest.TestCase):
    def test_mide_los_dias_hasta_que_vuelve_la_misma_falla(self):
        r = tras_arreglo([
            orden("Monedas trabadas", "01", "01"),
            orden("CT Monedas trabadas", "03", "03"),   # el mismo nombre unificado: vuelve a los ~2 días
            orden("Monedas trabadas", "02", None, objeto="ATM 2"),  # otro equipo, sin cerrar
            orden("Monedas trabadas", "20", "20"),      # fija el corte de los datos
        ])
        self.assertEqual(r["cerradas"], 3)
        self.assertEqual(r["volvieron"], 2)
        self.assertEqual([p["n"] for p in r["plazos"]], [0, 1, 0, 0, 1])
        # solo las dos primeras tienen 7 días observados: una volvió antes de 7 días
        self.assertEqual((r["base"], r["tasa"]), (2, 0.5))
        self.assertEqual(r["equipos"][0]["veces"], 2)

    def test_aviso_repetido_con_la_orden_abierta(self):
        r = tras_arreglo([orden("Fallo ATO", "01", "05"), orden("Fallo ATO", "03", "06")])
        self.assertEqual(r["avisos_con_orden_abierta"], 1)

    def test_filtra_por_mantenedor_y_sin_datos(self):
        self.assertEqual(tras_arreglo([orden("X", "01", "01")], "ALSTOM")["cerradas"], 0)
        self.assertIsNone(tras_arreglo([])["tasa"])


if __name__ == "__main__":
    unittest.main()
