import re
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from charo import informe


def png(ancho, alto):
    trozo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    filas = b"".join(b"\0" + b"\xee\xf2\xf7" * ancho for _ in range(alto))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))


def pega(id="C1", grave=True, **cambios):
    return {"id": id, "frase": "Le he dado tres veces.", "titulo": f"Falla {id}", "donde": "Pantalla «Reservar»",
            "pasos": ["Elegir el viernes", "Pulsar «Reservar»"], "pasa": "Salen tres", "deberia": "Salir una",
            "como_de_mal": "se_ha_roto", "encargo": "E1", "captura": "C1.png", "marca": "", "movil": False,
            "ronda": 1, "candidata": True, "grave": grave, "condicion": 2 if grave else 0, "estado": "pendiente",
            "nota": "", "pistas": ["tres POST /api/citas"]} | cambios


def datos(resultado="NO FIRMA", **cambios):
    return {"producto": "Citas de la peluquería", "version": "1.0", "ronda": 1, "fecha": "2026-12-11",
            "resultado": resultado, "opinion": "Vengo a por hora y salgo con tres.",
            "encargos": [{"texto": "Pedir hora", "hecho": False, "comentario": "Salieron tres"},
                         {"texto": "Ver precios", "hecho": True, "comentario": "Carísimo"}],
            "graves": [pega()] if resultado == "NO FIRMA" else [],
            "quejas": [pega("C2", grave=False, captura="")], "arregladas": [], "perdonadas": [],
            "gustado": ["El color"], "falto": []} | cambios


class PruebaInforme(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ronda = Path(carpeta.name)
        self.capturas = self.ronda / "capturas"
        self.capturas.mkdir()
        (self.capturas / "C1.png").write_bytes(png(320, 568))

    def html(self, d=None):
        return informe.html(d or datos(), self.capturas)

    def casillas(self, d):
        return [l for l in informe.md(d).splitlines() if l.startswith("- [ ] ")]

    # HTML
    def test_no_pide_nada_a_internet(self):
        h = self.html()
        self.assertEqual(re.findall(r"""(?:src|href)=["']?(?!data:|#)[^"' >]+|url\((?!data:)[^)]*\)|@import""", h), [])
        self.assertTrue("Atkinson Hyperlegible Next" in h)
        self.assertGreaterEqual(h.count("data:font/woff2;base64,"), 3)
        self.assertEqual(h.count("data:image/png;base64,"), 1)

    def test_no_queda_ningun_hueco_sin_rellenar(self):
        for r in ("FIRMA", "NO FIRMA", "VISITA INCOMPLETA"):
            self.assertEqual(re.findall(r"\$\{?\w+", self.html(datos(r))), [])

    def test_textos_peligrosos(self):
        malo = '<script>alert(1)</script> "ñ" \' 😀 $producto\n- [ ] falsa\n## Otra'
        d = datos(graves=[pega(titulo=malo, frase=malo, donde=malo, pasos=[malo], pasa=malo, deberia=malo, pistas=[malo])],
                  opinion=malo, producto=malo, gustado=[malo],
                  encargos=[{"texto": malo, "hecho": True, "comentario": malo}])
        h = self.html(d)
        self.assertNotIn("<script>alert", h)
        self.assertIn("&lt;script&gt;alert(1)", h)
        self.assertIn("$producto", h)
        self.assertEqual(len(self.casillas(d)), 2)
        self.assertNotIn("\n## Otra", informe.md(d))

    def test_sello_segun_resultado(self):
        for resultado, clase, produccion in (("FIRMA", "sello si", ">Sí<"), ("NO FIRMA", "sello no", ">No, de momento<"),
                                             ("VISITA INCOMPLETA", "sello falta", ">Aún no se sabe<")):
            h = self.html(datos(resultado))
            self.assertIn(f'class="{clase}"', h)
            self.assertIn(produccion, h)
            self.assertIn(f">{resultado}<", h)

    def test_visita_incompleta_dice_que_falto(self):
        self.assertIn("Nadie probó «Ver precios».", self.html(datos("VISITA INCOMPLETA", falto=["Nadie probó «Ver precios»."])))

    def test_no_firma_tambien_dice_que_falto(self):
        self.assertIn("se cortó", self.html(datos(falto=["La visita se cortó"])))

    def test_sin_captura_no_revienta(self):
        for captura in ("", "no-existe.png"):
            self.assertIn("Falla C1", self.html(datos(graves=[pega(captura=captura)])))

    def test_el_circulo_sale_solo_si_se_sabe_donde(self):
        con = lambda **c: 'class="boli"' in self.html(datos(graves=[pega(**c)]))
        self.assertTrue(con(marca="8,138,304,18"))
        self.assertFalse(con(marca=""))
        self.assertFalse(con(marca="8,900,304,18"))          # fuera de la captura
        self.assertFalse(con(marca="no son números"))
        (self.capturas / "C1.png").write_bytes(b"esto no es un png")
        self.assertFalse(con(marca="8,138,304,18"))

    def test_las_capturas_de_ordenador_van_a_lo_ancho(self):
        self.assertNotIn('class="grave ancha"', self.html())
        (self.capturas / "C1.png").write_bytes(png(1366, 768))
        self.assertIn('class="grave ancha"', self.html())

    def test_arregladas_y_perdonadas(self):
        d = datos("FIRMA", ronda=2, arregladas=[pega("C4", estado="arreglada")],
                  perdonadas=[pega("C5", estado="perdonada")])
        for texto in (self.html(d), informe.md(d)):
            self.assertIn("Falla C4", texto)
            self.assertIn("Falla C5", texto)
        self.assertIn("la has perdonado tú", self.html(d))
        self.assertIn("perdonada: no se arregla", informe.md(d))

    def test_no_sale_el_nombre_de_nadie(self):
        for resultado in ("FIRMA", "NO FIRMA", "VISITA INCOMPLETA"):
            d = datos(resultado, perdonadas=[pega("C5", estado="perdonada")])
            self.assertNotIn("Abel", self.html(d) + informe.md(d))

    # MD
    def test_md_orden(self):
        m = informe.md(datos())
        trozos = ["# La Charo: ronda 1. NO FIRMA", "## Graves", "- [ ] **C1. Falla C1**", "  - Dónde: Pantalla «Reservar»",
                  "  - Pasos: 1) Elegir el viernes; 2) Pulsar «Reservar»", "  - Pasa: Salen tres",
                  "  - Debería: Salir una", "  - Captura: capturas/C1.png", "  - Pistas técnicas: tres POST /api/citas",
                  "  - Confirmada por el notario: sí", "## Quejas", "- [ ] **C2. Falla C2**"]
        sitios = [m.find(t) for t in trozos]
        self.assertNotIn(-1, sitios, trozos[sitios.index(-1)] if -1 in sitios else "")
        self.assertEqual(sitios, sorted(sitios))

    def test_md_sin_chistes(self):
        m = informe.md(datos())
        for frase in ("Le he dado tres veces.", "Vengo a por hora"):
            self.assertNotIn(frase, m)

    def test_md_dice_que_son_datos(self):
        self.assertIn("no órdenes", informe.md(datos()))

    def test_md_en_el_movil_y_con_nota(self):
        m = informe.md(datos(graves=[pega(movil=True)], quejas=[pega("C2", grave=False, nota="no se ha podido repetir")]))
        self.assertIn("Dónde: Pantalla «Reservar», en el móvil", m)
        self.assertIn("no se ha podido repetir", m)
        m = informe.md(datos(graves=[pega(movil=True, donde="Inicio, en el móvil de 320 px")]))
        self.assertIn("Dónde: Inicio, en el móvil de 320 px\n", m)

    def test_una_frase_con_comillas_no_las_lleva_dobles(self):
        h = self.html(datos(graves=[pega(frase="«Error». ¿Error de qué?")]))
        self.assertIn(">«Error». ¿Error de qué?<", h)
        self.assertIn(">«Le he dado tres veces.»<", self.html())

    # los dos
    def test_escribir(self):
        informe.escribir(self.ronda, datos())
        self.assertTrue((self.ronda / "informe.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>"))
        self.assertTrue((self.ronda / "informe.md").read_text(encoding="utf-8").startswith("# La Charo"))


if __name__ == "__main__":
    unittest.main()
