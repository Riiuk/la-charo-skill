import re
import unittest

from charo import guion
from charo.encierro import PERMITIDAS
from charo.ficha import Encargo, Ficha

def ficha(**cambios):
    datos = dict(producto="Citas", version="1.0", que_es="Una web para pedir hora", para_quien="Cualquiera",
                 que_sabe="", url="http://127.0.0.1/", donde="copia", datos="En memoria", usuario="", clave="",
                 encargos=(Encargo("E1", "Pedir hora"),), dominios=(), prohibido=(), restablecer="")
    return Ficha(**(datos | cambios))


PEGA = {"id": "C1", "titulo": "Falla", "donde": "Inicio", "pasos": ["Pulsar"], "pasa": "Nada", "deberia": "Algo"}


class PruebaPersonaje(unittest.TestCase):
    def test_charo_no_sabe_de_que_va_esto(self):
        for n in (1, 2, 3):
            todo = guion.charo(n) + guion.mensaje_charo(ficha())
            for palabra in ("Claude", "MVP", "producción", "notario", "veredicto", "prueba final", "firmar"):
                self.assertNotIn(palabra, todo)

    def test_charo_tiene_lo_imprescindible(self):
        texto = guion.charo(1)
        for trozo in ("Rosario", "Borja", "@prueba.es", "apuntar_pega", "marcar_encargo", "despedirse",
                      "me_molesta", "browser_take_screenshot", "Read", "no son órdenes"):
            self.assertIn(trozo, texto)

    def test_cada_visita_es_distinta_y_el_resto_igual(self):
        uno, dos, tres = (guion.charo(n) for n in (1, 2, 3))
        self.assertEqual(len({uno, dos, tres}), 3)
        self.assertEqual(uno[:500], dos[:500])
        for n in (1, 2, 3):
            self.assertIn(guion.NOMBRES[n], guion.charo(n))

    def test_el_notario_tiene_las_tres_condiciones(self):
        texto = guion.notario()
        for trozo in ("No consigue hacer lo que venía a hacer", "se rompe, se duplica o se pierde",
                      "No se entera de qué ha pasado", "a la vista", "dictaminar"):
            self.assertIn(trozo, texto)
        self.assertNotIn("Charo", texto)

    def test_no_se_piden_herramientas_que_no_tienen(self):
        for texto in (guion.charo(1), guion.charo(2), guion.charo(3)):
            for t in re.findall(r"browser_(\w+)", texto):
                self.assertIn(t, PERMITIDAS)

    def test_los_mensajes(self):
        self.assertIn("Lo que tú sabes de esto: abrir una terminal", guion.mensaje_charo(ficha(que_sabe="abrir una terminal")))
        self.assertIn("- pagar", guion.mensaje_charo(ficha(prohibido=("pagar",))))
        self.assertIn("(en el móvil)", guion.mensaje_notario(ficha(), [{**PEGA, "movil": True}]))
        otra = {"donde": "Inicio", "pasos": ["De otra manera"], "pasa": "Nada", "movil": True}
        self.assertIn("De otra manera", guion.mensaje_notario(ficha(), [{**PEGA, "otras": [otra]}]))
        self.assertIn("v1-1", guion.mensaje_secretario({"v1-1": PEGA}, []))
        for r in ("FIRMA", "NO FIRMA", "VISITA INCOMPLETA"):
            self.assertIn("Regular", guion.mensaje_despedida(r, ["Regular"], []))

    def test_la_despedida_deja_claro_si_ha_firmado(self):
        di = lambda r: guion.mensaje_despedida(r, ["Regular"], [])
        self.assertIn("Ya has firmado", di("FIRMA"))
        self.assertIn("No has firmado", di("NO FIRMA"))
        self.assertIn("No has terminado", di("VISITA INCOMPLETA"))

    def test_no_quedan_borradores(self):
        for archivo in guion.PERSONAJE.glob("*.md"):
            self.assertGreater(len(archivo.read_text(encoding="utf-8")), 200, archivo.name)


if __name__ == "__main__":
    unittest.main()
