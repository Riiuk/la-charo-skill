"""Lanza un Claude encerrado: solo ve su carpeta, el navegador y la libreta."""

import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from charo import uso
from charo.libreta import HERRAMIENTAS

PLAYWRIGHT = "@playwright/mcp@0.0.83"
MODELO = "sonnet"
CHROMES = ("/opt/google/chrome/chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
LIBRETA = Path(__file__).resolve().parent / "libreta.py"
_N, _L = "mcp__navegador__browser_", "mcp__libreta__"

PERMITIDAS = tuple("""click close drag file_upload fill_form find handle_dialog hover navigate
    navigate_back press_key select_option snapshot tabs take_screenshot type wait_for""".split())
SOLO_NOTARIO = ("console_messages", "network_requests", "resize")
PROHIBIDAS = ("drop", "emulate_media", "evaluate", "network_request", "run_code_unsafe")


@dataclass(frozen=True)
class Encierro:
    carpeta: Path
    instrucciones: str
    mensaje: str
    modo: str
    salida: Path
    ids: tuple[str, ...]
    conocidas: tuple[str, ...] = ()
    movil: bool = False
    navegador: bool = True
    dominios: tuple[str, ...] = ()
    minutos: float = 20


@dataclass(frozen=True)
class Fin:
    motivo: str                  # acabada | tiempo | uso | error
    uso: uso.Uso | None = None
    detalle: str = ""


def _claude() -> str:
    return os.environ.get("CHARO_CLAUDE", "claude")


def faltan() -> list[str]:
    """Los programas que hacen falta y no están."""
    hay = {"Claude Code": shutil.which(_claude()), "pnpm": shutil.which("pnpm"),
           "Google Chrome": any(os.path.exists(c) for c in CHROMES)}
    return [nombre for nombre, esta in hay.items() if not esta]


def _conectores(e: Encierro, config: Path) -> Path:
    servidores = {"libreta": {"command": "python3", "args": [
        "-I", str(LIBRETA), "--modo", e.modo, "--salida", str(e.salida), "--carpeta", str(e.carpeta),
        "--ids", ",".join(e.ids), "--conocidas", ",".join(e.conocidas)]}}
    if e.navegador:
        reglas = ", ".join([*(f"MAP {d} 127.0.0.1" for d in e.dominios if ":" in d), "MAP * ~NOTFOUND",
                            *(f"EXCLUDE {d}" for d in e.dominios if ":" not in d)])
        pw = config / "pw.json"
        pw.write_text(json.dumps({
            "browser": {"isolated": True, "launchOptions": {
                "channel": "chrome", "headless": True, "args": [f"--host-resolver-rules={reglas}"]}},
            "outputDir": str(e.carpeta / "navegador")}), encoding="utf-8")
        pantalla = ["--device", "iPhone SE"] if e.movil else ["--viewport-size", "1366x768"]
        servidores["navegador"] = {"command": "pnpm", "args": [
            "dlx", PLAYWRIGHT, "--config", str(pw), "--snapshot-boxes", *pantalla]}
    mcp = config / "mcp.json"
    mcp.write_text(json.dumps({"mcpServers": servidores}), encoding="utf-8")
    return mcp


def _herramientas(e: Encierro) -> tuple[set[str], set[str], set[str]]:
    """Las permitidas, las prohibidas y las que no pueden faltar."""
    suyas = {_L + t for t in HERRAMIENTAS[e.modo]}
    if not e.navegador:
        return {"Read"} | suyas, set(), suyas
    del_notario = {_N + t for t in SOLO_NOTARIO}
    permitidas = {"Read"} | suyas | {_N + t for t in PERMITIDAS}
    prohibidas = {_N + t for t in PROHIBIDAS}
    if e.modo == "notario":
        permitidas |= del_notario
    else:
        prohibidas |= del_notario
    return permitidas, prohibidas, suyas | {_N + "navigate", _N + "take_screenshot"}


def _matar(proceso: subprocess.Popen) -> None:
    """Cierra el proceso y todo su grupo, dándoles cinco segundos para irse por las buenas."""
    for senal in (signal.SIGTERM, signal.SIGKILL):
        limite = time.monotonic() + 5
        try:
            os.killpg(proceso.pid, senal)
            while time.monotonic() < limite:
                proceso.poll()
                os.killpg(proceso.pid, 0)
                time.sleep(0.05)
        except ProcessLookupError:
            break
    proceso.wait()


def _leer_uso(info: dict) -> uso.Uso | None:
    ventanas = info.get("unifiedWindows") or {}
    cinco, siete = ventanas.get("five_hour") or {}, ventanas.get("seven_day") or {}
    if "utilization" not in cinco:
        return None
    return uso.Uso(round(cinco["utilization"] * 100), round(siete.get("utilization", 0) * 100),
                   cinco.get("resetsAt", 0), time.time())


def encerrar(e: Encierro) -> Fin:
    carpeta = e.carpeta.resolve()
    if e.salida.resolve().is_relative_to(carpeta):
        raise ValueError("La libreta no puede estar en la carpeta de Charo: la leería.")
    carpeta.mkdir(parents=True, exist_ok=True)
    permitidas, prohibidas, imprescindibles = _herramientas(e)
    with tempfile.TemporaryDirectory(prefix="charo-") as tmp, \
            tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as errores:
        orden = [_claude(), "-p", "--model", MODELO, "--restricted", "--tools", "Read",
                 "--strict-mcp-config", "--mcp-config", str(_conectores(e, Path(tmp))),
                 "--no-session-persistence", "--verbose", "--output-format", "stream-json",
                 "--allowedTools", " ".join(sorted(permitidas))]
        if prohibidas:
            orden += ["--disallowedTools", " ".join(sorted(prohibidas))]
        orden += ["--system-prompt", e.instrucciones]
        try:
            proceso = subprocess.Popen(orden, cwd=carpeta, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=errores, text=True, encoding="utf-8", errors="replace",
                                       start_new_session=True)
        except OSError as fallo:
            return Fin("error", detalle=f"No puedo abrir Claude: {fallo}")
        acabo_el_tiempo = threading.Event()

        def tope():
            acabo_el_tiempo.set()
            _matar(proceso)

        reloj = threading.Timer(e.minutos * 60, tope)
        reloj.start()
        try:
            fin = _vigilar(proceso, e.mensaje, permitidas, imprescindibles)
        finally:
            reloj.cancel()
            _matar(proceso)
            proceso.stdout.close()
        if acabo_el_tiempo.is_set():
            return Fin("tiempo", fin.uso, f"Se ha cortado a los {e.minutos:g} minutos.")
        if fin.motivo == "error" and not fin.detalle:
            errores.seek(0)
            return Fin("error", fin.uso, errores.read()[-600:].strip() or "Claude se ha cerrado sin decir nada.")
        return fin


def _vigilar(proceso, mensaje, permitidas, imprescindibles) -> Fin:
    try:
        proceso.stdin.write(mensaje)
        proceso.stdin.close()
    except BrokenPipeError:
        pass
    ultimo, acabada, detalle = None, False, ""
    for linea in proceso.stdout:
        try:
            m = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(m, dict):
            continue
        if m.get("type") == "system" and m.get("subtype") == "init":
            tiene = set(m.get("tools") or [])
            if tiene - permitidas:
                return Fin("error", ultimo, f"No está encerrada: tiene {', '.join(sorted(tiene - permitidas))}.")
            if imprescindibles - tiene:
                return Fin("error", ultimo,
                           f"No le han llegado sus herramientas: {', '.join(sorted(imprescindibles - tiene))}.")
        elif m.get("type") == "rate_limit_event":
            info = m.get("rate_limit_info") or {}
            ultimo = _leer_uso(info) or ultimo
            if info.get("status") == "rejected" or (ultimo and ultimo.maximo >= uso.PARAR):
                return Fin("uso", ultimo, "Se ha llegado al límite de uso.")
        elif m.get("type") == "result":
            acabada = not m.get("is_error") and m.get("subtype") == "success"
            detalle = "" if acabada else str(m.get("result") or m.get("subtype"))
    return Fin("acabada", ultimo) if acabada else Fin("error", ultimo, detalle)


def preguntar(instrucciones: str, mensaje: str, carpeta: Path) -> str:
    """Una pregunta suelta, sin herramientas. Cadena vacía si no contesta."""
    carpeta.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run(
            [_claude(), "-p", "--model", MODELO, "--restricted", "--tools", "", "--strict-mcp-config",
             "--no-session-persistence", "--system-prompt", instrucciones],
            cwd=carpeta, input=mensaje, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""
