import os
import unittest

from pipeline.eventos import cargar
from api.main import verificacion


class TiemposMetroTest(unittest.TestCase):
    @unittest.skipUnless(os.getenv('MODO') == 'real', 'Requiere el lote autorizado en local')
    def test_intervalos_con_ambas_fechas_en_texto(self):
        modo, _, eventos, _, _ = cargar()
        self.assertEqual(modo, 'real')
        resultado = verificacion(eventos)
        n = resultado['n_fechas_texto']
        print(f'Intervalos comparables con ambas fechas en texto: {n}')
        self.assertGreater(n, 0)
        self.assertEqual(resultado['pct_coincide_fechas_texto'], 1)
