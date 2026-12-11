"""Lo que se le dice a cada uno: las instrucciones (personaje/*.md) y el mensaje de cada encargo."""

import json
from pathlib import Path

from charo.ficha import Ficha

PERSONAJE = Path(__file__).resolve().parent.parent / "personaje"
NOMBRES = {1: "Que yo de esto sé", 2: "Espera, que me llama mi hija", 3: "Pues ahora ya no lo quiero"}


def _texto(nombre: str) -> str:
    return (PERSONAJE / f"{nombre}.md").read_text(encoding="utf-8").strip()


def _acceso(f: Ficha) -> str:
    partes = [f"Dirección: {f.url}"]
    if f.usuario or f.clave:
        partes.append(f"Usuario: {f.usuario}\nContraseña: {f.clave}")
    if f.prohibido:
        partes.append("No se puede:\n" + "\n".join(f"- {p}" for p in f.prohibido))
    return "\n".join(partes)


def charo(n: int) -> str:
    return f"{_texto('charo')}\n\n{_texto(f'visita-{n}')}"


def mensaje_charo(f: Ficha) -> str:
    sabe = f"\nLo que tú sabes de esto: {f.que_sabe}" if f.que_sabe else ""
    encargos = "\n".join(f"- {e.id}: {e.texto}" for e in f.encargos)
    return (f"Te han hecho esto: {f.que_es}\nEs para: {f.para_quien}{sabe}\n\n{_acceso(f)}\n\n"
            f"A qué vienes:\n{encargos}")


def notario() -> str:
    return _texto("notario")


def mensaje_notario(f: Ficha, pegas: list[dict]) -> str:
    def como(p):
        return (f"Dónde: {p['donde']}{' (en el móvil)' if p.get('movil') else ''}\nPasos:\n"
                + "\n".join(f"  {n}. {paso}" for n, paso in enumerate(p["pasos"], 1))
                + f"\nQué pasaba: {p['pasa']}")

    fichas = "\n\n".join(
        f"{p['id']}. {p['titulo']}\n{como(p)}\nQué debería pasar: {p['deberia']}"
        + "".join(f"\n\n{p['id']}, de otra manera (si pasa de cualquiera de ellas, vuelve a pasar):\n{como(o)}"
                  for o in p.get("otras", [])) for p in pegas)
    return (f"El producto: {f.que_es}\nPara quién es: {f.para_quien}. "
            f"{'Esa persona sabe: ' + f.que_sabe if f.que_sabe else 'No hace falta que sepa nada.'}\n"
            f"{_acceso(f)}\n\nLas pegas:\n\n{fichas}")


def secretario() -> str:
    return _texto("secretario")


def mensaje_secretario(pegas: dict[str, dict], conocidas: list[dict]) -> str:
    def resumen(p):
        return {c: p[c] for c in ("titulo", "donde", "pasa", "pasos")}
    return ("Pegas de hoy:\n" + json.dumps({i: resumen(p) for i, p in pegas.items()}, ensure_ascii=False, indent=1)
            + "\n\nPegas conocidas:\n"
            + json.dumps({p["id"]: resumen(p) for p in conocidas}, ensure_ascii=False, indent=1))


def despedida() -> str:
    return f"{_texto('charo')}\n\n{_texto('despedida')}"


def mensaje_despedida(resultado: str, opiniones: list[str], graves: list[dict]) -> str:
    que = {"FIRMA": "Ya has firmado: das el visto bueno hoy, tal como está, aunque sea a regañadientes. No pongas "
                    "condiciones ni digas que firmarás más adelante.",
           "NO FIRMA": "No has firmado: así como está no das el visto bueno."}.get(
        resultado, "No has terminado la visita, así que ni has firmado ni has dejado de firmar.")
    return (f"{que}\nLo que dijiste en tus visitas:\n" + "\n".join(f"- {o}" for o in opiniones)
            + ("\nLo peor:\n" + "\n".join(f"- {g['titulo']}" for g in graves) if graves else ""))
