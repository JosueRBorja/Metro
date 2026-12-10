"""Pruebas del modelo de fallas. Se corren desde la raíz del repo:

    python -m unittest discover -s modulos/ia/tests -t .
"""

import unittest
from math import exp

from modulos.ia.modelo import (SIN_CLASE, backtest, backtest_dias, cargar_reglas, clasificar, predecir,
                               predecir_dias, resumen_fallas)
from modulos.ia.modelo.fallas import franja, semana_de, siguientes, tendencia
from datetime import date
from modulos.ia.modelo.predictor import P_MAX, P_MIN, brier, esperados_semana, ingenuo, tasa


class ClasificadorTest(unittest.TestCase):
    reglas = cargar_reglas({"palabras_clave": {"PUERTAS": ["puerta", "cerradura"], "AGUA": ["filtración"]}})

    def generica(self, descripcion, clase="Otra falla"):
        return {"falla": "Infraestructura", "clase_elemento": clase, "descripcion": descripcion}

    def test_falla_especifica_toma_su_sistema(self):
        evento = {"falla": "Monedas trabadas", "clase_elemento": "Monedas trabadas", "sistema": "SIR"}
        self.assertEqual(clasificar(evento, self.reglas), "SIR")

    def test_falla_generica_respeta_la_categoria_del_metro(self):
        self.assertEqual(clasificar(self.generica("filtración en la puerta", "puertas"), self.reglas), "PUERTAS")

    def test_encuentra_la_palabra_sin_importar_tildes_ni_mayusculas(self):
        self.assertEqual(clasificar(self.generica("FILTRACION en anden"), self.reglas), "AGUA")

    def test_gana_la_categoria_con_mas_coincidencias(self):
        self.assertEqual(clasificar(self.generica("puerta con cerradura rota y filtración"), self.reglas), "PUERTAS")

    def test_sin_coincidencia(self):
        self.assertEqual(clasificar(self.generica("óxido en tubería"), self.reglas), SIN_CLASE)
        self.assertEqual(clasificar({"falla": "Fallo ATO"}, self.reglas), SIN_CLASE)

    def test_tolera_errores_de_tipeo(self):
        self.assertEqual(clasificar(self.generica("se observa filtarcion en anden"), self.reglas), "AGUA")
        self.assertEqual(clasificar(self.generica("cerrdura de la sala tecnica"), self.reglas), "PUERTAS")
        self.assertEqual(clasificar(self.generica("PUERTAS dañadas"), self.reglas), "PUERTAS")

    def test_no_confunde_palabras_cortas_ni_partes_de_palabra(self):
        reglas = cargar_reglas({"palabras_clave": {"CIVIL": ["malla", "techo"], "PUERTAS": ["puerta"]}})
        self.assertEqual(clasificar(self.generica("falla hecho en sitio"), reglas), SIN_CLASE)
        self.assertEqual(clasificar(self.generica("la compuerta no cierra"), reglas), SIN_CLASE)

    def test_cuentan_las_menciones(self):
        reglas = cargar_reglas({"palabras_clave": {"ELECTRICA": ["catenaria"], "PUERTAS": ["compuerta"]}})
        texto = "compuerta 2 activa; en catenaria sin alarma; la compuerta se cierra"
        self.assertEqual(clasificar(self.generica(texto), reglas), "PUERTAS")

    def test_sin_calibracion_usa_las_palabras_del_modulo(self):
        self.assertIn("PUERTAS, CERRADURAS Y ACCESOS", cargar_reglas(None))


class PredictorTest(unittest.TestCase):
    def test_tasa_pesa_mas_lo_reciente(self):
        self.assertEqual(tasa([0, 0, 4]), 2.0)
        self.assertGreater(tasa([0, 0, 4]), tasa([4, 0, 0]))

    def test_probabilidad_de_poisson(self):
        p = predecir([1, 1, 1])
        self.assertAlmostEqual(p[0], 1 - exp(-1))
        self.assertEqual(len(p), 2)

    def test_limites(self):
        self.assertEqual(predecir([0, 0, 0])[0], P_MIN)
        self.assertEqual(predecir([50, 50])[0], P_MAX)
        self.assertEqual(ingenuo([3, 0]), P_MIN)
        self.assertEqual(ingenuo([0, 3]), P_MAX)

    def test_brier(self):
        self.assertAlmostEqual(brier([(1.0, 1), (0.0, 0)]), 0.0)
        self.assertAlmostEqual(brier([(0.5, 1), (0.5, 0)]), 0.25)
        self.assertIsNone(brier([]))

    def test_backtest_esconde_la_ultima_semana(self):
        r = backtest({"A": [1, 1, 1, 1], "B": [0, 0, 0, 0]}, ["s1", "s2", "s3", "s4"])
        self.assertEqual(r["semana_evaluada"], "s4")
        self.assertLess(r["brier"], 0.2)

    def test_predice_por_dias_con_aviso(self):
        rafaga = [10] + [0] * 27  # diez avisos en una sola mañana
        diaria = [1] * 28  # un aviso todos los días
        self.assertLess(predecir_dias(rafaga, 1)[0], 0.5)
        self.assertEqual(predecir_dias(diaria, 1)[0], P_MAX)
        # vista una sola vez en pocos días: el ajuste no la da por segura
        self.assertLess(predecir_dias([1, 0], 1)[0], 0.9)
        self.assertEqual(len(predecir_dias([0, 1], 2)), 2)

    def test_esperados_pesan_mas_los_dias_recientes(self):
        sube = [0] * 21 + [2] * 7  # sin avisos tres semanas y luego dos por día
        self.assertGreater(esperados_semana(sube), 7 * sum(sube) / len(sube))
        self.assertAlmostEqual(esperados_semana([1] * 28), 7.0)
        self.assertEqual(esperados_semana([]), 0.0)

    def test_backtest_dias_origen_movil(self):
        r = backtest_dias({"A": [1] * 28, "B": [1] + [0] * 27})
        self.assertEqual(r["pronosticos"], 2 * (28 - 6 - 14))
        self.assertTrue(0 <= r["brier"] < 0.25)
        self.assertIsNone(backtest_dias({"A": [1] * 10})["brier"])

    def test_backtest_dias_cuenta_aciertos(self):
        r = backtest_dias({"A": [1] * 28})
        self.assertEqual(r["aciertos"], 1.0)
        self.assertEqual(r["aciertos_base"], 1.0)

    def test_backtest_segunda_semana_usa_el_mismo_corte_y_otra_ventana(self):
        serie = [1] * 14 + [0] * 7 + [1] * 7
        datos = backtest_dias({"A": serie})

        self.assertEqual(len(datos["cortes"]), 8)
        segunda = datos["segunda_semana"]
        self.assertEqual(segunda["pronosticos"], 1)
        self.assertEqual(segunda["cortes"][0]["indice"], 14)
        self.assertEqual(datos["cortes"][0]["aciertos"], 0)
        self.assertEqual(segunda["aciertos"], 1)
        self.assertEqual(segunda["aciertos_base"], 1)
        self.assertIsNone(backtest_dias({"A": serie[:-1]})["segunda_semana"]["brier"])

    def test_backtest_sin_historia(self):
        self.assertIsNone(backtest({"A": [1]}, ["s1"])["brier"])


class FallasTest(unittest.TestCase):
    def evento(self, falla, semana, mantenedor="CAF", hora="07", ubicacion="Quitumbe"):
        return dict(falla=falla, semana=semana, mantenedor=mantenedor, ubicacion=ubicacion,
                    fecha_falla=f"2026-10-05T{hora}:15:00-05:00", clase_elemento=falla, sistema="MATERIAL RODANTE")

    def test_semanas_siguientes_cruzan_el_fin_de_anio(self):
        self.assertEqual(siguientes("2026_45"), ["2026_46", "2026_47"])
        self.assertEqual(siguientes("2026_53"), ["2027_01", "2027_02"])
        self.assertEqual(siguientes("2026_52"), ["2026_53", "2027_01"])

    def test_franja_y_tendencia(self):
        self.assertEqual(franja("2026-10-05T07:15:00-05:00"), "06-09")
        self.assertIsNone(franja(None))
        self.assertEqual(tendencia([0, 0, 3, 4]), "creciente")
        self.assertEqual(tendencia([4, 3, 0, 0]), "decreciente")
        self.assertEqual(tendencia([2, 2, 2, 2]), "estable")

    def test_resumen_respeta_el_contrato(self):
        eventos = [self.evento("Puerta trabada", s) for s in ("2026_41", "2026_42", "2026_42")]
        eventos += [self.evento("Fallo ATO", "2026_41", mantenedor="ALSTOM", hora="18")]
        r = resumen_fallas(eventos, "CAF")
        self.assertEqual(r["mantenedor"], "CAF")
        primera = r["top"][0]
        self.assertEqual(primera["falla"], "Puerta trabada")
        self.assertEqual(primera["n"], 3)
        self.assertEqual(primera["clase_elemento"], "MATERIAL RODANTE")
        self.assertEqual([s["n"] for s in primera["serie"]], [1, 2])
        self.assertEqual([p["semana"] for p in primera["prediccion"]], ["2026_43", "2026_44"])
        self.assertTrue(all(P_MIN <= p["p_ocurrencia"] <= P_MAX for p in primera["prediccion"]))
        self.assertEqual(primera["por_franja_horaria"], [{"franja": "06-09", "n": 3}])
        self.assertEqual(len(r["top"]), 1)
        self.assertIn("pronosticos", r["backtest"])

    def test_las_genericas_se_separan_por_clase(self):
        eventos = [dict(self.evento("Infraestructura", "2026_41"), descripcion=d)
                   for d in ("Puerta descuadrada", "Cerradura dañada", "Gotera en el andén")]
        nombres = {f["falla"]: f["n"] for f in resumen_fallas(eventos)["top"]}
        self.assertEqual(nombres, {"Infraestructura: puertas, cerraduras y accesos": 2,
                                   "Infraestructura: filtraciones, humedad y agua": 1})

    def test_semana_del_metro_de_miercoles_a_martes(self):
        self.assertEqual([semana_de(date(2026, 10, d)) for d in (6, 7, 13, 14)], ["2026_40", "2026_41", "2026_41", "2026_42"])

    def test_semanas_del_borde_a_medias(self):
        # semanas del Metro, de miércoles a martes: el libro empieza el viernes 9 y termina el jueves 29
        dias = [(f"2026-10-{n:02}", s) for s, rango in (("2026_41", range(9, 14)), ("2026_42", range(14, 21)),
                                                      ("2026_43", range(21, 28)), ("2026_44", range(28, 30)))
                for n in rango]
        eventos = [dict(self.evento("Fallo ATO", s), fecha_falla=f"{d}T08:00:00-05:00") for d, s in dias]
        r = resumen_fallas(eventos)
        self.assertEqual(r["semanas_incompletas"], ["2026_41", "2026_44"])
        self.assertEqual([s["semana"] for s in r["top"][0]["serie"]], ["2026_42", "2026_43"])
        self.assertEqual([p["semana"] for p in r["top"][0]["prediccion"]], ["2026_45", "2026_46"])
        self.assertEqual(r["backtest"]["dias"], len(dias))  # la predicción usa también las semanas a medias
        self.assertEqual(r["backtest"]["pronosticos"], 1)  # 21 días: un solo corte con 14 de historia y 7 por ver
        self.assertEqual(r["top"][0]["n"], len(dias))  # los avisos de las semanas a medias sí se cuentan

    def test_clase_desde_el_campo_del_pipeline(self):
        e = dict(falla="Infraestructura", sistema="INFRAESTRUCTURA", clase_elemento="SIN_CLASE",
                 clase_elemento_origen="Puertas, cerraduras y accesos")
        self.assertEqual(clasificar(e, cargar_reglas()), "PUERTAS, CERRADURAS Y ACCESOS")

    def test_variantes_de_escritura_son_la_misma_falla(self):
        eventos = [self.evento(f, "2026_41") for f in ("Fallo ATO", "fallo  ATO", "Fallo ATO.", "Fallo ATO")]
        eventos[1]["ubicacion"] = "QUITUMBE "
        top = resumen_fallas(eventos)["top"]
        self.assertEqual([(f["falla"], f["n"]) for f in top], [("Fallo ATO", 4)])
        self.assertEqual(top[0]["por_ubicacion"], [{"ubicacion": "Estación Quitumbe", "n": 4}])

    def test_falla_y_fallo_de_son_la_misma_falla(self):
        nombres = ("Falla de ventilación", "Fallo ventilación", "Falla de impresión", "Falla de impresora")
        top = resumen_fallas([self.evento(f, "2026_41") for f in nombres])["top"]
        self.assertEqual(sorted(f["n"] for f in top), [2, 2])

    def test_franja_en_hora_de_quito(self):
        self.assertEqual(franja("2026-10-05T13:30:00+00:00"), "06-09")  # 13:30 UTC son las 8:30 en Quito
        self.assertEqual(franja("2026-10-05T23:59:00-05:00"), "21-24")
        self.assertEqual(franja("2026-10-05T00:00:00-05:00"), "00-03")
        self.assertIsNone(franja("sin fecha"))

    def test_maximo_diez(self):
        eventos = [self.evento(f"Falla {i}", "2026_41") for i in range(15)]
        self.assertEqual(len(resumen_fallas(eventos)["top"]), 10)

    def test_sin_eventos(self):
        r = resumen_fallas([], "SIEMENS")
        self.assertEqual(r["top"], [])
        self.assertIsNone(r["backtest"]["brier"])


if __name__ == "__main__":
    unittest.main()
