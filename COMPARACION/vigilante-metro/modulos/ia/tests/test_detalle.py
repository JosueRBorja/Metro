"""Estación por circuito de vía, detalle de la descripción y filtros: python -m unittest modulos/ia/tests/test_detalle.py"""

import unittest

from modulos.ia.modelo.fallas import clave, detalle, ejemplo, estacion, filtrar, opciones, por_detalle


def orden(falla, descripcion="", ubicacion="TALLERES Y COCHERAS", fecha="2026-10-08", semana="2026_41"):
    return dict(falla=falla, descripcion=descripcion, ubicacion=ubicacion, fecha_falla=f"{fecha}T10:00:00-05:00",
                semana=semana, mantenedor="ALSTOM")


class EstacionTest(unittest.TestCase):
    def test_el_circuito_de_via_dice_la_estacion_de_un_tren(self):
        e = orden("Fallo sin conexión ATP", "Sin conexión ATP UT-05 CVEJ102,UT-05,RCP2,ATP2,8:11")
        self.assertEqual(estacion(e), "Estación El Ejido")

    def test_la_ubicacion_registrada_manda_si_es_una_estacion(self):
        self.assertEqual(estacion(orden("Monedas trabadas", "CVQU101", "ESTACIÓN SAN FRANCISCO")), "Estación San Francisco")

    def test_sin_circuito_queda_la_ubicacion_legible(self):
        self.assertEqual(estacion(orden("Fallo bomba", "", "POZO DE BOMBEO 6")), "Pozo de Bombeo 6")
        self.assertEqual(estacion(orden("Fallo ATO", "sin datos")), "Talleres y Cocheras")


class DetalleTest(unittest.TestCase):
    def test_abre_una_falla_amplia_con_lo_que_cuenta_la_descripcion(self):
        e = orden("Fallo ATO", "Error comunicación ATO-WATO UT-02 CVLA102,UT-02,RCP2")
        self.assertEqual(detalle(e), "Error comunicación ATO-WATO")
        self.assertEqual(detalle(orden("Fallo ATO", "ATO parada corta – Error menor, UT-12")), "ATO parada corta")

    def test_si_la_descripcion_repite_la_falla_no_hay_detalle(self):
        self.assertIsNone(detalle(orden("Fallo software ATP", "Error software ATP UT-02 CVLA101")))
        self.assertIsNone(detalle(orden("Monedas trabadas", "Monedas trabadas 🔹 Nombre AGE: Ana 🔹 Estación: SF")))

    def test_lo_que_sigue_al_nombre_y_sin_nombres_de_personas(self):
        e = orden("No imprime QR", "No imprime QR AV. Ana Pérez, turno M1")
        self.assertIsNone(detalle(e))
        self.assertEqual(detalle(orden("No imprime QR", "No imprime QR No imprime el primer QR, turno M1")),
                         "No imprime el primer QR")

    def test_agrupa_variantes_y_descarta_los_sueltos(self):
        filas = [orden("Fallo bomba fecal", "Alarmas bombas fuera de servicio Bomba fecal 01, alarma"),
                 orden("Fallo bomba fecal", "Alarma bombas fuera de servicio Bomba fecal 1."),
                 orden("Fallo bomba fecal", "Bomba fecal con fuga")]
        self.assertEqual([d["n"] for d in por_detalle(filas, "Fallo bomba fecal")], [2])

    def test_el_ejemplo_no_lleva_el_nombre_de_quien_reporta(self):
        t = ejemplo("Monedas trabadas 🔹 Nombre AGE: Ana Pérez 🔹 Estación: SF")
        self.assertNotIn("Ana", t)
        self.assertEqual(t, "Monedas trabadas · Estación: SF")

    def test_fallo_fatal_atc_cuenta_como_sin_conexion_atp(self):
        self.assertEqual(clave("Fallo fatal ATC / Sin conexión ATP"), clave("Fallo sin conexión ATP"))


class FiltrosTest(unittest.TestCase):
    def setUp(self):
        self.ev = [orden("Fallo sin conexión ATP", "Sin conexión ATP UT-05 CVEJ102", fecha="2026-10-08"),
                   orden("Fallo fatal ATC / Sin conexión ATP", "x CVQU101", fecha="2026-10-15", semana="2026_42"),
                   orden("Monedas trabadas", "", "ESTACIÓN EL EJIDO", fecha="2026-10-16", semana="2026_42")]

    def test_cada_filtro_y_su_combinacion(self):
        self.assertEqual(len(filtrar(self.ev, falla="Fallo sin conexión ATP")), 2)
        self.assertEqual(len(filtrar(self.ev, lugar="Estación El Ejido")), 2)
        self.assertEqual(len(filtrar(self.ev, semana="2026_42")), 2)
        self.assertEqual(len(filtrar(self.ev, desde="2026-10-09", hasta="2026-10-15")), 1)
        self.assertEqual(len(filtrar(self.ev, falla="Monedas trabadas", lugar="Estación El Ejido")), 1)
        self.assertEqual(filtrar(self.ev), self.ev)

    def test_opciones_para_elegir(self):
        o = opciones(self.ev)
        self.assertEqual(o["fallas"][0], dict(falla="Fallo sin conexión ATP", n=2))
        self.assertEqual([x["estacion"] for x in o["estaciones"]], ["Estación Quitumbe", "Estación El Ejido"])
        self.assertEqual((o["desde"], o["hasta"], o["semanas"]), ("2026-10-08", "2026-10-16", ["2026_41", "2026_42"]))


if __name__ == "__main__":
    unittest.main()
