import fcntl
import http.server
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from charo import ronda
from charo.encierro import Fin
from charo.uso import Uso
from pruebas.test_encierro import vive
from pruebas.test_ficha import BUENA


def pega(mal="se_ha_roto", titulo="Falla", encargo="E1", captura="capturas/a.png"):
    return {"tipo": "apuntar_pega", "frase": "¡Vaya!", "titulo": titulo, "donde": "Inicio",
            "pasos": ["Pulsar"], "pasa": "Nada", "deberia": "Algo", "como_de_mal": mal,
            "encargo": encargo, "captura": captura, "marca": ""}


def marca(encargo, hecho=True, comentario="Sí"):
    return {"tipo": "marcar_encargo", "encargo": encargo, "hecho": hecho, "comentario": comentario}


ADIOS = {"tipo": "despedirse", "opinion": "Regular.", "me_ha_gustado": ["El color"]}
TODOS = [marca("E1"), marca("E2"), marca("E3")]


class PruebaRonda(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        raiz = Path(carpeta.name)
        self.proyecto = raiz / "peluqueria"
        self.charo = self.proyecto / ".charo"
        self.charo.mkdir(parents=True)
        self.ficha(BUENA)
        self.llamadas, self.visitas, self.dictamenes, self.fines = [], {}, {}, {}
        self.informes, self.caidas = [], []
        self.viva = True
        for nombre, valor in (("encerrar", self.encerrar), ("CACHE", raiz / "cache"), ("faltan", lambda: []), ("ESPERA", 0),
                              ("preguntar", lambda *a: "Yo esto no lo firmo."),
                              ("responde", lambda url: self.viva)):
            p = mock.patch.object(ronda, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(ronda.uso, "leer", lambda: self.uso)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(ronda.informe, "escribir", lambda c, d: self.informes.append(d), create=True)
        p.start()
        self.addCleanup(p.stop)
        self.uso = None

    def ficha(self, texto):
        (self.charo / "ficha.md").write_text(texto, encoding="utf-8")

    def encerrar(self, e):
        """Hace de Claude: apunta lo que diga self.visitas y dictamina lo de self.dictamenes."""
        self.llamadas.append(e)
        paso = e.salida.stem
        if e.modo == "charo":
            apuntes = self.visitas.get(paso, [*TODOS, ADIOS])
        elif e.modo == "secretario":
            apuntes = [{"tipo": "juntar", "grupos": [
                {"pegas": [i], "misma_que": "C1" if "C1" in e.conocidas else ""} for i in e.ids]}]
        else:
            apuntes = [{"tipo": "dictaminar", "pega": i, "explicacion": "Visto", "pistas": [], "captura": "",
                        "comprobado": True, **d} for i in e.ids if (d := self.dictamenes.get(i, dict(
                            vuelve_a_pasar=True, condicion=1, aviso_a_la_vista=False)))]
        (e.carpeta / "capturas").mkdir(parents=True)
        (e.carpeta / "capturas" / "a.png").write_bytes(b"imagen de " + paso.encode())
        with e.salida.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(a) + "\n" for a in apuntes)
        if paso in self.caidas:
            self.caidas.remove(paso)
            self.viva = False
        return self.fines.pop(paso, Fin("acabada"))

    def empieza(self, **k):
        return ronda.empezar(self.proyecto, **k)

    def paso(self):
        return ronda.siguiente(self.proyecto)

    def hasta_el_final(self):
        for _ in range(20):
            codigo, mensaje = self.paso()
            if codigo != 0:
                return codigo, mensaje
        self.fail("No acaba nunca")

    def ronda_entera(self):
        self.empieza()
        codigo, mensaje = self.hasta_el_final()
        self.assertEqual(codigo, 10, mensaje)
        return json.loads(self.ultima("datos.json").read_text())

    def ultima(self, archivo):
        return sorted(self.charo.glob("ronda-*"))[-1] / archivo

    def pasos(self):
        return {p["id"]: p["estado"] for p in json.loads(self.ultima("estado.json").read_text())["pasos"]}

    # una ronda normal
    def test_ronda_limpia_firma(self):
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "FIRMA")
        self.assertEqual([e.salida.stem for e in self.llamadas], ["visita-1", "visita-2", "visita-3"])
        self.assertEqual([e.movil for e in self.llamadas], [False, True, False])
        self.assertTrue(all(e["hecho"] for e in datos["encargos"]))
        self.assertEqual(datos["gustado"], ["El color"])
        self.assertEqual(self.informes, [datos])
        self.assertEqual(self.paso()[0], 10)            # otra vez: sigue acabada y no hace nada

    def test_una_grave_confirmada_no_firma(self):
        self.visitas["visita-2"] = [pega(), *TODOS, ADIOS]
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "NO FIRMA")
        self.assertEqual(datos["graves"][0]["id"], "C1")
        self.assertEqual(datos["graves"][0]["captura"], "C1.png")
        self.assertEqual(self.ultima("capturas/C1.png").read_bytes(), b"imagen de visita-2")
        self.assertEqual([e["hecho"] for e in datos["encargos"]], [False, True, True])
        self.assertEqual(datos["opinion"], "Yo esto no lo firmo.")
        self.assertTrue(self.llamadas[-1].movil)        # era del móvil: el notario la repite en el móvil

    def test_grave_que_no_se_repite_baja_a_queja(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.dictamenes["C1"] = dict(vuelve_a_pasar=False, condicion=0, aviso_a_la_vista=False)
        datos = self.ronda_entera()
        self.assertEqual((datos["resultado"], datos["graves"], len(datos["quejas"])), ("FIRMA", [], 1))

    def test_si_el_secretario_falla_dos_veces_van_por_separado(self):
        self.visitas["visita-1"] = [pega("me_molesta"), pega("me_molesta"), *TODOS, ADIOS]
        with mock.patch.object(ronda, "encerrar",
                               lambda e: Fin("error") if e.modo == "secretario" else self.encerrar(e)):
            self.empieza()
            self.assertEqual(self.hasta_el_final()[0], 1)
            self.assertEqual(self.hasta_el_final()[0], 10)
        self.assertEqual(len(json.loads(self.ultima("datos.json").read_text())["quejas"]), 2)

    def test_como_mucho_diez_quejas(self):
        self.visitas["visita-1"] = [*(pega("me_molesta") for _ in range(14)), *TODOS, ADIOS]
        self.assertEqual(len(self.ronda_entera()["quejas"]), 10)

    # cortes
    def test_corte_por_uso_conserva_lo_apuntado(self):
        self.visitas["visita-1"] = [pega()]
        self.fines["visita-1"] = Fin("uso", Uso(95, 50, int(time.time()) + 3600, time.time()))
        self.empieza()
        codigo, mensaje = self.paso()
        self.assertEqual(codigo, 75)
        self.assertIn("95 %", mensaje)
        self.assertEqual(self.pasos()["visita-1"], "pendiente")
        self.assertEqual(self.paso()[0], 75)            # aún no se ha reiniciado
        self.assertEqual(len(self.llamadas), 1)
        self.visitas.clear()
        with mock.patch.object(ronda.time, "time", lambda: 4e9):
            self.assertEqual(self.hasta_el_final()[0], 10)
        datos = json.loads(self.ultima("datos.json").read_text())
        self.assertEqual((datos["resultado"], datos["graves"][0]["captura"]), ("NO FIRMA", "C1.png"))

    def test_si_se_mata_el_programa_no_se_pierde_lo_apuntado(self):
        self.empieza()
        self.visitas["visita-1"] = [pega()]

        def muere(e):
            self.encerrar(e)
            raise KeyboardInterrupt
        with mock.patch.object(ronda, "encerrar", muere), self.assertRaises(KeyboardInterrupt):
            self.paso()
        self.visitas.clear()
        self.hasta_el_final()
        self.assertEqual(json.loads(self.ultima("datos.json").read_text())["resultado"], "NO FIRMA")

    def test_visita_sin_despedirse_nunca_firma(self):
        self.visitas["visita-3"] = TODOS
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "VISITA INCOMPLETA")
        self.assertEqual(len(datos["falto"]), 1)

    def test_visita_cortada_por_tiempo_nunca_firma(self):
        self.fines["visita-1"] = Fin("tiempo", None, "Se ha cortado a los 20 minutos.")
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "VISITA INCOMPLETA")
        self.assertIn("20 minutos", datos["falto"][0])

    def test_encargo_que_nadie_probo(self):
        for n in (1, 2, 3):
            self.visitas[f"visita-{n}"] = [marca("E1"), marca("E2"), ADIOS]
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "VISITA INCOMPLETA")
        self.assertIn("Mirar cuánto cuesta", datos["falto"][0])
        self.assertFalse(datos["encargos"][2]["hecho"])

    def test_grave_sin_dictamen_nunca_firma(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.dictamenes["C1"] = None
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "VISITA INCOMPLETA")

    def test_un_error_sin_apuntes_se_reintenta_una_vez(self):
        self.visitas["visita-1"] = []
        self.fines["visita-1"] = Fin("error", None, "No le han llegado sus herramientas")
        self.empieza()
        codigo, mensaje = self.paso()
        self.assertEqual(codigo, 1)
        self.assertIn("herramientas", mensaje)
        self.assertEqual(self.pasos()["visita-1"], "pendiente")
        self.fines["visita-1"] = Fin("error", None, "otra vez")
        self.assertEqual(self.paso()[0], 0)
        self.assertEqual(self.pasos()["visita-1"], "incompleto")

    def test_app_caida(self):
        self.empieza()
        self.viva = False
        codigo, mensaje = self.paso()
        self.assertEqual((codigo, self.llamadas, self.pasos()["visita-1"]), (3, [], "pendiente"))
        self.assertIn("http://127.0.0.1:8941/", mensaje)

    def test_si_el_producto_se_cae_a_mitad_la_visita_se_repite(self):
        self.visitas["visita-3"] = [pega(titulo="No carga"), marca("E1", False), marca("E2"), marca("E3"), ADIOS]
        self.caidas = ["visita-3"]
        self.empieza()
        codigo, mensaje = self.hasta_el_final()
        self.assertEqual((codigo, self.pasos()["visita-3"]), (3, "pendiente"))
        self.assertIn("ha dejado de responder", mensaje)
        self.viva = True
        self.visitas.clear()
        self.assertEqual(self.hasta_el_final()[0], 10)
        self.assertEqual([e.salida.stem for e in self.llamadas].count("visita-3"), 2)

    def test_si_se_cae_dos_veces_no_firma(self):
        self.caidas = ["visita-3", "visita-3"]
        self.empieza()
        for _ in range(2):
            codigo = self.hasta_el_final()[0]
            self.viva = True
        self.assertEqual(self.hasta_el_final()[0], 10)
        datos = json.loads(self.ultima("datos.json").read_text())
        self.assertEqual(datos["resultado"], "VISITA INCOMPLETA")
        self.assertIn("se cayó", datos["falto"][0])

    def test_si_se_cae_al_repetirla_el_notario_no_vale_su_dictamen(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.dictamenes["C1"] = dict(vuelve_a_pasar=False, condicion=0, aviso_a_la_vista=False)
        self.caidas = ["notario-C1", "notario-C1"]
        self.empieza()
        for _ in range(2):
            self.hasta_el_final()
            self.viva = True
        self.hasta_el_final()
        self.assertEqual(json.loads(self.ultima("datos.json").read_text())["resultado"], "VISITA INCOMPLETA")

    def test_el_notario_que_no_ha_podido_comprobarlo(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.dictamenes["C1"] = dict(comprobado=False, vuelve_a_pasar=False, condicion=0, aviso_a_la_vista=False)
        self.assertEqual(self.ronda_entera()["resultado"], "VISITA INCOMPLETA")

    def test_una_queja_sin_comprobar_no_esta_arreglada_ni_estorba(self):
        self.visitas["visita-1"] = [pega("me_molesta"), *TODOS, ADIOS]
        self.ronda_entera()
        self.visitas.clear()
        self.dictamenes["C1"] = dict(comprobado=False, vuelve_a_pasar=False, condicion=0, aviso_a_la_vista=False)
        datos = self.ronda_entera()
        self.assertEqual((datos["resultado"], datos["arregladas"], len(datos["quejas"])), ("FIRMA", [], 1))

    def test_un_encargo_que_nadie_consigue_no_se_firma(self):
        for n in (1, 2, 3):
            self.visitas[f"visita-{n}"] = [pega(), marca("E1", False, "No carga nada"), marca("E2"), marca("E3"), ADIOS]
        self.dictamenes["C1"] = self.dictamenes["C2"] = self.dictamenes["C3"] = dict(
            vuelve_a_pasar=False, condicion=0, aviso_a_la_vista=False)
        datos = self.ronda_entera()
        self.assertEqual(datos["resultado"], "VISITA INCOMPLETA")
        self.assertIn("no consiguió «Pedir hora para el viernes»", datos["falto"][0])
        self.assertFalse(datos["encargos"][0]["hecho"])

    def test_con_el_uso_al_88_no_empieza(self):
        self.empieza()
        for u in (Uso(88, 10, int(time.time()) + 60, time.time()), Uso(10, 90, int(time.time()) + 60, time.time())):
            self.uso = u
            self.assertEqual(self.paso()[0], 75)
        self.assertEqual(self.llamadas, [])
        self.assertIn("semanal", self.paso()[1])
        self.uso = Uso(87, 50, 0, time.time())
        self.assertEqual(self.paso()[0], 0)

    def test_dos_a_la_vez(self):
        self.empieza()
        with (self.charo / "cerrojo").open("w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual(self.paso(), (1, "Ya hay un paso en marcha."))

    def test_restablecer_va_antes_de_cada_visita(self):
        self.ficha(BUENA.replace('restablecer = ""', 'restablecer = "echo x >> veces"'))
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.ronda_entera()
        self.assertEqual((self.proyecto / "veces").read_text().count("x"), 4)       # tres visitas y el notario
        self.ficha(BUENA.replace('restablecer = ""', 'restablecer = "echo no va; exit 3"'))
        self.empieza()
        codigo, mensaje = self.paso()
        self.assertEqual(codigo, 1)
        self.assertIn("no va", mensaje)

    # empezar
    def test_sin_empezar(self):
        self.assertEqual(self.paso()[0], 1)

    def test_produccion_necesita_permiso(self):
        self.ficha(BUENA.replace('donde = "copia"', 'donde = "produccion"'))
        with self.assertRaisesRegex(ronda.Alto, "producción"):
            self.empieza()
        self.empieza(autoriza_produccion=True)

    def test_sin_los_programas_que_hacen_falta(self):
        with mock.patch.object(ronda, "faltan", lambda: ["pnpm", "Google Chrome"]):
            with self.assertRaisesRegex(ronda.Alto, "pnpm, Google Chrome"):
                self.empieza()

    def test_ronda_a_medias(self):
        self.empieza()
        with self.assertRaisesRegex(ronda.Alto, "ronda 1 está a medias"):
            self.empieza()

    def test_mete_charo_en_el_gitignore(self):
        (self.proyecto / ".git").mkdir()
        (self.proyecto / ".gitignore").write_text("node_modules")
        self.ronda_entera()
        self.empieza()
        self.assertEqual((self.proyecto / ".gitignore").read_text(), "node_modules\n.charo/\n")

    def test_sin_repositorio_no_crea_gitignore(self):
        self.empieza()
        self.assertFalse((self.proyecto / ".gitignore").exists())

    # segunda ronda
    def test_segunda_ronda_empieza_por_el_repaso(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.ronda_entera()
        primera = {p: p.read_bytes() for p in (self.charo / "ronda-1").rglob("*") if p.is_file()}
        self.visitas.clear()
        self.llamadas.clear()
        self.dictamenes["C1"] = dict(vuelve_a_pasar=False, condicion=0, aviso_a_la_vista=False)
        datos = self.ronda_entera()
        self.assertEqual((self.llamadas[0].modo, self.llamadas[0].ids), ("notario", ("C1",)))
        self.assertEqual([p["id"] for p in datos["arregladas"]], ["C1"])
        self.assertEqual((datos["resultado"], datos["ronda"]), ("FIRMA", 2))
        self.assertEqual({p: p.read_bytes() for p in primera}, primera)

    def test_grave_que_sigue_lleva_su_captura_a_la_segunda(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.ronda_entera()
        self.visitas.clear()
        datos = self.ronda_entera()
        self.assertEqual((datos["resultado"], datos["ronda"]), ("NO FIRMA", 2))
        self.assertTrue(self.ultima("capturas/C1.png").is_file())

    def test_perdonar(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.ronda_entera()
        ronda.perdonar(self.proyecto, "C1")
        self.visitas.clear()
        datos = self.ronda_entera()
        self.assertEqual((datos["resultado"], [p["id"] for p in datos["perdonadas"]]), ("FIRMA", ["C1"]))
        with self.assertRaises(ronda.Alto):
            ronda.perdonar(self.proyecto, "C9")

    def test_perdonar_la_unica_grave_rehace_el_informe(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.assertEqual(self.ronda_entera()["resultado"], "NO FIRMA")
        self.assertIn("FIRMA", ronda.perdonar(self.proyecto, "C1"))
        self.assertEqual(json.loads(self.ultima("datos.json").read_text())["resultado"], "FIRMA")

    def test_una_queja_perdonada_no_vuelve_a_salir(self):
        self.visitas["visita-1"] = [pega("me_molesta"), *TODOS, ADIOS]
        self.ronda_entera()
        ronda.perdonar(self.proyecto, "C1")
        datos = json.loads(self.ultima("datos.json").read_text())
        self.assertEqual((datos["quejas"], datos["perdonadas"]), ([], []))

    def test_perdonar_con_un_paso_en_marcha(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.ronda_entera()
        with (self.charo / "cerrojo").open("w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ronda.Alto, "en marcha"):
                ronda.perdonar(self.proyecto, "C1")

    # dejarlo
    def test_dejarlo(self):
        self.empieza()
        self.paso()
        self.assertIn("VISITA INCOMPLETA", ronda.dejarlo(self.proyecto))
        self.assertEqual(self.pasos()["visita-2"], "incompleto")
        self.empieza()                                  # ya se puede empezar otra

    def test_cambiar_a_produccion_a_media_ronda(self):
        self.empieza()
        self.ficha(BUENA.replace('donde = "copia"', 'donde = "produccion"'))
        codigo, mensaje = self.paso()
        self.assertEqual((codigo, self.llamadas), (1, []))
        self.assertIn("producción", mensaje)

    # arrancar
    def test_espera_a_que_arranque(self):
        veces = iter([False, False, True])
        self.empieza()
        with mock.patch.object(ronda, "responde", lambda url: next(veces, True)), \
                mock.patch.object(ronda, "ESPERA", 60), mock.patch.object(ronda.time, "sleep", lambda s: None):
            self.assertEqual(self.paso()[0], 0)

    def test_restablecer_que_deja_algo_en_marcha_no_se_cuelga(self):
        self.ficha(BUENA.replace('restablecer = ""', 'restablecer = "sleep 30 & echo listo"'))
        self.empieza()
        antes = time.monotonic()
        self.assertEqual(self.paso()[0], 0)
        self.assertLess(time.monotonic() - antes, 10)

    def test_restablecer_que_no_acaba(self):
        self.ficha(BUENA.replace('restablecer = ""', 'restablecer = "exec sleep 30"'))
        self.empieza()
        with mock.patch.object(ronda, "TOPE_RESTABLECER", 0.2):
            codigo, mensaje = self.paso()
        self.assertEqual(codigo, 1)
        self.assertIn("tarda demasiado", mensaje)

    # encierro
    def test_la_carpeta_de_charo_no_esta_en_el_proyecto(self):
        self.visitas["visita-1"] = [pega(), *TODOS, ADIOS]
        self.ronda_entera()
        for e in self.llamadas:
            self.assertFalse(e.carpeta.resolve().is_relative_to(self.proyecto.resolve()))
            self.assertFalse(e.carpeta.exists())

    def test_lo_que_se_le_cuenta(self):
        self.ronda_entera()
        mensaje = self.llamadas[0].mensaje
        for trozo in ("Una web para pedir hora en la peluquería", "http://127.0.0.1:8941/",
                      "E1: Pedir hora para el viernes", "charo@prueba.es", "azul-ceniza-1958"):
            self.assertIn(trozo, mensaje)
        for trozo in ("En memoria", "1.0", "copia"):        # eso es cosa nuestra
            self.assertNotIn(trozo, mensaje)
        self.assertEqual(self.llamadas[0].dominios, ("127.0.0.1:8941", "localhost:8941"))

    def test_la_clave_no_sale_en_los_datos(self):
        mala = pega(titulo="No entra con azul-ceniza-1958")
        mala["pasos"] = ["Escribir azul-ceniza-1958"]
        self.visitas["visita-1"] = [mala, *TODOS, {**ADIOS, "me_ha_gustado": ["Mi clave, azul-ceniza-1958"]}]
        datos = self.ronda_entera()
        self.assertNotIn("azul-ceniza-1958", self.ultima("datos.json").read_text())
        self.assertNotIn("azul-ceniza-1958", json.dumps(self.informes[-1]))
        self.assertEqual(datos["graves"][0]["pasos"], ["Escribir •••"])

    def test_texto_con_saltos_raros_no_se_pierde(self):
        self.visitas["visita-1"] = [pega(titulo="Una\u2028línea\u0085rara"), *TODOS, ADIOS]
        with mock.patch.object(json, "dumps", lambda *a, _d=json.dumps, **k: _d(*a, **{**k, "ensure_ascii": False})):
            self.assertEqual(self.ronda_entera()["resultado"], "NO FIRMA")

    def test_estado(self):
        self.empieza()
        self.assertIn("visita-1: pendiente", ronda.estado(self.proyecto))


class PruebaOrden(unittest.TestCase):
    ORDEN = Path(__file__).parent.parent / "la-charo"

    def lanza(self, *args, orden=None):
        r = subprocess.run([orden or self.ORDEN, *args], capture_output=True, text=True)
        return r.returncode, (r.stdout + r.stderr).strip()

    def test_por_el_enlace_y_desde_otra_carpeta(self):
        with tempfile.TemporaryDirectory() as d:
            enlace = Path(d) / "skill"
            enlace.symlink_to(self.ORDEN.parent)
            (Path(d) / ".charo").mkdir()
            codigo, texto = self.lanza("empezar", d, orden=enlace / "la-charo")
            self.assertEqual(codigo, 1)
            self.assertIn("No encuentro la ficha", texto)
            (Path(d) / ".charo" / "ficha.md").write_text(BUENA, encoding="utf-8")
            self.assertEqual(self.lanza("empezar", d), (0, "Empieza la ronda 1."))
            self.assertEqual(self.lanza("estado", d)[0], 0)
            self.assertEqual(self.lanza("perdonar", d, "C9"), (1, "No hay ninguna pega «C9»."))

    def test_donde_no_puede_funcionar_lo_dice(self):
        for cambio, dicho in (("sys.version_info = (3, 9, 0)", "Python 3.12"), ("sys.platform = 'win32'", "Windows")):
            r = subprocess.run([sys.executable, "-c", f"import sys, runpy; {cambio}; sys.argv = ['la-charo', 'estado', '.']; "
                                f"runpy.run_path({str(self.ORDEN)!r}, run_name='__main__')"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn(dicho, r.stdout + r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_produccion_con_permiso(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".charo").mkdir()
            (Path(d) / ".charo" / "ficha.md").write_text(BUENA.replace('"copia"', '"produccion"'), encoding="utf-8")
            self.assertEqual(self.lanza("empezar", d)[0], 1)
            self.assertEqual(self.lanza("empezar", d, "--autorizo-produccion")[0], 0)

    def test_si_la_paran_no_deja_a_claude_en_marcha(self):
        for senal in (signal.SIGTERM, signal.SIGHUP):
            with tempfile.TemporaryDirectory() as d:
                callada = type("Callada", (http.server.BaseHTTPRequestHandler,), {"log_message": lambda *a: None})
                web = http.server.HTTPServer(("127.0.0.1", 0), callada)
                threading.Thread(target=web.serve_forever, args=(0.02,), daemon=True).start()
                (Path(d) / ".charo").mkdir()
                (Path(d) / ".charo" / "ficha.md").write_text(BUENA.replace("8941", str(web.server_port)), encoding="utf-8")
                args = Path(d) / "args.json"
                entorno = {**os.environ, "HOME": d, "CHARO_FALSO": "eterno", "CHARO_FALSO_ARGS": str(args),
                           "CHARO_CLAUDE": str(Path(__file__).parent / "claude_falso.py")}
                subprocess.run([self.ORDEN, "empezar", d], env=entorno, capture_output=True)
                p = subprocess.Popen([self.ORDEN, "siguiente", d], env=entorno, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                hijo = Path(f"{args}.hijo")
                for _ in range(100):
                    if hijo.exists() and hijo.read_text():
                        break
                    time.sleep(0.05)
                pid = int(hijo.read_text())
                p.send_signal(senal)
                p.wait(20)
                time.sleep(0.2)
                self.assertFalse(vive(pid), senal)
                web.shutdown()
                web.server_close()

    def test_orden_mal_puesta(self):
        self.assertNotEqual(self.lanza("bailar")[0], 0)


if __name__ == "__main__":
    unittest.main()
