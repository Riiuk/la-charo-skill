import unittest

from charo.pegas import aplicar, confirmada, incorporar, nuevo_registro, perdonar, resultado


def apunte(mal="se_ha_roto", titulo="Falla"):
    return {"frase": "¡Vaya!", "titulo": titulo, "donde": "Inicio", "pasos": ["Pulsar"], "pasa": "Nada",
            "deberia": "Algo", "como_de_mal": mal, "encargo": "E1", "captura": "1.png", "marca": ""}


def dictamen(vuelve=True, cond=1, aviso=False):
    return {"vuelve_a_pasar": vuelve, "condicion": cond, "aviso_a_la_vista": aviso,
            "explicacion": "Lo he visto", "pistas": ["POST 500"]}


def grupo(*pegas, misma=""):
    return {"pegas": list(pegas), "misma_que": misma}


class PruebaConfirmada(unittest.TestCase):
    def test_casos(self):
        for caso, esperado in ((dictamen(True, 1, False), True), (dictamen(True, 2, True), True),
                               (dictamen(True, 3, False), True), (dictamen(True, 3, True), False),
                               (dictamen(True, 0, False), False), (dictamen(False, 1, False), False)):
            self.assertIs(confirmada(caso), esperado, caso)


class PruebaRegistro(unittest.TestCase):
    def setUp(self):
        self.r = nuevo_registro()

    def pon(self, *apuntes, ronda=1):
        pegas = {f"v1-{n}": a for n, a in enumerate(apuntes, 1)}
        return incorporar(self.r, [grupo(i) for i in pegas], pegas, ronda)

    def pega(self, id):
        return next(p for p in self.r["pegas"] if p["id"] == id)

    # incorporar
    def test_numera_y_dice_cuales_van_al_notario(self):
        self.assertEqual(self.pon(apunte(), apunte("me_molesta")), ["C1"])
        self.assertIs(self.pega("C1")["grave"], None)
        self.assertIs(self.pega("C2")["grave"], False)
        self.assertEqual(self.pon(apunte(), ronda=2), ["C3"])

    def test_un_grupo_es_una_sola_pega_con_los_textos_de_la_seria(self):
        pegas = {"v1-1": apunte("me_molesta", "La molesta"), "v2-1": apunte("no_he_podido", "La seria")}
        self.assertEqual(incorporar(self.r, [grupo("v1-1", "v2-1")], pegas, 1), ["C1"])
        self.assertEqual([p["titulo"] for p in self.r["pegas"]], ["La seria"])

    def test_misma_que_una_arreglada_la_reabre(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(), 1)
        aplicar(self.r, "C1", dictamen(False), 2)
        self.assertEqual(self.pega("C1")["estado"], "arreglada")
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte()}, 3), ["C1"])
        self.assertEqual((len(self.r["pegas"]), self.pega("C1")["estado"], self.pega("C1")["grave"]),
                         (1, "pendiente", None))

    def test_misma_que_una_perdonada_sigue_perdonada(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(), 1)
        perdonar(self.r, "C1")
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte()}, 2), [])
        self.assertEqual(self.pega("C1")["estado"], "perdonada")

    def test_misma_que_una_grave_ya_confirmada_no_vuelve_al_notario(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(), 1)
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte()}, 2), [])
        self.assertIs(self.pega("C1")["grave"], True)

    def test_misma_que_lleva_las_pruebas_de_hoy(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(), 1)
        aplicar(self.r, "C1", dictamen(False), 2)           # con espacios ya va…
        hoy = {**apunte(titulo="Con guiones no va"), "pasos": ["Poner 612-345-678"], "captura": "2.png"}
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": hoy}, 2), ["C1"])
        p = self.pega("C1")
        self.assertEqual((p["titulo"], p["pasos"], p["captura"], p["evidencia"]),
                         ("Con guiones no va", ["Poner 612-345-678"], "2.png", 2))
        aplicar(self.r, "C1", dictamen(False), 2)           # lo ha visto hoy: no puede darse por arreglada
        self.assertEqual((p["estado"], p["grave"], p["nota"]), ("pendiente", False, "no se ha podido repetir"))

    def test_una_queja_conocida_que_vuelve_seria_va_al_notario_con_lo_de_hoy(self):
        self.pon(apunte("me_molesta", "Es feo"))
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte(titulo="No va")}, 2), ["C1"])
        self.assertEqual((self.pega("C1")["titulo"], self.pega("C1")["grave"]), ("No va", None))

    def test_las_demas_serias_del_grupo_tambien_llegan_al_notario(self):
        otra = {**apunte(), "pasos": ["De otra manera"], "movil": True}
        incorporar(self.r, [grupo("v1-1", "v2-1", "v2-2")],
                   {"v1-1": apunte(), "v2-1": otra, "v2-2": apunte("me_molesta")}, 1)
        self.assertEqual(self.pega("C1")["otras"],
                         [{"donde": "Inicio", "pasos": ["De otra manera"], "pasa": "Nada", "movil": True}])

    def test_dos_grupos_de_la_misma_son_uno(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(False), 2)
        grupos = [grupo("v1-1", misma="C1"), grupo("v1-2", misma="C1")]
        self.assertEqual(incorporar(self.r, grupos, {"v1-1": apunte(), "v1-2": apunte()}, 2), ["C1"])
        self.assertEqual(len(self.pega("C1")["otras"]), 1)

    def test_arreglada_que_vuelve_como_molestia_es_una_queja(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(), 1)
        aplicar(self.r, "C1", dictamen(False), 2)
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte("me_molesta")}, 2), [])
        self.assertEqual((self.pega("C1")["estado"], self.pega("C1")["grave"]), ("pendiente", False))
        self.assertEqual(resultado(self.r, []), "FIRMA")

    def test_una_queja_perdonada_que_vuelve_seria_se_reabre(self):
        self.pon(apunte("me_molesta"))
        perdonar(self.r, "C1")
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte("me_molesta")}, 2), [])
        self.assertEqual(incorporar(self.r, [grupo("v1-1", misma="C1")], {"v1-1": apunte()}, 2), ["C1"])

    # aplicar
    def test_confirmada_es_grave(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(cond=2), 1)
        p = self.pega("C1")
        self.assertEqual((p["grave"], p["condicion"], p["estado"], p["pistas"]), (True, 2, "pendiente", ["POST 500"]))

    def test_nueva_que_no_se_repite(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(False), 1)
        p = self.pega("C1")
        self.assertEqual((p["grave"], p["estado"], p["nota"]), (False, "pendiente", "no se ha podido repetir"))

    def test_nueva_con_el_aviso_a_la_vista(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(cond=3, aviso=True), 1)
        p = self.pega("C1")
        self.assertEqual((p["grave"], p["estado"], p["nota"]), (False, "pendiente", "el aviso estaba a la vista"))

    def test_nueva_que_no_cumple_ninguna_condicion(self):
        self.pon(apunte())
        aplicar(self.r, "C1", dictamen(cond=0), 1)
        self.assertEqual(self.pega("C1")["nota"], "molesta, pero no impide usarlo")

    def test_de_otra_ronda_que_ya_no_pasa_esta_arreglada(self):
        self.pon(apunte(), apunte("me_molesta"))
        aplicar(self.r, "C1", dictamen(), 1)
        for id in ("C1", "C2"):
            aplicar(self.r, id, dictamen(False), 2)
            self.assertEqual((self.pega(id)["estado"], self.pega(id)["arreglada_en"]), ("arreglada", 2))

    def test_una_queja_que_vuelve_sigue_siendo_queja(self):
        self.pon(apunte("me_molesta"))
        aplicar(self.r, "C1", dictamen(cond=1), 2)
        self.assertEqual((self.pega("C1")["grave"], self.pega("C1")["estado"]), (False, "pendiente"))

    def test_pega_que_no_existe(self):
        with self.assertRaises(ValueError):
            perdonar(self.r, "C9")

    # resultado
    def test_resultado(self):
        self.assertEqual(resultado(self.r, []), "FIRMA")
        self.assertEqual(resultado(self.r, ["E1"]), "VISITA INCOMPLETA")
        self.pon(apunte("me_molesta"))
        self.assertEqual(resultado(self.r, []), "FIRMA")
        self.pon(apunte())
        self.assertEqual(resultado(self.r, []), "VISITA INCOMPLETA")      # C2 sin dictamen
        aplicar(self.r, "C2", dictamen(), 1)
        self.assertEqual(resultado(self.r, []), "NO FIRMA")
        self.assertEqual(resultado(self.r, ["E1"]), "NO FIRMA")
        perdonar(self.r, "C2")
        self.assertEqual(resultado(self.r, []), "FIRMA")


if __name__ == "__main__":
    unittest.main()
