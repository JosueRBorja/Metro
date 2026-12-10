import os
import tempfile
import unittest
from io import BytesIO

import pandas as pd
from fastapi.testclient import TestClient

from pipeline.tests.pdf_prueba import informe

FALLA = ['AO-C-00002', '05:50', '05:57', '7', '0.00', '0.00', 'Estación Norte', 'Tren', 'UT 33',
         'Supervisora de prueba', 'Otro UT33 presenta patinajes', 'El tren registra patinajes.']


class IncidentesTest(unittest.TestCase):
    """Con datos de prueba o reales: los informes diarios se suben, se clasifican, se preguntan y se exportan."""

    @classmethod
    def setUpClass(cls):
        cls.carpeta = tempfile.TemporaryDirectory()
        cls.antes = os.environ.get('METRO_SUBIDOS')
        os.environ['METRO_SUBIDOS'] = cls.carpeta.name
        from api.main import app
        cls.contexto = TestClient(app)
        cls.cliente = cls.contexto.__enter__()
        cls.cliente.headers['Origin'] = 'http://testserver'

    @classmethod
    def tearDownClass(cls):
        cls.cliente.delete('/api/datos')
        cls.contexto.__exit__(None, None, None)
        if cls.antes is None:
            os.environ.pop('METRO_SUBIDOS', None)
        else:
            os.environ['METRO_SUBIDOS'] = cls.antes
        cls.carpeta.cleanup()

    def test_resumen_trae_impacto_recurrencia_y_revision(self):
        r = self.cliente.get('/api/incidentes').json()
        self.assertIn(r['modo'], ('stub', 'real'))
        self.assertGreater(r['fuentes']['informes'], 0)
        self.assertTrue(r['impacto']['eventos'])
        self.assertTrue(r['recurrentes'])
        self.assertGreater(r['revisar']['n'], 0)
        self.assertTrue(r['preguntas'])

    def test_preguntar_y_exportar(self):
        r = self.cliente.get('/api/incidentes/preguntar', params={'q': '¿Qué trenes tienen fallas recurrentes?'}).json()
        self.assertIn('3 o más fallas', r['respuesta'])
        x = self.cliente.get('/api/incidentes/excel', params={'q': '¿Cuántos minutos de atraso hubo?', 'mantenedor': 'CAF'})
        self.assertEqual(x.status_code, 200)
        hojas = pd.read_excel(BytesIO(x.content), sheet_name=None)
        self.assertIn('Registros', hojas)
        self.assertIn('Recurrentes', hojas)
        self.assertTrue((hojas['Registros']['Empresa responsable'] == 'CAF').all())

    def test_subir_un_informe_diario_lo_agrega_y_quitar_lo_saca(self):
        r = self.cliente.post('/api/datos', params={'nombre': '15_10_26_IDO.pdf'}, content=informe([FALLA]))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn('15_10_26_IDO.pdf', r.json()['agregados'])
        a = self.cliente.get('/api/incidentes/preguntar', params={'q': 'fallas del UT-33'}).json()
        self.assertEqual(a['total'], 1)
        self.assertEqual(a['filas'][0]['tipo'], 'Patinaje')
        self.cliente.delete('/api/datos')
        self.assertEqual(self.cliente.get('/api/incidentes/preguntar', params={'q': 'fallas del UT-33'}).json()['total'], 0)

    def test_chat_responde_de_cada_tema(self):
        for q, tema in (('¿Qué mantenedor responde más rápido?', 'tiempos'), ('¿Qué falla se repite más?', 'repetidas'),
                        ('¿Qué tan bien acierta la predicción?', 'modelo'), ('¿Qué tan creíbles son los tiempos?', 'confianza'),
                        ('¿Qué trenes tienen fallas recurrentes?', 'incidentes'), ('', 'ayuda')):
            r = self.cliente.get('/api/chat', params={'q': q, 'mantenedor': 'CAF'})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()['tema'], tema, q)
            self.assertTrue(r.json()['respuesta'])

    def test_pdf_que_no_es_informe_se_rechaza(self):
        r = self.cliente.post('/api/datos', params={'nombre': 'otro.pdf'}, content=b'%PDF-1.4\nnada')
        self.assertEqual(r.status_code, 422)
        self.assertNotIn('otro.pdf', self.cliente.get('/api/datos').json()['agregados'])


class SemanasAMediasTest(unittest.TestCase):
    def test_tiempos_dice_que_semanas_vienen_a_medias(self):
        from api.main import app
        with TestClient(app) as cliente:
            r = cliente.get('/api/tiempos').json()
        semanas = {s['semana'] for s in r['series']}
        self.assertIsInstance(r['semanas_incompletas'], list)
        self.assertLessEqual(set(r['semanas_incompletas']), semanas)
        self.assertLessEqual(len(r['semanas_incompletas']), 2)


if __name__ == '__main__':
    unittest.main()
