import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIBRETA = Path(__file__).parent.parent / "charo" / "libreta.py"
PEGA = {
    "frase": "Le he dado tres veces y tengo tres citas.",
    "titulo": "Pulsar «Reservar» varias veces crea varias citas",
    "donde": "Pantalla «Reservar»",
    "pasos": ["Elegir el viernes", "Pulsar «Reservar» tres veces"],
    "pasa": "Salen tres citas iguales",
    "deberia": "Salir una sola cita",
    "como_de_mal": "se_ha_roto",
    "encargo": "E1",
    "captura": "p.png",
    "marca": "8,80,246,22",
}
DICTAMEN = {"pega": "C1", "comprobado": True, "vuelve_a_pasar": True, "condicion": 2, "aviso_a_la_vista": False,
            "explicacion": "Salen tres", "pistas": ["tres POST"], "captura": ""}


class PruebaLibreta(unittest.TestCase):
    modo = "charo"
    ids = "E1,E2"
    extra = ()

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)
        self.carpeta = self.raiz / "visita"
        self.carpeta.mkdir()
        (self.carpeta / "p.png").write_bytes(b"png")
        (self.raiz / "fuera.png").write_bytes(b"png")
        self.salida = self.raiz / "apuntes.jsonl"
        self.proceso = subprocess.Popen(
            [sys.executable, "-I", LIBRETA, "--modo", self.modo, "--salida", self.salida,
             "--carpeta", self.carpeta, "--ids", self.ids, *self.extra],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.cierra)
        self.n = 0

    def cierra(self):
        self.proceso.kill()
        self.proceso.communicate()

    def envia(self, linea):
        self.proceso.stdin.write(linea + "\n")
        self.proceso.stdin.flush()

    def rpc(self, metodo, **params):
        self.n += 1
        self.envia(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": metodo, "params": params}))
        r = json.loads(self.proceso.stdout.readline())
        self.assertEqual(r["id"], self.n)
        return r

    def pide(self, herramienta, **campos):
        r = self.rpc("tools/call", name=herramienta, arguments=campos)["result"]
        return r.get("isError", False), r["content"][0]["text"]

    def acepta(self, herramienta, **campos):
        mal, texto = self.pide(herramienta, **campos)
        self.assertFalse(mal, texto)

    def rechaza(self, trozo, herramienta, **campos):
        antes = self.apuntes()
        mal, texto = self.pide(herramienta, **campos)
        self.assertTrue(mal, texto)
        self.assertIn(trozo, texto)
        self.assertEqual(self.apuntes(), antes)

    def apuntes(self):
        if not self.salida.exists():
            return []
        return [json.loads(l) for l in self.salida.read_text(encoding="utf-8").splitlines()]

    def herramientas(self):
        return {t["name"] for t in self.rpc("tools/list")["result"]["tools"]}


class PruebaCharo(PruebaLibreta):
    def test_se_presenta(self):
        r = self.rpc("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["result"]["capabilities"])
        self.envia('{"jsonrpc":"2.0","method":"notifications/initialized"}')
        self.assertEqual(self.rpc("ping")["result"], {})

    def test_ve_solo_sus_herramientas(self):
        self.assertEqual(self.herramientas(), {"apuntar_pega", "marcar_encargo", "despedirse"})

    def test_una_linea_rota_no_la_tumba(self):
        self.envia("esto no es json")
        self.envia("[]")
        self.assertEqual(self.rpc("ping")["result"], {})

    def test_un_texto_imposible_no_la_tumba(self):
        self.envia('{"jsonrpc":"2.0","id":99,"method":"tools/call","params":{"name":"apuntar_pega","arguments":'
                   + json.dumps({**PEGA, "frase": "roto"}).replace('"roto"', '"\\ud83d"') + '}}')
        self.assertEqual(json.loads(self.proceso.stdout.readline())["id"], 99)
        self.assertEqual(self.rpc("ping")["result"], {})

    def test_herramienta_y_metodo_que_no_existen(self):
        self.rechaza("No existe", "dictaminar", **DICTAMEN)
        self.assertEqual(self.rpc("otra/cosa")["error"]["code"], -32601)

    def test_apunta_una_pega(self):
        self.acepta("apuntar_pega", **PEGA)
        self.assertEqual(self.apuntes(), [{"tipo": "apuntar_pega", **PEGA}])

    def test_se_guarda_al_momento(self):
        self.pide("apuntar_pega", **PEGA)
        self.proceso.kill()
        self.assertEqual(self.apuntes()[0]["titulo"], PEGA["titulo"])

    def test_pega_sin_pasos(self):
        self.rechaza("pasos", "apuntar_pega", **{**PEGA, "pasos": []})

    def test_pega_sin_captura_o_con_una_de_fuera(self):
        for captura in ("no-existe.png", "../fuera.png", str(self.raiz / "fuera.png"), ".", ""):
            self.rechaza("captura", "apuntar_pega", **{**PEGA, "captura": captura})

    def test_la_marca_son_cuatro_numeros_o_nada(self):
        for marca in ("8,80", "a,b,c,d", "ref=e5", "8,80,0,22"):
            self.rechaza("marca", "apuntar_pega", **{**PEGA, "marca": marca})
        for marca in ("", "8, 80.5, 246, 22"):
            self.acepta("apuntar_pega", **{**PEGA, "marca": marca})

    def test_pega_de_un_encargo_que_no_existe(self):
        self.rechaza("E9", "apuntar_pega", **{**PEGA, "encargo": "E9"})
        self.acepta("apuntar_pega", **{**PEGA, "encargo": ""})

    def test_campos_que_faltan_o_no_valen(self):
        sin_titulo = {c: v for c, v in PEGA.items() if c != "titulo"}
        self.rechaza("titulo", "apuntar_pega", **sin_titulo)
        self.rechaza("como_de_mal", "apuntar_pega", **{**PEGA, "como_de_mal": "fatal"})
        self.rechaza("pasos", "apuntar_pega", **{**PEGA, "pasos": "uno"})

    def test_encargo_sin_hacer_necesita_una_pega_seria(self):
        no = {"encargo": "E1", "hecho": False, "comentario": "No pude"}
        self.rechaza("apunta", "marcar_encargo", **no)
        self.acepta("apuntar_pega", **{**PEGA, "como_de_mal": "me_molesta"})
        self.rechaza("apunta", "marcar_encargo", **no)
        self.acepta("apuntar_pega", **PEGA)
        self.acepta("marcar_encargo", **no)

    def test_encargo_que_no_existe(self):
        self.rechaza("E7", "marcar_encargo", encargo="E7", hecho=True, comentario="")

    def test_no_se_despide_con_encargos_sin_marcar(self):
        adios = {"opinion": "Regular", "me_ha_gustado": ["El color"]}
        self.acepta("marcar_encargo", encargo="E1", hecho=True, comentario="Sí")
        self.rechaza("E2", "despedirse", **adios)
        self.acepta("marcar_encargo", encargo="E2", hecho=True, comentario="Sí")
        self.acepta("despedirse", **adios)
        self.assertEqual(self.apuntes()[-1], {"tipo": "despedirse", **adios})


class PruebaNotario(PruebaLibreta):
    modo = "notario"
    ids = "C1,C2"

    def test_dictamina(self):
        self.assertEqual(self.herramientas(), {"dictaminar"})
        self.acepta("dictaminar", **DICTAMEN)
        self.assertEqual(self.apuntes(), [{"tipo": "dictaminar", **DICTAMEN}])

    def test_pega_que_no_le_toca(self):
        self.rechaza("C9", "dictaminar", **{**DICTAMEN, "pega": "C9"})

    def test_condicion_de_0_a_3(self):
        self.rechaza("condicion", "dictaminar", **{**DICTAMEN, "condicion": 4})


class PruebaSecretario(PruebaLibreta):
    modo = "secretario"
    ids = "v1-1,v1-2,v2-1"
    extra = ("--conocidas", "C1")

    def grupos(self, *grupos):
        return {"grupos": [{"pegas": p, "misma_que": m} for p, m in grupos]}

    def test_junta(self):
        self.assertEqual(self.herramientas(), {"juntar"})
        self.acepta("juntar", **self.grupos((["v1-1", "v2-1"], ""), (["v1-2"], "C1")))

    def test_falta_una_o_se_repite(self):
        self.rechaza("v2-1", "juntar", **self.grupos((["v1-1", "v1-2"], "")))
        self.rechaza("v1-1", "juntar", **self.grupos((["v1-1", "v1-2", "v2-1"], ""), (["v1-1"], "")))

    def test_inventada_o_vacio(self):
        self.rechaza("v8-1", "juntar", **self.grupos((["v1-1", "v1-2", "v2-1", "v8-1"], "")))
        self.rechaza("misma_que", "juntar", grupos=[{"pegas": ["v1-1", "v1-2", "v2-1"]}])
        self.rechaza("C5", "juntar", **self.grupos((["v1-1", "v1-2", "v2-1"], "C5")))
        self.rechaza("pegas", "juntar", **self.grupos((["v1-1", "v1-2", "v2-1"], ""), ([], "")))


del PruebaLibreta

if __name__ == "__main__":
    unittest.main()
