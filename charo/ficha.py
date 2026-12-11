"""La ficha de un producto: qué es, para quién y a qué viene Charo."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

TEXTOS = ("producto", "version", "que_es", "para_quien", "que_sabe", "url", "donde",
          "datos", "usuario", "clave", "restablecer")
OBLIGATORIOS = ("producto", "version", "que_es", "para_quien", "url", "donde", "encargos")
SITIOS = ("copia", "sin datos", "produccion")


@dataclass(frozen=True)
class Encargo:
    id: str
    texto: str


@dataclass(frozen=True)
class Ficha:
    producto: str
    version: str
    que_es: str
    para_quien: str
    que_sabe: str
    url: str
    donde: str
    datos: str
    usuario: str
    clave: str
    encargos: tuple[Encargo, ...]
    dominios: tuple[str, ...]
    prohibido: tuple[str, ...]
    restablecer: str


class FichaMala(Exception):
    def __init__(self, fallos: list[str]):
        super().__init__("\n".join(fallos))
        self.fallos = fallos


def _es_lista_de_textos(valor) -> bool:
    return isinstance(valor, list) and all(isinstance(x, str) for x in valor)


def _abrir(ruta: Path) -> dict:
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError:
        raise FichaMala([f"No encuentro la ficha en {ruta}."]) from None
    partes = texto.split("\n+++", 1)
    if not texto.startswith("+++\n") or len(partes) < 2:
        raise FichaMala(["Los datos de la ficha van entre dos líneas con +++."])
    try:
        return tomllib.loads(partes[0].removeprefix("+++\n"))
    except tomllib.TOMLDecodeError as e:
        raise FichaMala([f"Los datos de la ficha están mal escritos: {e}"]) from None


def leer(ruta: Path) -> Ficha:
    datos = _abrir(Path(ruta))
    fallos = [f"Falta «{c}»." for c in OBLIGATORIOS if c not in datos]
    fallos += [f"«{c}» tiene que ser un texto." for c in TEXTOS
               if c in datos and not isinstance(datos[c], str)]
    fallos += [f"«{c}» tiene que ser una lista de textos." for c in ("tambien", "prohibido")
               if not _es_lista_de_textos(datos.get(c, []))]
    encargos = datos.get("encargos", [])
    if not (isinstance(encargos, list) and all(
            isinstance(e, dict) and isinstance(e.get("texto"), str) and e["texto"].strip()
            for e in encargos)):
        fallos.append("Cada encargo lleva su «texto».")
    if fallos:
        raise FichaMala(fallos)

    if datos.get("terminado") is not True:
        fallos.append("El producto no está terminado.")
    if not 3 <= len(encargos) <= 6:
        fallos.append("Hacen falta de tres a seis encargos.")
    direccion = urlsplit(datos["url"])
    if direccion.scheme not in ("http", "https") or not direccion.hostname:
        fallos.append("La dirección tiene que empezar por http:// o https://.")
    if datos["donde"] not in SITIOS:
        fallos.append("«donde» tiene que ser copia, sin datos o produccion.")
    if datos["donde"] == "copia" and not datos.get("datos", "").strip():
        fallos.append("Falta decir dónde está la copia de los datos.")
    if datos["donde"] == "produccion" and datos.get("restablecer", "").strip():
        fallos.append("En producción no se puede restablecer nada.")
    if fallos:
        raise FichaMala(fallos)

    return Ficha(
        **{c: datos.get(c, "") for c in TEXTOS},
        encargos=tuple(Encargo(f"E{n}", e["texto"].strip()) for n, e in enumerate(encargos, 1)),
        dominios=(direccion.hostname, *datos.get("tambien", [])),
        prohibido=tuple(datos.get("prohibido", [])),
    )
