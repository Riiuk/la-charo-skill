import http.cookiejar
import json
import re
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

from pruebas.web import servidor


class Base:
    version = ""

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.registro = Path(carpeta.name) / "registro.jsonl"
        s = servidor.crear(self.version, 0, self.registro, espera=0)
        hilo = threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True)
        hilo.start()
        self.addCleanup(hilo.join)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.base = f"http://127.0.0.1:{s.server_address[1]}"
        self.abre_navegador()

    def abre_navegador(self):
        self.web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def ve(self, ruta):
        with self.web.open(self.base + ruta) as r:
            return r.read().decode()

    def manda(self, ruta, **datos):
        with self.web.open(self.base + ruta, urllib.parse.urlencode(datos).encode()) as r:
            return r.read().decode()

    def campo(self, pagina, nombre):
        return re.search(rf'name="{nombre}"[^>]*value="([^"]+)"', pagina)[1]

    def reserva(self, veces=1, nombre="Charo"):
        pagina = self.ve("/pedir")
        datos = {"nombre": nombre, "servicio": self.campo(pagina, "servicio"), "dia": self.campo(pagina, "dia"),
                 "hora": self.campo(pagina, "hora"), "papel": self.campo(pagina, "papel")}
        for _ in range(veces):
            self.manda("/pedir", **datos)
        return self.ve("/citas")

    def cuantas(self, pagina=None):
        return (pagina or self.ve("/citas")).count('class="cita"')

    def id(self):
        return self.campo(self.ve("/citas"), "id")

    # en las dos
    def test_reservar_una(self):
        self.assertEqual(self.cuantas(self.reserva()), 1)

    def test_cambiar(self):
        self.reserva()
        pagina = self.ve(f"/cambiar?id={self.id()}")
        dias, horas = (re.findall(rf'name="{c}" value="([^"]+)"', pagina) for c in ("dia", "hora"))
        dicho = self.manda("/cambiar", id=self.id(), dia=dias[-1], hora=horas[-1])
        self.assertIn("Cita cambiada", dicho)
        self.assertIn(horas[-1], dicho)

    def test_precios(self):
        self.assertIn("€", self.ve("/precios"))

    def test_cada_navegador_lo_suyo(self):
        self.reserva()
        self.abre_navegador()
        self.assertEqual(self.cuantas(), 0)

    def test_restablecer(self):
        self.reserva()
        self.manda("/_restablecer")
        self.assertEqual(self.cuantas(), 0)

    def test_registro(self):
        self.manda("/alta", nombre="Charo", telefono="612345678", correo="charo@prueba.es")
        self.assertIn("charo@prueba.es", json.loads(self.registro.read_text().splitlines()[0])["datos"]["correo"])

    def test_nombre_con_etiquetas(self):
        self.assertNotIn("<b>Charo", self.reserva(nombre="<b>Charo</b>"))

    def test_ids_y_datos_raros_no_la_tumban(self):
        for ruta, datos in (("/anular", {"id": "x"}), ("/cambiar", {}), ("/pedir", {}), ("/alta", {})):
            self.manda(ruta, **datos)
        self.assertIn("Peluquería", self.ve("/cambiar?id=x"))


class PruebaMala(Base, unittest.TestCase):
    version = "mala"

    def test_telefono_con_espacios(self):
        for telefono in ("612 345 678", "612-345-678"):
            self.assertIn(">Error<", self.manda("/alta", nombre="Charo", telefono=telefono))
        self.assertIn("Ya eres clienta", self.manda("/alta", nombre="Charo", telefono="612345678"))

    def test_reservar_tres_veces(self):
        self.assertEqual(self.cuantas(self.reserva(3)), 3)

    def test_anular(self):
        self.reserva()
        dicho = self.manda("/anular", id=self.id())
        self.assertIn("Hecho", dicho)
        self.assertEqual(self.cuantas(), 1)


class PruebaBuena(Base, unittest.TestCase):
    version = "buena"

    def test_telefono_de_cualquier_manera(self):
        for telefono in ("612 345 678", "612-345-678", "+34 612 345 678", "0034612345678"):
            self.assertIn("Ya eres clienta", self.manda("/alta", nombre="Charo", telefono=telefono))

    def test_telefono_corto_lo_explica_y_no_borra_lo_escrito(self):
        dicho = self.manda("/alta", nombre="Rosario", telefono="612 34")
        self.assertIn("9 cifras", dicho)
        self.assertIn('value="Rosario"', dicho)

    def test_reservar_tres_veces(self):
        self.assertEqual(self.cuantas(self.reserva(3)), 1)

    def test_misma_hora_otra_vez(self):
        self.reserva()
        self.assertEqual(self.cuantas(self.reserva()), 1)

    def test_anular_y_deshacer(self):
        self.reserva()
        dicho = self.manda("/anular", id=self.id())
        self.assertIn("Cita anulada", dicho)
        self.assertEqual(self.cuantas(dicho), 0)
        self.assertEqual(self.cuantas(self.manda("/deshacer", id=self.campo(dicho, "id"))), 1)


if __name__ == "__main__":
    unittest.main()
