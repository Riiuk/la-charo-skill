"""El registro de pegas de un producto, que se conserva entre rondas, y el resultado."""

from charo.libreta import SERIAS

MAX_QUEJAS = 10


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


def incorporar(registro: dict, grupos: list[dict], pegas: dict[str, dict], ronda: int) -> list[str]:
    """Mete en el registro lo encontrado en las visitas. Devuelve las que van al notario."""
    al_notario = []
    for grupo in grupos:
        apuntes = [pegas[i] for i in grupo["pegas"]]
        serias = [a for a in apuntes if a["como_de_mal"] in SERIAS]
        if grupo["misma_que"]:
            pega = buscar(registro, grupo["misma_que"])
            if pega["estado"] == "perdonada" or (pega["estado"] == "pendiente" and pega["grave"]):
                continue
            pega["estado"] = "pendiente"
        else:
            registro["ultima"] += 1
            pega = {**(serias or apuntes)[0], "id": f"C{registro['ultima']}", "ronda": ronda,
                    "candidata": False, "grave": False, "condicion": 0, "estado": "pendiente",
                    "nota": "", "pistas": []}
            registro["pegas"].append(pega)
        if serias:
            pega["candidata"], pega["grave"] = True, None
            al_notario.append(pega["id"])
    return al_notario


def aplicar(registro: dict, id: str, dictamen: dict, ronda: int) -> None:
    pega = buscar(registro, id)
    pega["explicacion"], pega["pistas"] = dictamen["explicacion"], dictamen["pistas"]
    if not dictamen["vuelve_a_pasar"] and pega["ronda"] < ronda:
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
