"""El registro de pegas de un producto, que se conserva entre rondas, y el resultado."""

from charo.libreta import SERIAS

MAX_QUEJAS = 10
PRUEBAS = ("frase", "titulo", "donde", "pasos", "pasa", "deberia", "como_de_mal", "encargo", "captura", "marca", "movil")


def nuevo_registro() -> dict:
    return {"ultima": 0, "pegas": []}


def buscar(registro: dict, id: str) -> dict:
    for pega in registro["pegas"]:
        if pega["id"] == id:
            return pega
    raise ValueError(f"No hay ninguna pega «{id}».")


def confirmada(dictamen: dict) -> bool:
    if not dictamen["vuelve_a_pasar"] or dictamen["condicion"] not in (1, 2, 3):
        return False
    return not (dictamen["condicion"] == 3 and dictamen["aviso_a_la_vista"])


def _unir(grupos: list[dict]) -> list[dict]:
    """Los grupos que son la misma pega conocida, en uno."""
    unidos, conocidos = [], {}
    for g in grupos:
        if g["misma_que"] in conocidos:
            conocidos[g["misma_que"]]["pegas"] += g["pegas"]
            continue
        unidos.append({"pegas": list(g["pegas"]), "misma_que": g["misma_que"]})
        if g["misma_que"]:
            conocidos[g["misma_que"]] = unidos[-1]
    return unidos


def incorporar(registro: dict, grupos: list[dict], pegas: dict[str, dict], ronda: int) -> list[str]:
    """Mete en el registro lo encontrado en las visitas. Devuelve las que van al notario.

    Lo que vale es lo que ha visto Charo hoy: si una pega conocida vuelve, sus pasos y su captura
    son los de hoy, o el notario repetiría los de antes y daría por arreglado lo que no lo está.
    """
    al_notario = []
    for grupo in _unir(grupos):
        apuntes = [pegas[i] for i in grupo["pegas"]]
        serias = [a for a in apuntes if a["como_de_mal"] in SERIAS]
        if grupo["misma_que"]:
            pega = buscar(registro, grupo["misma_que"])
            pendiente = pega["estado"] == "pendiente"
            if (pendiente and (pega["grave"] or not serias)) or (
                    pega["estado"] == "perdonada" and (pega["grave"] or not serias)):
                pega["vista"] = ronda
                continue
        else:
            registro["ultima"] += 1
            pega = {"id": f"C{registro['ultima']}", "ronda": ronda}
            registro["pegas"].append(pega)
        principal = (serias or apuntes)[0]
        pega.update({c: principal[c] for c in PRUEBAS if c in principal}, vista=ronda, evidencia=ronda,
                    otras=[{c: a[c] for c in ("donde", "pasos", "pasa", "movil") if c in a} for a in serias[1:]],
                    candidata=bool(serias), grave=None if serias else False, condicion=0, estado="pendiente",
                    nota="", pistas=[])
        if serias:
            al_notario.append(pega["id"])
    return al_notario


def aplicar(registro: dict, id: str, dictamen: dict, ronda: int) -> None:
    pega = buscar(registro, id)
    pega["explicacion"], pega["pistas"] = dictamen["explicacion"], dictamen["pistas"]
    if not dictamen["vuelve_a_pasar"] and pega["vista"] < ronda:
        pega["estado"], pega["arreglada_en"] = "arreglada", ronda
        return
    pega["grave"] = pega["candidata"] and confirmada(dictamen)
    if pega["grave"]:
        pega["condicion"], pega["nota"] = dictamen["condicion"], ""
    elif pega["candidata"]:
        pega["nota"] = ("no se ha podido repetir" if not dictamen["vuelve_a_pasar"]
                        else "el aviso estaba a la vista" if dictamen["condicion"] == 3
                        else "molesta, pero no impide usarlo")


def perdonar(registro: dict, id: str) -> None:
    buscar(registro, id)["estado"] = "perdonada"


def resultado(registro: dict, falto: list[str]) -> str:
    pendientes = [p for p in registro["pegas"] if p["estado"] == "pendiente"]
    if any(p["grave"] for p in pendientes):
        return "NO FIRMA"
    if falto or any(p["grave"] is None for p in pendientes):
        return "VISITA INCOMPLETA"
    return "FIRMA"
