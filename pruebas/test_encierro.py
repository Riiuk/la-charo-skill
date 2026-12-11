import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from charo.encierro import Encierro, encerrar, faltan, preguntar

FALSO = Path(__file__).parent / "claude_falso.py"


def vive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().split(")")[-1].split()[0] != "Z"
    except FileNotFoundError:
        return False


class PruebaEncierro(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)
        self.carpeta = self.raiz / "visita"
        self.notas = self.raiz / "args.json"

    def lanza(self, caso, **cambios):
        datos = dict(carpeta=self.carpeta, instrucciones="Eres Charo", mensaje="Pide hora",
                     modo="charo", salida=self.raiz / "apuntes.jsonl", ids=("E1", "E2"),
                     dominios=("127.0.0.1:8941", "localhost:8941", "pagos.prueba.es"))
        with mock.patch.dict(os.environ, {"CHARO_CLAUDE": str(FALSO), "CHARO_FALSO": caso,
                                          "CHARO_FALSO_ARGS": str(self.notas)}):
            return encerrar(Encierro(**(datos | cambios)))

    def guion(self):
        return json.loads(self.notas.read_text())

    def opcion(self, nombre):
        args = self.guion()["args"]
        return args[args.index(nombre) + 1]

    def hijo_muerto(self):
        pid = int(Path(f"{self.notas}.hijo").read_text())
        for _ in range(50):
            if not vive(pid):
                return True
            time.sleep(0.1)
        return False

    def test_bien(self):
        fin = self.lanza("bien")
        self.assertEqual(fin.motivo, "acabada", fin.detalle)
        self.assertEqual((fin.uso.sesion, fin.uso.semana, fin.uso.reinicia), (42, 54, 1797000600))

    def test_herramienta_de_mas(self):
        fin = self.lanza("herramienta-de-mas")
        self.assertEqual(fin.motivo, "error")
        self.assertIn("Bash", fin.detalle)
        self.assertTrue(self.hijo_muerto())

    def test_sin_su_libreta(self):
        fin = self.lanza("sin-libreta")
        self.assertEqual(fin.motivo, "error")
        self.assertIn("despedirse", fin.detalle)

    def test_se_corta_al_94(self):
        for caso in ("uso-95", "semana-95"):
            fin = self.lanza(caso)
            self.assertEqual(fin.motivo, "uso")
            self.assertEqual(fin.uso.maximo, 95)
            self.assertTrue(self.hijo_muerto())

    def test_si_anthropic_lo_rechaza_es_por_uso(self):
        self.assertEqual(self.lanza("rechazado").motivo, "uso")

    def test_tope_de_tiempo(self):
        fin = self.lanza("eterno", minutos=0.02)
        self.assertEqual(fin.motivo, "tiempo")
        self.assertTrue(self.hijo_muerto())

    def test_revienta(self):
        fin = self.lanza("revienta")
        self.assertEqual(fin.motivo, "error")
        self.assertIn("se ha roto", fin.detalle)
        self.assertEqual(self.lanza("error").motivo, "error")

    def test_sin_claude(self):
        with mock.patch.dict(os.environ, {"CHARO_CLAUDE": "/no/existe"}):
            fin = encerrar(Encierro(carpeta=self.carpeta, instrucciones="", mensaje="", modo="charo",
                                    salida=self.raiz / "a.jsonl", ids=()))
        self.assertEqual(fin.motivo, "error")

    def test_dice_los_programas_que_faltan(self):
        with mock.patch.dict(os.environ, {"PATH": "/nada", "CHARO_CLAUDE": "claude"}), \
                mock.patch("charo.encierro.CHROMES", ("/no/hay",)):
            self.assertEqual(faltan(), ["Claude Code", "pnpm", "Google Chrome"])
        with mock.patch.dict(os.environ, {"CHARO_CLAUDE": str(FALSO)}):
            self.assertNotIn("Claude Code", faltan())

    def test_no_puede_salir_de_la_web(self):
        self.lanza("bien")
        args = self.guion()["pw"]["browser"]["launchOptions"]["args"]
        self.assertEqual(args, ["--host-resolver-rules=MAP 127.0.0.1:8941 127.0.0.1, MAP localhost:8941 127.0.0.1, "
                                "MAP * ~NOTFOUND, EXCLUDE pagos.prueba.es"])

    def test_la_carpeta_no_lleva_secretos(self):
        self.lanza("bien")
        self.assertEqual(self.guion()["carpeta"], [])
        self.assertEqual(self.guion()["cwd"], str(self.carpeta.resolve()))
        self.assertNotIn("Pide hora", self.guion()["args"])      # va por la entrada: no sale en «ps»
        self.assertEqual(self.guion()["mensaje"], "Pide hora")

    def test_la_libreta_dentro_de_la_carpeta_no_vale(self):
        with self.assertRaises(ValueError):
            self.lanza("bien", salida=self.carpeta / "apuntes.jsonl")

    def test_charo_no_ve_la_consola_y_el_notario_si(self):
        self.lanza("bien")
        prohibidas, permitidas = self.opcion("--disallowedTools"), self.opcion("--allowedTools")
        for t in ("console_messages", "network_requests", "evaluate", "run_code_unsafe"):
            self.assertIn(f"mcp__navegador__browser_{t}", prohibidas.split())
        self.assertNotIn("mcp__navegador__browser_console_messages", permitidas.split())
        self.assertIn("mcp__navegador__browser_resize", prohibidas.split())     # el tamaño lo pone la visita
        self.lanza("bien", modo="notario", ids=("C1",))
        self.assertIn("mcp__navegador__browser_console_messages", self.opcion("--allowedTools").split())
        self.assertIn("mcp__navegador__browser_resize", self.opcion("--allowedTools").split())
        self.assertIn("mcp__navegador__browser_evaluate", self.opcion("--disallowedTools").split())

    def test_movil_y_ordenador(self):
        self.lanza("bien", movil=True)
        nav = self.guion()["mcp"]["mcpServers"]["navegador"]["args"]
        self.assertEqual(nav[nav.index("--device") + 1], "iPhone SE")
        self.lanza("bien")
        nav = self.guion()["mcp"]["mcpServers"]["navegador"]["args"]
        self.assertEqual(nav[nav.index("--viewport-size") + 1], "1366x768")

    def test_ve_donde_esta_cada_cosa(self):
        self.lanza("bien")
        nav = self.guion()["mcp"]["mcpServers"]["navegador"]["args"]
        self.assertIn("--snapshot-boxes", nav)
        self.assertNotIn("--caps", nav)

    def test_el_secretario_va_sin_navegador(self):
        self.lanza("bien", modo="secretario", navegador=False, ids=("v1-1",), conocidas=("C1",))
        self.assertEqual(list(self.guion()["mcp"]["mcpServers"]), ["libreta"])
        libreta = self.guion()["mcp"]["mcpServers"]["libreta"]["args"]
        self.assertEqual(libreta[libreta.index("--conocidas") + 1], "C1")

    def test_preguntar(self):
        with mock.patch.dict(os.environ, {"CHARO_CLAUDE": str(FALSO), "CHARO_FALSO": "frase",
                                          "CHARO_FALSO_ARGS": str(self.notas)}):
            self.assertEqual(preguntar("Eres Charo", "Despídete", self.carpeta),
                             "Para ser darle al tecladito, no está mal.")
            os.environ["CHARO_FALSO"] = "revienta"
            self.assertEqual(preguntar("Eres Charo", "Despídete", self.carpeta), "")
        self.assertEqual(self.opcion("--tools"), "")


if __name__ == "__main__":
    unittest.main()
