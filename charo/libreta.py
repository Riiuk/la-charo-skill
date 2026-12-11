"""La libreta: conector MCP donde Charo, el notario y el secretario apuntan lo que ven.

Es un archivo suelto, sin importar nada de charo/, porque lo arranca Claude por su cuenta.
Cada apunte se guarda al momento: si la visita se corta, no se pierde.
"""

import argparse
import json
import re
import sys
from pathlib import Path

MARCA = re.compile(r"\s*\d+(\.\d+)?\s*(,\s*\d+(\.\d+)?\s*){3}")
SERIAS = ("no_he_podido", "se_ha_roto", "no_me_he_enterado")
TIPOS = {"string": str, "boolean": bool, "integer": int, "array": list, "object": dict}


def texto(descripcion):
    return {"type": "string", "description": descripcion}


def lista(descripcion, de=None):
    return {"type": "array", "description": descripcion, "items": de or {"type": "string"}}


def opcion(descripcion):
    return {"type": "boolean", "description": descripcion}


HERRAMIENTAS = {
    "charo": {
        "apuntar_pega": ("Apunta algo que te ha ido mal o te ha molestado, en cuanto te pase.", {
            "frase": texto("Lo que dices tú, con tus palabras. Una o dos frases."),
            "titulo": texto("Qué falla, en una línea, en español normal y sin bromas."),
            "donde": texto("En qué pantalla o sitio ha pasado."),
            "pasos": lista("Qué has hecho, paso a paso, para que otro pueda repetirlo."),
            "pasa": texto("Qué ha pasado, sin bromas."),
            "deberia": texto("Qué tendría que haber pasado, sin bromas."),
            "como_de_mal": {
                "type": "string", "enum": [*SERIAS, "me_molesta"],
                "description": "no_he_podido: no consigues lo que querías. se_ha_roto: algo se rompe, se "
                               "repite o se pierde. no_me_he_enterado: creías que estaba hecho y no, o al "
                               "revés. me_molesta: todo lo demás."},
            "encargo": texto("El encargo que estabas haciendo (E1, E2…), o vacío."),
            "captura": texto("El archivo de la captura donde se ve, por ejemplo capturas/1.png."),
            "marca": texto("Los cuatro números de box (x,y,ancho,alto) que da browser_snapshot para lo que "
                           "falla, si sale en la captura. Si no lo sabes seguro, vacío."),
        }),
        "marcar_encargo": ("Di si has conseguido hacer un encargo. Hay que marcarlos todos.", {
            "encargo": texto("E1, E2…"),
            "hecho": opcion("Si lo has conseguido."),
            "comentario": texto("Una frase corta tuya."),
        }),
        "despedirse": ("Cuando hayas terminado del todo. Antes hay que marcar todos los encargos.", {
            "opinion": texto("Qué te ha parecido, con tus palabras. Una o dos frases."),
            "me_ha_gustado": lista("Lo que te ha gustado, con tus palabras. Vacía si nada."),
        }),
    },
    "notario": {
        "dictaminar": ("Da tu dictamen sobre una pega, después de repetirla.", {
            "pega": texto("C1, C2…"),
            "comprobado": opcion("Si lo has podido comprobar. Falso si el producto no responde o no has llegado a "
                                 "ver lo que había que ver."),
            "vuelve_a_pasar": opcion("Si al repetir los pasos ha vuelto a pasar."),
            "condicion": {"type": "integer", "minimum": 0, "maximum": 3,
                          "description": "La condición que cumple: 1, 2 o 3. 0 si ninguna."},
            "aviso_a_la_vista": opcion("Si el producto lo avisó a la vista, en ese momento y con "
                                       "palabras normales."),
            "explicacion": texto("Qué has visto, en una o dos frases."),
            "pistas": lista("Lo que digan la consola y la red que ayude a arreglarlo."),
            "captura": texto("El archivo de tu captura, o vacío."),
        }),
    },
    "secretario": {
        "juntar": ("Agrupa las pegas repetidas. Todas tienen que salir una vez y solo una.", {
            "grupos": lista("Los grupos, del más útil al menos útil.", {
                "type": "object",
                "properties": {
                    "pegas": lista("Las pegas que son el mismo fallo."),
                    "misma_que": texto("La pega conocida que es el mismo fallo (C1…), o vacío."),
                },
                "required": ["pegas", "misma_que"],
            }),
        }),
    },
}


class Rechazo(Exception):
    pass


class Libreta:
    def __init__(self, modo, salida, carpeta, ids, conocidas):
        self.herramientas = HERRAMIENTAS[modo]
        self.salida = Path(salida)
        self.carpeta = Path(carpeta).resolve()
        self.ids = ids
        self.conocidas = conocidas
        self.apuntes = []

    def listar(self):
        return [{"name": nombre, "description": que,
                 "inputSchema": {"type": "object", "properties": campos, "required": list(campos)}}
                for nombre, (que, campos) in self.herramientas.items()]

    def apuntar(self, nombre, datos):
        if nombre not in self.herramientas:
            raise Rechazo(f"No existe «{nombre}».")
        campos = self.herramientas[nombre][1]
        datos = datos if isinstance(datos, dict) else {}
        self._comprobar(campos, datos)
        respuesta = getattr(self, nombre)(datos) or "Apuntado."
        apunte = {"tipo": nombre, **{c: datos[c] for c in campos}}
        with self.salida.open("a", encoding="utf-8") as f:
            f.write(json.dumps(apunte, ensure_ascii=False) + "\n")
        self.apuntes.append(apunte)
        return respuesta

    def _comprobar(self, campos, datos):
        for campo, forma in campos.items():
            if campo not in datos:
                raise Rechazo(f"Falta «{campo}».")
            valor = datos[campo]
            bien = isinstance(valor, TIPOS[forma["type"]])
            if forma["type"] == "integer":
                bien = bien and not isinstance(valor, bool) and forma["minimum"] <= valor <= forma["maximum"]
            if bien and forma["type"] == "array":
                bien = all(isinstance(x, TIPOS[forma["items"]["type"]]) for x in valor)
            if bien and "enum" in forma:
                bien = valor in forma["enum"]
            if not bien:
                raise Rechazo(f"«{campo}» no vale. {forma['description']}")

    def _encargo(self, encargo):
        if encargo not in self.ids:
            raise Rechazo(f"No hay ningún encargo «{encargo}». Los hay: {', '.join(self.ids)}.")

    def apuntar_pega(self, d):
        if not d["pasos"]:
            raise Rechazo("Faltan los pasos: di qué has hecho para que pase.")
        captura = (self.carpeta / d["captura"]).resolve()
        if not (captura.is_file() and captura.is_relative_to(self.carpeta)):
            raise Rechazo("No encuentro esa captura en tu carpeta. Haz la captura y di cómo se llama el archivo.")
        marca = d["marca"].strip()
        if marca and not (MARCA.fullmatch(marca) and all(float(n) > 0 for n in marca.split(",")[2:])):
            raise Rechazo("La marca son cuatro números separados por comas, o nada.")
        if d["encargo"]:
            self._encargo(d["encargo"])

    def marcar_encargo(self, d):
        self._encargo(d["encargo"])
        seria = any(a["tipo"] == "apuntar_pega" and a["encargo"] == d["encargo"] and a["como_de_mal"] in SERIAS
                    for a in self.apuntes)
        if not d["hecho"] and not seria:
            raise Rechazo("Antes apunta con apuntar_pega qué te ha impedido hacerlo, en ese encargo.")

    def despedirse(self, d):
        marcados = {a["encargo"] for a in self.apuntes if a["tipo"] == "marcar_encargo"}
        faltan = [e for e in self.ids if e not in marcados]
        if faltan:
            raise Rechazo(f"Te quedan encargos por marcar: {', '.join(faltan)}. Inténtalos primero.")

    def dictaminar(self, d):
        if d["pega"] not in self.ids:
            raise Rechazo(f"«{d['pega']}» no te toca. Te tocan: {', '.join(self.ids)}.")

    def juntar(self, d):
        vistas = []
        for grupo in d["grupos"]:
            pegas, misma = grupo.get("pegas"), grupo.get("misma_que")
            if not isinstance(pegas, list) or not pegas:
                raise Rechazo("Cada grupo lleva en «pegas» al menos una.")
            if not isinstance(misma, str):
                raise Rechazo("Cada grupo lleva «misma_que», vacío si no es ninguna conocida.")
            if misma and misma not in self.conocidas:
                raise Rechazo(f"No hay ninguna pega conocida «{misma}».")
            vistas += pegas
        repetidas = sorted({str(p) for p in vistas if vistas.count(p) > 1})
        faltan = [i for i in self.ids if i not in vistas]
        sobran = [str(p) for p in vistas if p not in self.ids]
        for problema, cuales in (("Repetidas", repetidas), ("Faltan", faltan), ("No existen", sobran)):
            if cuales:
                raise Rechazo(f"{problema}: {', '.join(cuales)}.")


def responder(libreta, mensaje):
    metodo, params = mensaje.get("method"), mensaje.get("params") or {}
    if metodo == "initialize":
        return {"result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "libreta", "version": "1.0"}}}
    if metodo == "ping":
        return {"result": {}}
    if metodo == "tools/list":
        return {"result": {"tools": libreta.listar()}}
    if metodo == "tools/call":
        try:
            dicho, mal = libreta.apuntar(params.get("name"), params.get("arguments")), False
        except Rechazo as e:
            dicho, mal = str(e), True
        except Exception:                # que un texto imposible no deje a Charo sin libreta
            dicho, mal = "Eso no se puede apuntar así. Escríbelo de otra manera.", True
        return {"result": {"content": [{"type": "text", "text": dicho}], "isError": mal}}
    return {"error": {"code": -32601, "message": f"No conozco «{metodo}»."}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modo", choices=HERRAMIENTAS, required=True)
    p.add_argument("--salida", required=True)
    p.add_argument("--carpeta", required=True)
    p.add_argument("--ids", default="")
    p.add_argument("--conocidas", default="")
    a = p.parse_args()
    partir = lambda s: [x for x in s.split(",") if x]
    libreta = Libreta(a.modo, a.salida, a.carpeta, partir(a.ids), partir(a.conocidas))
    for linea in sys.stdin:
        try:
            mensaje = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(mensaje, dict) or "id" not in mensaje:
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": mensaje["id"], **responder(libreta, mensaje)}), flush=True)


if __name__ == "__main__":
    main()
