import unittest

from fastapi.testclient import TestClient

from api.main import app


class FiltrosTest(unittest.TestCase):
    """Los filtros de falla, estación, semana y fechas llegan a tiempos, fallas, incidentes y preguntas."""

    @classmethod
    def setUpClass(cls):
        from api import main
        if main.opciones is None:
            raise unittest.SkipTest('Los filtros vienen del módulo de fallas, que no está instalado')
        cls.contexto = TestClient(app)
        cls.cliente = cls.contexto.__enter__()
        cls.opciones = cls.cliente.get('/api/filtros').json()

    @classmethod
    def tearDownClass(cls):
        cls.contexto.__exit__(None, None, None)

    def test_ofrece_lo_que_hay_en_los_datos(self):
        o = self.opciones
        self.assertTrue(o['fallas'] and o['estaciones'] and o['semanas'])
        self.assertLessEqual(o['desde'], o['hasta'])

    def test_una_falla_deja_solo_esa_falla(self):
        falla = self.opciones['fallas'][0]
        r = self.cliente.get('/api/fallas', params=dict(falla=falla['falla'])).json()
        self.assertEqual([f['n'] for f in r['top']], [falla['n']])
        t = self.cliente.get('/api/tiempos', params=dict(falla=falla['falla'])).json()
        total = sum(s['n'] for s in t['series'] if s['prioridad'] == 'TOTAL')
        self.assertEqual(total, falla['n'])

    def test_semana_y_fechas_recortan_las_series(self):
        semana = self.opciones['semanas'][0]
        t = self.cliente.get('/api/tiempos', params=dict(semana=semana)).json()
        self.assertEqual({s['semana'] for s in t['series']}, {semana})
        dia = self.opciones['desde']
        r = self.cliente.get('/api/fallas', params=dict(desde=dia, hasta=dia)).json()
        self.assertLess(sum(f['n'] for f in r['top']), sum(x['n'] for x in self.opciones['fallas']))

    def test_estacion_y_las_demas_rutas_aceptan_filtros(self):
        lugar = self.opciones['estaciones'][0]['estacion']
        for ruta in ('/api/fallas', '/api/tiempos', '/api/incidentes', '/api/chat', '/api/incidentes/preguntar'):
            self.assertEqual(self.cliente.get(ruta, params=dict(estacion=lugar)).status_code, 200, ruta)

    def test_rechaza_valores_mal_formados(self):
        self.assertEqual(self.cliente.get('/api/fallas', params=dict(semana='41')).status_code, 422)
        self.assertEqual(self.cliente.get('/api/tiempos', params=dict(desde='ayer')).status_code, 422)


if __name__ == '__main__':
    unittest.main()
