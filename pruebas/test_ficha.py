import tempfile
import unittest
from pathlib import Path

from charo.ficha import FichaMala, leer

BUENA = '''+++
producto = "Citas de la peluquería"
version = "1.0"
terminado = true
que_es = "Una web para pedir hora en la peluquería"
para_quien = "Cualquiera"
que_sabe = ""
url = "http://127.0.0.1:8941/"
donde = "copia"
datos = "En memoria: se pierden al cerrar"
tambien = []
usuario = "charo@prueba.es"
clave = "azul-ceniza-1958"
prohibido = []
restablecer = ""
[[encargos]]
texto = "Pedir hora para el viernes"
[[encargos]]
texto = "Cambiar la hora"
[[encargos]]
texto = "Mirar cuánto cuesta"
+++
Notas para Abel.
'''

UN_ENCARGO = '[[encargos]]\ntexto = "Otra cosa"\n'


class PruebaFicha(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "ficha.md"

    def escribe(self, texto):
        self.ruta.write_text(texto, encoding="utf-8")
        return self.ruta

    def fallos(self, texto):
        with self.assertRaises(FichaMala) as c:
            leer(self.escribe(texto))
        return c.exception.fallos

    def test_lee_la_ficha(self):
        f = leer(self.escribe(BUENA))
        self.assertEqual([e.id for e in f.encargos], ["E1", "E2", "E3"])
        self.assertEqual(f.encargos[1].texto, "Cambiar la hora")
        self.assertEqual(f.producto, "Citas de la peluquería")
        self.assertEqual(f.dominios, ("127.0.0.1:8941", "localhost:8941"))

    def test_los_dominios_llevan_los_de_tambien(self):
        f = leer(self.escribe(BUENA.replace("tambien = []", 'tambien = ["pagos.prueba.es"]')))
        self.assertEqual(f.dominios, ("127.0.0.1:8941", "localhost:8941", "pagos.prueba.es"))

    def test_los_dominios_de_fuera_y_los_locales(self):
        con = lambda url, tambien: leer(self.escribe(BUENA.replace("http://127.0.0.1:8941/", url).replace(
            "tambien = []", f"tambien = {tambien}"))).dominios
        self.assertEqual(con("https://citas.es/app", '["*.supabase.co", "api.citas.es:8443"]'),
                         ("citas.es", "*.supabase.co", "api.citas.es"))
        self.assertEqual(con("http://localhost/", '["127.0.0.1:54321"]'),
                         ("127.0.0.1:80", "localhost:80", "127.0.0.1:54321", "localhost:54321"))

    def test_tambien_mal_escrito(self):
        for malo in ("https://x.supabase.co", "x.es/api", "dos palabras", "localhost", "x.es, EXCLUDE *"):
            fallos = self.fallos(BUENA.replace("tambien = []", f'tambien = ["{malo}"]'))
            self.assertIn(f"«{malo}»", fallos[0])

    def test_dice_todos_los_fallos_a_la_vez(self):
        mala = BUENA.replace("terminado = true", "terminado = false").replace(
            'datos = "En memoria: se pierden al cerrar"', 'datos = ""')
        self.assertEqual(self.fallos(mala), [
            "El producto no está terminado.",
            "Falta decir dónde está la copia de los datos."])

    def test_de_tres_a_seis_encargos(self):
        dos = BUENA.replace('[[encargos]]\ntexto = "Cambiar la hora"\n', "")
        siete = BUENA.replace("+++\nNotas", UN_ENCARGO * 4 + "+++\nNotas")
        for texto in (dos, siete):
            self.assertIn("Hacen falta de tres a seis encargos.", self.fallos(texto))

    def test_en_produccion_no_se_restablece(self):
        mala = BUENA.replace('donde = "copia"', 'donde = "produccion"').replace(
            'restablecer = ""', 'restablecer = "algo"')
        self.assertIn("En producción no se puede restablecer nada.", self.fallos(mala))

    def test_donde_desconocido(self):
        self.assertIn('«donde» tiene que ser copia, sin datos o produccion.',
                      self.fallos(BUENA.replace('donde = "copia"', 'donde = "aqui"')))

    def test_url_que_no_es_una_web(self):
        self.assertIn("La dirección tiene que empezar por http:// o https://.",
                      self.fallos(BUENA.replace("http://127.0.0.1:8941/", "127.0.0.1:8941")))

    def test_faltan_datos_y_tipos_raros(self):
        self.assertIn("Falta «que_es».", self.fallos(BUENA.replace("que_es =", "otra =")))
        self.assertIn("«version» tiene que ser un texto.", self.fallos(BUENA.replace('"1.0"', "1.0")))
        self.assertIn("«prohibido» tiene que ser una lista de textos.",
                      self.fallos(BUENA.replace("prohibido = []", 'prohibido = "pagar"')))

    def test_sin_marcas_toml_roto_o_sin_archivo_es_ficha_mala(self):
        for texto in ("hola", "+++\nproducto = \n+++\n", "+++\nproducto = 'x'\n"):
            self.assertEqual(len(self.fallos(texto)), 1)
        with self.assertRaises(FichaMala):
            leer(self.ruta.with_name("no-existe.md"))


if __name__ == "__main__":
    unittest.main()
