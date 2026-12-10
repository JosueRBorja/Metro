import os
import tempfile
import unittest
from pathlib import Path

from pipeline import ido
from pipeline.tests.pdf_prueba import informe

FALLA = ['AO-C-00002', '05:50', '05:57', '7', '0.00', '0.00', 'Estación Norte CVNO101', 'Tren', 'UT 08',
         'Supervisora de prueba', 'Otro UT08 presenta patinajes', 'El tren registra patinajes.']
ESTRATEGIA = ['AO-C-00003', '07:20', '07:20', '0', '0.50', '0.50', 'Estación Sur', 'Tren', 'UT 10',
              'Supervisora de prueba', 'Otro Tren de estrategia en hora pico AM', 'Sale el tren de reserva.']


class IdoTest(unittest.TestCase):
    def leer(self, datos):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / '15_10_26_IDO.pdf'
            ruta.write_bytes(datos)
            return ido.leer(ruta)

    def test_lee_fecha_codigo_totales_y_eventos(self):
        r = self.leer(informe([FALLA, ESTRATEGIA]))
        self.assertEqual((r['fecha'], r['codigo']), ('2026-10-15', 'IDO-2026-999'))
        self.assertEqual(r['totales']['vueltas_programadas'], 163)
        self.assertEqual(r['totales']['minutos_atraso'], 7)
        e = r['eventos'][0]
        self.assertEqual((e['codigo'], e['hora_inicio'], e['minutos_atraso']), ('AO-C-00002', '05:50', 7.0))
        self.assertEqual((e['ubicacion'], e['especificacion'], e['fuente']), ('Estación Norte CVNO101', 'UT 08', 'Informe diario'))
        self.assertEqual(r['eventos'][1]['vueltas_canceladas'], 0.5)

    def test_celda_vacia_o_ilegible_queda_en_none(self):
        fila = FALLA[:3] + ['siete'] + FALLA[4:]
        self.assertIsNone(self.leer(informe([fila]))['eventos'][0]['minutos_atraso'])

    def test_un_pdf_que_no_es_informe_se_rechaza(self):
        with self.assertRaises(ValueError):
            self.leer(b'no es un pdf')

    def test_los_datos_de_prueba_traen_fallas_y_huecos(self):
        informes = ido.ejemplo()
        eventos = [e for i in informes for e in i['eventos']]
        self.assertTrue(any(e['minutos_atraso'] for e in eventos if e['fuente'] == 'Informe diario'))
        self.assertTrue(any(e.get('hora_fin') == '' for e in eventos))

    @unittest.skipUnless(os.getenv('MODO') == 'real', 'Requiere los informes del Metro en local')
    def test_informes_reales(self):
        informes, ilegibles = ido.cargar('real')
        self.assertEqual(ilegibles, [])
        self.assertTrue(all(i['fecha'] and i['eventos'] for i in informes))


if __name__ == '__main__':
    unittest.main()
