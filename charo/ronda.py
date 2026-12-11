"""Una ronda de La Charo, paso a paso. Cada llamada a siguiente() hace un paso y guarda."""

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from charo import guion, informe, pegas, uso
from charo.encierro import Encierro, Fin, encerrar, faltan, preguntar
from charo.ficha import Ficha, FichaMala, leer

SIGUE, ACABADA, APP_CAIDA, PAUSA, ERROR = 0, 10, 3, 75, 1
ESPERA = 60                 # segundos que se le dan al producto para arrancar
TOPE_RESTABLECER = 600
CACHE = Path.home() / ".cache" / "la-charo"


class Alto(Exception):
    def __init__(self, mensaje: str, codigo: int = ERROR):
        super().__init__(mensaje)
        self.codigo = codigo


def responde(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=15).close()
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False
    return True


def _guardar(ruta: Path, datos) -> None:
    temporal = ruta.with_name(ruta.name + ".nuevo")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporal, ruta)


def _apuntes(ruta: Path) -> list[dict]:
    if not ruta.exists():
        return []
    apuntes = []
    for linea in ruta.read_text(encoding="utf-8").split("\n"):
        try:
            apuntes.append(json.loads(linea))
        except ValueError:              # la última, si se mató a medias
            pass
    return apuntes


class Ronda:
    def __init__(self, proyecto: Path, numero: int):
        self.proyecto, self.numero = proyecto, numero
        self.charo = proyecto / ".charo"
        self.carpeta = self.charo / f"ronda-{numero}"
        self.capturas = self.carpeta / "capturas"
        self.notas = self.carpeta / "apuntes"
        ruta = self.charo / "pegas.json"
        self.registro = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else pegas.nuevo_registro()
        ruta = self.carpeta / "estado.json"
        self.estado = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {"pasos": [], "uso": None}

    @property
    def pasos(self) -> list[dict]:
        return self.estado["pasos"]

    @property
    def pendiente(self) -> dict | None:
        return next((p for p in self.pasos if p["estado"] == "pendiente"), None)

    def guardar(self) -> None:
        _guardar(self.charo / "pegas.json", self.registro)
        _guardar(self.carpeta / "estado.json", self.estado)

    def pegas_pendientes(self) -> list[dict]:
        return [p for p in self.registro["pegas"] if p["estado"] == "pendiente"]


def _paso(id: str) -> dict:
    return {"id": id, "estado": "pendiente", "detalle": "", "intentos": 0}


def _numeros(proyecto: Path) -> list[int]:
    return sorted(int(c.name[6:]) for c in (proyecto / ".charo").glob("ronda-*") if c.name[6:].isdigit())


def _ultima(proyecto: Path) -> Ronda:
    numeros = _numeros(proyecto)
    if not numeros:
        raise Alto("No hay ninguna ronda empezada.")
    return Ronda(proyecto, numeros[-1])


def _ficha(proyecto: Path) -> Ficha:
    try:
        return leer(proyecto / ".charo" / "ficha.md")
    except FichaMala as e:
        raise Alto("La ficha no vale:\n" + "\n".join(f"- {f}" for f in e.fallos)) from None


# ── empezar ──────────────────────────────────────────────────────────────────

def empezar(proyecto: Path, autoriza_produccion: bool = False) -> str:
    proyecto = Path(proyecto).resolve()
    ficha = _ficha(proyecto)
    if ficha.donde == "produccion" and not autoriza_produccion:
        raise Alto("Esto está en producción: el usuario tiene que autorizarlo en cada ronda.")
    if ausentes := faltan():
        raise Alto(f"Falta instalar: {', '.join(ausentes)}.")
    numeros = _numeros(proyecto)
    if numeros and Ronda(proyecto, numeros[-1]).pendiente:
        raise Alto(f"La ronda {numeros[-1]} está a medias: hay que acabarla antes.")
    _ignorar(proyecto)
    ronda = Ronda(proyecto, (numeros or [0])[-1] + 1)
    for carpeta in (ronda.capturas, ronda.notas):
        carpeta.mkdir(parents=True, exist_ok=True)
    repaso = ["repaso"] if ronda.pegas_pendientes() else []
    ronda.estado["autorizada"] = autoriza_produccion
    ronda.estado["pasos"] = [_paso(p) for p in (*repaso, "visita-1", "visita-2", "visita-3", "juntar", "informe")]
    ronda.guardar()
    return f"Empieza la ronda {ronda.numero}."


def _ignorar(proyecto: Path) -> None:
    if not (proyecto / ".git").exists():
        return
    ruta = proyecto / ".gitignore"
    texto = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
    if ".charo/" not in texto.splitlines():
        salto = "\n" if texto and not texto.endswith("\n") else ""
        ruta.write_text(f"{texto}{salto}.charo/\n", encoding="utf-8")


# ── siguiente ────────────────────────────────────────────────────────────────

@contextmanager
def _cerrojo(proyecto: Path):
    with (proyecto / ".charo" / "cerrojo").open("w") as cerrojo:
        try:
            fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Alto("Ya hay un paso en marcha.") from None
        yield


def siguiente(proyecto: Path) -> tuple[int, str]:
    proyecto = Path(proyecto).resolve()
    try:
        _ultima(proyecto)
        with _cerrojo(proyecto):
            ronda = _ultima(proyecto)
            paso = ronda.pendiente
            if not paso:
                return ACABADA, _resumen(ronda)
            mensaje = _hacer(ronda, paso)
            return (SIGUE if ronda.pendiente else ACABADA), mensaje
    except Alto as e:
        return e.codigo, str(e)


def _hacer(ronda: Ronda, paso: dict) -> str:
    ficha = _ficha(ronda.proyecto)
    if ficha.donde == "produccion" and not ronda.estado.get("autorizada"):
        raise Alto("Esto está en producción y el usuario no lo ha autorizado en esta ronda.")
    _comprobar_uso(ronda)
    id = paso["id"]
    if id.startswith("visita-"):
        return _visita(ronda, paso, ficha, int(id[-1]))
    if id == "juntar":
        return _juntar(ronda, paso)
    if id == "repaso":
        return _notario(ronda, paso, ficha, ronda.pegas_pendientes(), movil=False)
    if id.startswith("notario-"):
        pega = pegas.buscar(ronda.registro, id.removeprefix("notario-"))
        return _notario(ronda, paso, ficha, [pega], movil=pega.get("movil", False))
    return _informe(ronda, paso, ficha)


def _comprobar_uso(ronda: Ronda) -> None:
    ahora = time.time()
    candidatos = [uso.leer()]
    if ronda.estado["uso"] and ahora < ronda.estado["uso"]["reinicia"]:
        candidatos.append(uso.Uso(**ronda.estado["uso"]))
    ultimo = max((u for u in candidatos if u), key=lambda u: u.cuando, default=None)
    if ultimo and ultimo.maximo >= uso.NO_EMPEZAR:
        raise _pausa(ultimo)


def _pausa(u: uso.Uso) -> Alto:
    if u.semana >= u.sesion:
        return Alto(f"Uso semanal al {u.semana:g} %. Hay que esperar.", PAUSA)
    hora = datetime.fromtimestamp(u.reinicia).strftime("%H:%M")
    return Alto(f"Uso de la sesión al {u.sesion:g} %. Se reinicia a las {hora} ({u.reinicia}).", PAUSA)


def _preparar(ronda: Ronda, ficha: Ficha) -> None:
    """Antes de cada visita: los datos del duplicado como al principio y la app en pie."""
    if ficha.restablecer:
        # A un archivo y no a una tubería: si la orden deja algo en marcha, no hay que esperarlo.
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as salida:
            try:
                codigo = subprocess.run(ficha.restablecer, shell=True, cwd=ronda.proyecto, stdin=subprocess.DEVNULL,
                                        stdout=salida, stderr=subprocess.STDOUT, timeout=TOPE_RESTABLECER).returncode
            except subprocess.TimeoutExpired:
                raise Alto("«restablecer» tarda demasiado y se ha cortado.") from None
            if codigo:
                salida.seek(0)
                raise Alto(f"No se han podido restablecer los datos: {salida.read().strip()[-300:]}")
    limite = time.monotonic() + ESPERA
    while not responde(ficha.url):
        if time.monotonic() >= limite:
            raise Alto(f"El producto no responde en {ficha.url}.", APP_CAIDA)
        time.sleep(2)


def _trabajo(ronda: Ronda, paso: dict) -> Path:
    huella = hashlib.sha256(str(ronda.proyecto).encode()).hexdigest()[:8]
    return CACHE / f"{huella}-{ronda.numero}-{paso['id']}"


def _recoger(ronda: Ronda, trabajo: Path, notas: Path, prefijo: str) -> list[dict]:
    """Guarda en la ronda las capturas de unos apuntes y apunta su nombre nuevo."""
    apuntes = _apuntes(notas)
    for a in apuntes:
        nombre = a.get("captura")
        if not nombre:
            continue
        origen = trabajo / nombre
        nuevo = f"{prefijo}-{nombre.replace('/', '-')}"
        if origen.is_file():
            shutil.copyfile(origen, ronda.capturas / nuevo)
            a["captura"] = nuevo
        elif not (ronda.capturas / nombre).is_file():
            a["captura"] = ""
    if notas.exists():
        temporal = notas.with_name(notas.name + ".nuevo")
        temporal.write_text("".join(json.dumps(a, ensure_ascii=False) + "\n" for a in apuntes), encoding="utf-8")
        os.replace(temporal, notas)
    return apuntes


def _rescatar(ronda: Ronda, paso: dict, trabajo: Path, notas: Path) -> None:
    """Si un intento anterior se cortó, lo apuntado se aparta para que no se pierda."""
    if notas.exists():
        m = len(list(ronda.notas.glob(f"{paso['id']}.parcial-*.jsonl"))) + 1
        _recoger(ronda, trabajo, notas, f"{paso['id']}p{m}")
        os.replace(notas, ronda.notas / f"{paso['id']}.parcial-{m}.jsonl")
    shutil.rmtree(trabajo, ignore_errors=True)


def _encerrar(ronda: Ronda, paso: dict, url: str = "", **datos) -> tuple[Fin, list[dict]]:
    trabajo, notas = _trabajo(ronda, paso), ronda.notas / f"{paso['id']}.jsonl"
    _rescatar(ronda, paso, trabajo, notas)
    fin = encerrar(Encierro(carpeta=trabajo, salida=notas, **datos))
    if fin.uso:
        ronda.estado["uso"] = vars(fin.uso)
    apuntes = _recoger(ronda, trabajo, notas, paso["id"])
    if fin.motivo == "uso":
        _rescatar(ronda, paso, trabajo, notas)
        ronda.guardar()
        raise _pausa(fin.uso) if fin.uso else Alto("Se ha llegado al límite de uso.", PAUSA)
    if url and not responde(url):
        # Se cayó mientras lo usaban: lo que hayan visto después no dice nada del producto.
        paso["caidas"] = paso.get("caidas", 0) + 1
        if paso["caidas"] == 1:
            _rescatar(ronda, paso, trabajo, notas)
            ronda.guardar()
            raise Alto(f"El producto ha dejado de responder durante «{paso['id']}». Hay que mirar por qué y arrancarlo.",
                       APP_CAIDA)
        fin = Fin("error", fin.uso, "El producto se cayó dos veces mientras lo probaba.")
    shutil.rmtree(trabajo, ignore_errors=True)
    if fin.motivo == "error" and not apuntes and not paso["intentos"]:
        paso["intentos"] += 1
        ronda.guardar()
        raise Alto(f"Ha fallado al abrirse: {fin.detalle} Se puede reintentar.")
    return fin, apuntes


def _cerrar(ronda: Ronda, paso: dict, bien: bool, detalle: str = "") -> None:
    paso["estado"], paso["detalle"] = ("hecho", "") if bien else ("incompleto", detalle)
    ronda.guardar()


def _visita(ronda: Ronda, paso: dict, ficha: Ficha, n: int) -> str:
    _preparar(ronda, ficha)
    fin, apuntes = _encerrar(
        ronda, paso, ficha.url, instrucciones=guion.charo(n), mensaje=guion.mensaje_charo(ficha), modo="charo",
        ids=tuple(e.id for e in ficha.encargos), movil=n == 2, dominios=ficha.dominios)
    despedida = any(a["tipo"] == "despedirse" for a in apuntes)
    _cerrar(ronda, paso, fin.motivo == "acabada" and despedida, fin.detalle or "Se fue sin despedirse.")
    cuantas = sum(a["tipo"] == "apuntar_pega" for a in apuntes)
    como = "ha acabado" if paso["estado"] == "hecho" else f"no ha terminado ({paso['detalle']})"
    return f"Charo {como} la visita {n} de 3, «{guion.NOMBRES[n]}». Pegas apuntadas: {cuantas}."


def _encontradas(ronda: Ronda) -> dict[str, dict]:
    todas = {}
    for n in (1, 2, 3):
        k = 0
        for notas in sorted(ronda.notas.glob(f"visita-{n}*.jsonl")):
            for a in _apuntes(notas):
                if a["tipo"] == "apuntar_pega":
                    k += 1
                    todas[f"v{n}-{k}"] = {**a, "movil": n == 2}
    return todas


def _juntar(ronda: Ronda, paso: dict) -> str:
    todas, conocidas = _encontradas(ronda), ronda.registro["pegas"]
    grupos = [{"pegas": [i], "misma_que": ""} for i in todas]
    if len(todas) > 1 or (todas and conocidas):
        _, apuntes = _encerrar(
            ronda, paso, instrucciones=guion.secretario(), mensaje=guion.mensaje_secretario(todas, conocidas),
            modo="secretario", ids=tuple(todas), conocidas=tuple(p["id"] for p in conocidas), navegador=False)
        grupos = next((a["grupos"] for a in reversed(apuntes) if a["tipo"] == "juntar"), grupos)
    antes = ronda.registro["ultima"]
    al_notario = pegas.incorporar(ronda.registro, grupos, todas, ronda.numero)
    nuevas = [p for p in conocidas if int(p["id"][1:]) > antes]
    for p in (p for p in conocidas if p["evidencia"] == ronda.numero):
        origen = ronda.capturas / p["captura"]
        if p["captura"] and origen.is_file():
            p["captura"] = f"{p['id']}{origen.suffix}"
            shutil.copyfile(origen, ronda.capturas / p["captura"])
    ronda.pasos[-1:-1] = [_paso(f"notario-{id}") for id in al_notario]
    _cerrar(ronda, paso, True)
    return f"Pegas nuevas: {len(nuevas)}. El notario tiene que repetir {len(al_notario)}."


def _notario(ronda: Ronda, paso: dict, ficha: Ficha, suyas: list[dict], movil: bool) -> str:
    _preparar(ronda, ficha)
    fin, apuntes = _encerrar(
        ronda, paso, ficha.url, instrucciones=guion.notario(), mensaje=guion.mensaje_notario(ficha, suyas), modo="notario",
        ids=tuple(p["id"] for p in suyas), movil=movil, dominios=ficha.dominios)
    dictamenes = {a["pega"]: a for a in apuntes if a["tipo"] == "dictaminar" and a["comprobado"]}
    if fin.motivo == "error":
        dictamenes = {}
    for id, d in dictamenes.items():
        pegas.aplicar(ronda.registro, id, d, ronda.numero)
    faltan = [p["id"] for p in suyas if p["id"] not in dictamenes and p["grave"] is not False]
    _cerrar(ronda, paso, not faltan, f"El notario no ha podido comprobar {', '.join(faltan)}."
            f"{' ' + fin.detalle if fin.detalle else ''}")
    if faltan:
        return paso["detalle"]
    if paso["id"] == "repaso":
        arregladas = sum(p["estado"] == "arreglada" for p in suyas)
        return f"Repasadas las pegas de antes: {arregladas} de {len(suyas)} arregladas."
    p = suyas[0]
    return f"El notario {'confirma' if p['grave'] else 'no confirma'} {p['id']}: {p['titulo']}."


# ── informe ──────────────────────────────────────────────────────────────────

def _informe(ronda: Ronda, paso: dict, ficha: Ficha) -> str:
    apuntes = [a for n in sorted(ronda.notas.glob("visita-*.jsonl")) for a in _apuntes(n)]
    marcas = [a for a in apuntes if a["tipo"] == "marcar_encargo"]
    adioses = [a for a in apuntes if a["tipo"] == "despedirse"]
    falto = [_que_falto(p) for p in ronda.pasos if p["estado"] == "incompleto"]
    for e in ficha.encargos:
        suyas = [m for m in marcas if m["encargo"] == e.id]
        explicado = any(p["grave"] and p["encargo"] == e.id and p["estado"] != "arreglada" for p in ronda.registro["pegas"])
        if not suyas:
            falto.append(f"Nadie probó «{e.texto}».")
        elif not explicado and not any(m["hecho"] for m in suyas):
            falto.append(f"Charo no consiguió «{e.texto}» en ninguna visita y no se ha podido comprobar por qué.")
    de_estado = lambda estado: [p for p in ronda.registro["pegas"] if p["estado"] == estado]
    graves = [p for p in de_estado("pendiente") if p["grave"]]
    resultado = pegas.resultado(ronda.registro, falto)
    opiniones = [a["opinion"] for a in adioses]
    frase = preguntar(guion.despedida(), guion.mensaje_despedida(resultado, opiniones, graves),
                      _trabajo(ronda, paso))
    shutil.rmtree(_trabajo(ronda, paso), ignore_errors=True)
    datos = {
        "producto": ficha.producto, "version": ficha.version, "ronda": ronda.numero,
        "fecha": date.today().isoformat(), "resultado": resultado,
        "opinion": frase or (opiniones or ["No he podido acabar."])[-1],
        "encargos": [_encargo(e, marcas, graves) for e in ficha.encargos],
        "graves": graves,
        "quejas": [p for p in de_estado("pendiente") if not p["grave"]][:pegas.MAX_QUEJAS],
        "arregladas": [p for p in de_estado("arreglada") if p.get("arreglada_en") == ronda.numero],
        "perdonadas": [p for p in de_estado("perdonada") if p["grave"]],
        "gustado": list(dict.fromkeys(g for a in adioses for g in a["me_ha_gustado"]))[:5],
        "falto": list(dict.fromkeys(falto)),
    }
    datos = _sin_clave(datos, ficha.clave)
    for p in datos["graves"] + datos["quejas"]:
        origen = ronda.charo / f"ronda-{p['evidencia']}" / "capturas" / p["captura"]
        destino = ronda.capturas / p["captura"]
        if p["captura"] and origen.is_file() and not destino.exists():
            shutil.copyfile(origen, destino)
    _guardar(ronda.carpeta / "datos.json", datos)
    informe.escribir(ronda.carpeta, datos)
    _cerrar(ronda, paso, True)
    return _resumen(ronda)


def _sin_clave(datos, clave: str):
    """La clave de prueba puede estar en los pasos que apuntó Charo: en los informes no sale."""
    if len(clave) < 4:
        return datos
    if isinstance(datos, dict):
        return {c: _sin_clave(v, clave) for c, v in datos.items()}
    if isinstance(datos, list):
        return [_sin_clave(v, clave) for v in datos]
    return datos.replace(clave, "•••") if isinstance(datos, str) else datos


def _que_falto(paso: dict) -> str:
    if paso["id"].startswith("visita-"):
        return f"La visita «{guion.NOMBRES[int(paso['id'][-1])]}» no terminó: {paso['detalle']}"
    return paso["detalle"]


def _encargo(encargo, marcas: list[dict], graves: list[dict]) -> dict:
    suyas = [m for m in marcas if m["encargo"] == encargo.id]
    mal = any(g["encargo"] == encargo.id for g in graves)
    cuadran = [m for m in suyas if m["hecho"] != mal] or suyas
    return {"texto": encargo.texto, "hecho": any(m["hecho"] for m in suyas) and not mal,
            "comentario": cuadran[-1]["comentario"] if cuadran else "No llegó a probarlo"}


def _resumen(ronda: Ronda) -> str:
    d = json.loads((ronda.carpeta / "datos.json").read_text(encoding="utf-8"))
    return (f"{d['resultado']}. Ronda {d['ronda']}. Graves: {len(d['graves'])}. Quejas: {len(d['quejas'])}.\n"
            f"Charo: «{d['opinion']}»\n{ronda.carpeta / 'informe.html'}\n{ronda.carpeta / 'informe.md'}")


# ── otras órdenes ────────────────────────────────────────────────────────────

def perdonar(proyecto: Path, id: str) -> str:
    """Una pega que no se va a arreglar. Si la ronda ha acabado, el resultado se vuelve a calcular."""
    proyecto = Path(proyecto).resolve()
    _ultima(proyecto)
    with _cerrojo(proyecto):
        ronda = _ultima(proyecto)
        try:
            pegas.perdonar(ronda.registro, id)
        except ValueError as e:
            raise Alto(str(e)) from None
        ronda.guardar()
        dicho = f"{id} queda perdonada."
        return dicho if ronda.pendiente else f"{dicho}\n{_informe(ronda, ronda.pasos[-1], _ficha(proyecto))}"


def dejarlo(proyecto: Path) -> str:
    """Cierra una ronda que no se puede acabar. Nunca es una firma."""
    proyecto = Path(proyecto).resolve()
    _ultima(proyecto)
    with _cerrojo(proyecto):
        ronda = _ultima(proyecto)
        if not ronda.pendiente:
            raise Alto(f"La ronda {ronda.numero} ya está acabada.")
        for paso in ronda.pasos[:-1]:
            if paso["estado"] == "pendiente":
                paso["estado"], paso["detalle"] = "incompleto", "Se dejó la ronda a medias."
        return _informe(ronda, ronda.pasos[-1], _ficha(proyecto))


def estado(proyecto: Path) -> str:
    ronda = _ultima(Path(proyecto).resolve())
    return f"Ronda {ronda.numero}\n" + "\n".join(
        f"{p['id']}: {p['estado']}{' · ' + p['detalle'] if p['detalle'] else ''}" for p in ronda.pasos)
