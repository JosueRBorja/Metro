import os
import tempfile
import time
import unittest
from io import BytesIO
from pathlib import Path
from threading import Event, Thread
from unittest import mock

from fastapi.testclient import TestClient


class DatosTest(unittest.TestCase):
    """Con datos de prueba: los libros agregados y los escenarios cambian lo que muestra la API."""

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
        cls.contexto.__exit__(None, None, None)
        if cls.antes is None:
            os.environ.pop('METRO_SUBIDOS', None)
        else:
            os.environ['METRO_SUBIDOS'] = cls.antes
        cls.carpeta.cleanup()

    def tearDown(self):
        self.cliente.delete('/api/datos')

    def ordenes(self):
        return self.cliente.get('/api/salud').json()['n_eventos']

    def test_escenario_suma_ordenes_y_se_quita(self):
        base = self.ordenes()
        r = self.cliente.post('/api/escenarios/ola-escaleras')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['agregados'], ['escenario-ola-escaleras.xlsx'])
        self.assertEqual(self.ordenes(), base + 7 * 8)
        self.cliente.delete('/api/datos')
        self.assertEqual(self.ordenes(), base)

    def test_subir_el_libro_de_un_escenario(self):
        base = self.ordenes()
        libro = self.cliente.get('/api/escenarios/alstom-lento')
        self.assertEqual(libro.status_code, 200)
        r = self.cliente.post('/api/datos', params={'nombre': 'semana nueva.xlsx'}, content=libro.content)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.ordenes(), base + 7 * 6)
        tiempos = self.cliente.get('/api/tiempos', params={'mantenedor': 'ALSTOM'}).json()
        self.assertGreater(tiempos['series'][-1]['respuesta']['mediana_min'], 180)

    def test_avisa_los_registros_incompletos_del_libro_subido(self):
        import pandas as pd
        libro = BytesIO()
        pd.DataFrame({
            'N° OT': ['900001', '900002', '900003'],
            'SISTEMA': ['SIR', 'SIR', 'SIR'],
            'PRIORIDAD': ['ALTA', 'ALTA', 'ALTA'],
            'FECHA Y HORA DE FALLA': ['10/28/2026 08:00:00 AM', '10/28/2026 09:00:00 AM', ''],
            'FECHA Y HORA INICIO': ['10/28/2026 08:05:00 AM', '', '10/28/2026 09:00:00 AM'],
            'FECHA Y HORA FIN': ['10/28/2026 08:30:00 AM', '', '10/28/2026 10:00:00 AM'],
        }).to_excel(libro, index=False)
        r = self.cliente.post('/api/datos', params={'nombre': 'semana con huecos.xlsx'}, content=libro.getvalue())
        self.assertEqual(r.status_code, 200)
        revision = r.json()['revision']
        self.assertEqual((revision['ordenes'], revision['sin_fecha_falla'], revision['incompletos']), (2, 1, 2))
        self.assertEqual(revision['semanas'], ['2026_44'])
        self.assertIn(dict(texto='sin fecha de inicio', n=1), revision['faltas'])
        self.assertEqual(revision['ejemplos'][0]['id_ot'], 'fila 4')
        self.assertEqual(revision['ejemplos'][1], dict(id_ot='900002', faltas=['sin fecha de inicio', 'sin fecha de fin']))

    def test_rechaza_lo_que_no_es_un_libro(self):
        self.assertEqual(self.cliente.post('/api/datos', params={'nombre': 'x.csv'}, content=b'a,b').status_code, 422)
        self.assertEqual(self.cliente.post('/api/datos', params={'nombre': 'x.xlsx'}, content=b'hola').status_code, 422)
        vacio = BytesIO()
        import pandas as pd
        pd.DataFrame({'a': [1]}).to_excel(vacio, index=False)
        r = self.cliente.post('/api/datos', params={'nombre': '../x.xlsx'}, content=vacio.getvalue())
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.cliente.get('/api/datos').json()['agregados'], [])

    def test_el_informe_cambia_con_los_datos(self):
        antes = self.cliente.get('/api/descargas/mantenedores', params={'mantenedor': 'ALSTOM'}).content
        self.cliente.post('/api/escenarios/alstom-lento')
        despues = self.cliente.get('/api/descargas/mantenedores', params={'mantenedor': 'ALSTOM'}).content
        self.assertNotEqual(antes, despues)


    def test_libro_que_rompe_la_recarga_se_descarta(self):
        import api.main as api
        base = self.ordenes()
        libro = self.cliente.get('/api/escenarios/ola-escaleras').content
        real = api.cargar
        fallos = iter([RuntimeError('libro roto')])
        def cargar(config):
            for error in fallos:
                raise error
            return real(config)
        with mock.patch.object(api, 'cargar', side_effect=cargar):
            r = self.cliente.post('/api/datos', params={'nombre': 'roto.xlsx'}, content=libro)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.cliente.get('/api/datos').json()['agregados'], [])
        self.assertEqual(self.ordenes(), base)

    def test_la_recarga_no_borra_la_entrega_en_uso(self):
        import api.main as api
        carpeta = api.entrega()
        self.cliente.post('/api/escenarios/ola-escaleras')
        self.assertTrue(Path(carpeta).is_dir())

    def test_otro_sitio_no_puede_cambiar_los_datos(self):
        r = self.cliente.post('/api/escenarios/ola-escaleras', headers={'Origin': 'http://otro.sitio'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.cliente.delete('/api/datos', headers={'Origin': 'http://otro.sitio'}).status_code, 403)
        self.assertEqual(self.cliente.post('/api/escenarios/ola-escaleras', headers={'Origin': 'http://testserver'}).status_code, 200)

    def test_temporales_no_cuentan_como_agregados(self):
        carpeta = Path(os.environ['METRO_SUBIDOS'])
        (carpeta / '.subiendo-x.xlsx').write_bytes(b'PK')
        (carpeta / '~$abierto.xlsx').write_bytes(b'PK')
        try:
            self.assertEqual(self.cliente.get('/api/datos').json()['agregados'], [])
        finally:
            for f in ('.subiendo-x.xlsx', '~$abierto.xlsx'):
                (carpeta / f).unlink(missing_ok=True)

    def test_rechaza_por_tamano_sin_leer_el_cuerpo(self):
        r = self.cliente.post('/api/datos', params={'nombre': 'x.xlsx'}, content=b'PK',
                              headers={'Content-Length': str(30 * 1024 * 1024)})
        self.assertEqual(r.status_code, 413)

    def test_nombre_duplicado_conserva_el_libro_previo(self):
        libro = self.cliente.get('/api/escenarios/alstom-lento').content
        datos = dict(params={'nombre': 'semana.xlsx'}, content=libro)
        self.assertEqual(self.cliente.post('/api/datos', **datos).status_code, 200)
        n = self.ordenes()
        self.assertEqual(self.cliente.post('/api/datos', **datos).status_code, 409)
        self.assertEqual(self.ordenes(), n)

    def test_mutacion_sin_origen_o_con_otro_esquema(self):
        solicitud = self.cliente.build_request('DELETE', '/api/datos')
        del solicitud.headers['Origin']
        self.assertEqual(self.cliente.send(solicitud).status_code, 403)
        self.assertEqual(self.cliente.delete('/api/datos', headers={
            'Origin': 'https://testserver',
        }).status_code, 403)


    def test_el_vigilante_espera_a_que_termine_un_cambio(self):
        # en Windows un libro abierto por la recarga no se puede borrar: no deben cruzarse
        import api.main as api
        llamadas = []
        with mock.patch.object(api, 'firma', return_value=('otra',)), \
             mock.patch.object(api, 'recargar', side_effect=lambda: llamadas.append(1)):
            alto = Event()
            vigilante = Thread(target=api.vigilar, args=(alto, 0.01), daemon=True)
            try:
                with api.app.state.mutacion:
                    vigilante.start()
                    time.sleep(0.2)
                    durante = len(llamadas)
                time.sleep(0.2)
            finally:
                alto.set()
                vigilante.join(5)
        self.assertEqual(durante, 0)
        self.assertTrue(llamadas)


if __name__ == '__main__':
    unittest.main()
