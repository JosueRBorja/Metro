"""Pruebas de incidentes: python -m unittest modulos/ia/tests/test_incidentes.py"""

import unittest

from modulos.ia.modelo.incidentes import (de_aviso, de_informe, descuadres, historial, lugar, recurrentes,
                                          responder, resumen_incidentes, revisar, tren_o_equipo)


def evento(**cambios):
    base = dict(fuente="Informe diario", codigo="AO-C-1", fecha="2026-10-03", hora_inicio="05:50", hora_fin="05:57",
                minutos_atraso=7.0, vueltas_canceladas=0.0, vueltas_adicionales=0.0, ubicacion="Estación Norte CVNO101",
                tren_o_sistema="Tren", especificacion="UT 08", persona="Supervisora", evento="Otro UT08 presenta patinajes",
                descripcion="Patinajes continuos.")
    return {**base, **cambios}


def informe(eventos, **totales):
    return dict(archivo="x.pdf", fecha="2026-10-03", codigo="IDO-1", totales=totales, eventos=eventos)


def aviso(i, tren="UT-05", mes="10"):
    return dict(id_ot=str(i), fecha_falla=f"2026-{mes}-0{i % 9 + 1}T10:00:00-05:00", falla="Fallo ATO",
                sistema="SEÑALIZACIÓN FERROVIARIA", mantenedor="ALSTOM", ubicacion="ESTACIÓN EL LABRADOR",
                descripcion=f"Tren {tren} sin ATO", prioridad="BAJA", banderas=["sin_fin"] if i == 0 else [])


class ClasificacionTest(unittest.TestCase):
    def test_patinaje_es_material_rodante_de_caf(self):
        f = de_informe(evento())
        self.assertEqual((f["tipo"], f["sistema"], f["empresa"], f["tren_equipo"], f["ubicacion"]),
                         ("Patinaje", "MATERIAL RODANTE", "CAF", "UT-08", "Estación Norte"))

    def test_agujas_va_a_senalizacion_aunque_el_tren_frene(self):
        f = de_informe(evento(evento="Otro UT04 presenta freno de emergencia por agujas ALA102 fuera de control"))
        self.assertEqual((f["tipo"], f["empresa"]), ("Agujas fuera de control", "ALSTOM"))

    def test_tren_de_estrategia_no_es_falla(self):
        self.assertEqual(de_informe(evento(evento="Otro Tren de estrategia en hora pico AM"))["categoria"], "Operación")

    def test_bitacora_es_incidente_con_su_causa(self):
        f = de_informe(dict(fuente="Bitácora", codigo="RP-1", fecha="2026-10-03", hora_inicio="12:13",
                            ubicacion="Tren UT 02", persona="X", evento="Persona descompensada",
                            especificacion="Desmayo", descripcion="..."))
        self.assertEqual((f["categoria"], f["tipo"], f["tren_equipo"]), ("Incidente", "Persona descompensada", "UT-02"))

    def test_la_calibracion_manda_en_la_empresa(self):
        self.assertEqual(de_informe(evento(), {"MATERIAL RODANTE": "OTRA"})["empresa"], "OTRA")

    def test_formas_de_escribir_el_tren(self):
        for t in ("T508/UT08", "UT 8", "ut-08"):
            self.assertEqual(tren_o_equipo(t), "UT-08")
        self.assertEqual(lugar("ESTACIÓN EL LABRADOR"), "Estación El Labrador")


class RevisionTest(unittest.TestCase):
    def test_registro_completo_no_tiene_problemas(self):
        self.assertEqual(revisar(evento()), [])

    def test_detecta_huecos_e_inconsistencias(self):
        p = revisar(evento(hora_fin="05:40", persona="", minutos_atraso=None, evento="Otro"))
        for esperado in ("La hora de fin es anterior a la de inicio", "Sin persona que reporta", "Sin minutos de atraso",
                         "No dice qué pasó (evento «Otro» sin detalle)"):
            self.assertIn(esperado, p)
        self.assertIn("El atraso es mayor que la duración del evento", revisar(evento(minutos_atraso=30.0)))

    def test_total_del_dia_que_no_cuadra(self):
        d = descuadres([informe([evento()], minutos_atraso=10.0, vueltas_canceladas=0.0)])
        self.assertEqual([(x["campo"], x["total_del_dia"], x["suma_de_eventos"]) for x in d], [("minutos de atraso", 10.0, 7.0)])

    def test_banderas_de_avisos(self):
        self.assertEqual(de_aviso(aviso(0))["problemas"], ["Sin fecha de fin"])


class AnalisisTest(unittest.TestCase):
    filas = historial([informe([evento(), evento(codigo="AO-C-2", evento="Otro Tren de estrategia", minutos_atraso=0.0)])],
                      [aviso(i) for i in range(4)] + [aviso(9, "UT-06")])

    def test_recurrente_con_tres_o_mas_en_el_mes(self):
        r = recurrentes(self.filas)
        self.assertEqual([(g["tren_equipo"], g["mes"], g["n"]) for g in r], [("UT-05", "2026-10", 4)])

    def test_resumen_filtra_por_mantenedor(self):
        r = resumen_incidentes([informe([evento()])], [aviso(i) for i in range(4)], "CAF")
        self.assertEqual(r["fuentes"]["Aviso de falla"], 0)
        self.assertEqual(r["impacto"]["eventos"][0]["tren_equipo"], "UT-08")

    def test_preguntas(self):
        self.assertEqual(responder("¿Cuántas fallas tuvo el UT-05 en octubre?", self.filas)["total"], 4)
        r = responder("¿Cuántos minutos de atraso hubo?", self.filas)
        self.assertTrue(r["respuesta"].startswith("Suman 7 minutos de atraso en 1 evento"))
        r = responder("¿Qué tren tiene más fallas?", self.filas)
        self.assertEqual(r["grupos"][0]["grupo"], "UT-05")
        self.assertEqual(responder("¿Qué trenes tienen fallas recurrentes?", self.filas)["total"], 4)
        self.assertEqual(responder("fallas de ALSTOM en El Labrador", self.filas)["total"], 5)
        self.assertIn("No reconocí", responder("hola", self.filas)["respuesta"])
        self.assertEqual(responder("¿Qué pasó el 3 de octubre?", self.filas)["total"], 2)
        self.assertEqual(responder("incidentes del 03/10", self.filas)["total"], 2)
        self.assertEqual(responder("¿Qué pasó el 5 de octubre?", self.filas)["total"], 0)


if __name__ == "__main__":
    unittest.main()
