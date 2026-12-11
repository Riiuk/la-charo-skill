import json
import tempfile
import unittest
from pathlib import Path

from charo import uso


class PruebaUso(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "uso.json"

    def guarda(self, **cambios):
        self.ruta.write_text(json.dumps({"ts": 1000, "limites": {
            "five_hour": {"used_percentage": 34, "resets_at": 1797000600},
            "seven_day": {"used_percentage": 53, "resets_at": 1797462000}}} | cambios))

    def lee(self, ahora=1010):
        return uso.leer(self.ruta, ahora=ahora)

    def test_lee(self):
        self.guarda()
        u = self.lee()
        self.assertEqual((u.sesion, u.semana, u.reinicia, u.cuando), (34, 53, 1797000600, 1000))
        self.assertEqual(u.maximo, 53)

    def test_sin_dato_semanal(self):
        self.guarda(limites={"five_hour": {"used_percentage": 34, "resets_at": 1}})
        self.assertEqual(self.lee().maximo, 34)

    def test_viejo_roto_o_sin_archivo(self):
        self.assertIsNone(self.lee())
        self.guarda()
        self.assertIsNotNone(self.lee(ahora=1000 + 15 * 60))
        self.assertIsNone(self.lee(ahora=1000 + 16 * 60))
        for malo in ("{", "[]", '{"ts": 1000}', '{"ts": 1000, "limites": {"five_hour": null}}'):
            self.ruta.write_text(malo)
            self.assertIsNone(self.lee(), malo)


if __name__ == "__main__":
    unittest.main()
