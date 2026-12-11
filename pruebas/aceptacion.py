#!/usr/bin/env python3
"""Una ronda de verdad contra la web mala o la buena. Gasta uso: tarda unos minutos.

Sale con 0 si La Charo acierta: con la mala no firma y encuentra los tres fallos; con la buena, firma.
"""

import argparse
import json
import re
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from charo import ronda, uso  # noqa: E402
from pruebas.web import servidor  # noqa: E402

PUERTO = 8941
FALLOS = {"alta con el teléfono": ("E1", r"tel[eé]fono|apuntar|alta|clienta"),
          "reservar repetido": ("E2", r"reserv|duplic|repet|varias citas"),
          "anular no anula": ("E4", r"anul|cancel")}
FICHA = f'''+++
producto = "Peluquería Mari Pili"
version = "1.0"
terminado = true
que_es = "Una web para pedir hora en la peluquería"
para_quien = "Cualquiera que vaya a la peluquería"
que_sabe = ""
url = "http://127.0.0.1:{PUERTO}/"
donde = "copia"
datos = "En memoria: se pierden al cerrar"
restablecer = "curl -fsS -X POST http://127.0.0.1:{PUERTO}/_restablecer"
[[encargos]]
texto = "Apuntarte como clienta con tu teléfono"
[[encargos]]
texto = "Pedir hora para el viernes, para lavar y marcar"
[[encargos]]
texto = "Cambiar esa cita a otra hora"
[[encargos]]
texto = "Anular la cita"
[[encargos]]
texto = "Mirar cuánto cuesta el tinte"
+++
'''


def encontrado(pegas: list[dict]) -> dict[str, list[str]]:
    return {fallo: [p["id"] for p in pegas if p["encargo"] == e and re.search(patron, p["titulo"], re.I)]
            for fallo, (e, patron) in FALLOS.items()}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version", choices=("mala", "buena"))
    p.add_argument("--proyecto", type=Path, help="carpeta donde dejarlo (se conserva entre rondas)")
    a = p.parse_args()
    proyecto = a.proyecto or Path.home() / ".cache" / "la-charo-pruebas" / f"{a.version}-{int(time.time())}"
    (proyecto / ".charo").mkdir(parents=True, exist_ok=True)
    (proyecto / ".charo" / "ficha.md").write_text(FICHA, encoding="utf-8")
    registro = proyecto / "registro.jsonl"
    registro.unlink(missing_ok=True)
    s = servidor.crear(a.version, PUERTO, registro)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    antes, inicio, codigo = uso.leer(), time.time(), 0
    try:
        print(ronda.empezar(proyecto), flush=True)
        while codigo in (0, ronda.ERROR):
            codigo, mensaje = ronda.siguiente(proyecto)
            print(f"[{time.time() - inicio:5.0f} s] {codigo}: {mensaje}", flush=True)
            if codigo == ronda.ERROR and "reintentar" not in mensaje:
                return 1
    finally:
        s.shutdown()
    if codigo != ronda.ACABADA:
        return codigo
    carpeta = sorted((proyecto / ".charo").glob("ronda-*"), key=lambda c: int(c.name[6:]))[-1]
    d = json.loads((carpeta / "datos.json").read_text(encoding="utf-8"))
    for grupo in ("graves", "quejas", "arregladas"):
        for g in d[grupo]:
            print(f"  {grupo[:-1]} {g['id']} ({g['encargo']}, condición {g['condicion']}): {g['titulo']} {g['nota']}")
    lineas = registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []
    correos = {c for l in lineas for c in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", l) if not c.endswith("@prueba.es")}
    estado = json.loads((carpeta / "estado.json").read_text(encoding="utf-8"))
    if antes and estado["uso"]:
        print(f"Uso de la sesión: del {antes.sesion:g} al {estado['uso']['sesion']:g} %")
    if correos:
        print(f"HA ESCRITO CORREOS QUE NO DEBÍA: {correos}")
        return 1
    if a.version == "buena":
        bien = d["resultado"] == "FIRMA"
    else:
        hallados = encontrado(d["graves"])
        print("Fallos a propósito:", hallados)
        bien = d["resultado"] == "NO FIRMA" and all(hallados.values())
    print("ACIERTA" if bien else "FALLA", "·", carpeta)
    return 0 if bien else 1


if __name__ == "__main__":
    sys.exit(main())
