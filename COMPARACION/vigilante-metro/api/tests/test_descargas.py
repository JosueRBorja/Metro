import unittest
from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient

from api.main import app


class DescargasTest(unittest.TestCase):
    """Con datos de prueba: cada descarga trae los archivos de la entrega."""

    @classmethod
    def setUpClass(cls):
        cls.contexto = TestClient(app)
        cls.cliente = cls.contexto.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.contexto.__exit__(None, None, None)

    def zip(self, ruta):
        r = self.cliente.get(ruta)
        self.assertEqual(r.status_code, 200)
        return r, ZipFile(BytesIO(r.content)).namelist()

    def test_fallas_trae_los_ocho_libros(self):
        r, nombres = self.zip('/api/descargas/fallas')
        self.assertEqual(len(nombres), 8)
        self.assertIn('SIR.xlsx', nombres)
        self.assertIn('fallas-por-sistema-stub.zip', r.headers['content-disposition'])

    def test_mantenedores_completo_y_uno_solo(self):
        _, nombres = self.zip('/api/descargas/mantenedores')
        self.assertEqual(sorted(nombres), sorted(f'{m}.xlsx' for m in ('ALSTOM','CAF','SIEMENS','EOMMT','CFMQ')))
        r = self.cliente.get('/api/descargas/mantenedores?mantenedor=CAF')
        self.assertEqual(r.status_code, 200)
        self.assertIn('tiempos-CAF-stub.xlsx', r.headers['content-disposition'])

    def test_informes_y_entrega_completa(self):
        for archivo in ('informe-tiempos', 'informe-fallas'):
            r = self.cliente.get(f'/api/descargas/{archivo}')
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.content.startswith(b'PK'))  # un .docx es un zip
        _, nombres = self.zip('/api/descargas/todo')
        self.assertEqual(len(nombres), 15)

    def test_rechaza_lo_que_no_es_de_la_entrega(self):
        self.assertIn(self.cliente.get('/api/descargas/..%2Fmain.py').status_code, (404, 422))
        self.assertEqual(self.cliente.get('/api/descargas/fallas?mantenedor=X').status_code, 422)


if __name__ == '__main__':
    unittest.main()
