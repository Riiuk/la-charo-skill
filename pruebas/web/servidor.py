#!/usr/bin/env python3
"""Una peluquería de mentira para probar a La Charo. La mala tiene tres fallos a propósito; la buena, no.

Los fallos de la mala:
  1. El teléfono con espacios o guiones da «Error» y no deja apuntarse.
  2. «Reservar» no avisa de que está en marcha y cada pulsación crea otra cita.
  3. «Anular» dice «Hecho», pero la cita sigue ahí.
"""

import argparse
import json
import re
import secrets
import threading
import time
from datetime import date, timedelta
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SERVICIOS = {"lavar": ("Lavar y marcar", 14), "corte": ("Cortar", 18), "tinte": ("Tinte, con lavado incluido", 32)}
HORAS = ("10:00", "11:00", "12:30", "17:00", "18:30")
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")

ESTILO = """
*{box-sizing:border-box}body{margin:0;font:19px/1.5 system-ui,sans-serif;color:#222;background:#faf6f8}
header,main,footer{max-width:760px;margin:0 auto;padding:16px 18px}
header a.casa{font-size:26px;font-weight:700;color:#7a1f4b;text-decoration:none}
nav{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
nav a,.boton{display:inline-block;padding:11px 16px;border-radius:8px;background:#fff;border:2px solid #7a1f4b;color:#7a1f4b;text-decoration:none;font:inherit;cursor:pointer}
.boton.fuerte{background:#7a1f4b;color:#fff;font-weight:700}.boton[disabled]{opacity:.65;cursor:wait}
main{background:#fff;border-radius:12px}h1{font-size:30px;line-height:1.2;margin:8px 0 14px}h2{font-size:22px}
label.campo{display:block;font-weight:700;margin:16px 0 4px}
input[type=text]{width:100%;font:inherit;padding:11px;border:2px solid #777;border-radius:8px}
fieldset{border:0;padding:0;margin:20px 0}legend{font-weight:700;font-size:22px;padding:0;margin-bottom:6px}
.opcion{display:flex;gap:12px;align-items:center;padding:10px 12px;border:2px solid #ccc;border-radius:8px;margin-bottom:8px;cursor:pointer}
.opcion:has(:checked){border-color:#7a1f4b;background:#fbeff5}.opcion input{width:22px;height:22px;flex:none}
.aviso{padding:14px 16px;border-radius:8px;background:#e2f4e6;border:2px solid #23733a;font-weight:700;margin-bottom:16px}
.aviso form{display:inline}.mal{background:#fde8e8;border-color:#b3261e}
.cita{border:2px solid #ccc;border-radius:10px;padding:14px 16px;margin-bottom:14px}.cita form{display:inline}
.ayuda{color:#555;font-size:17px;margin:4px 0}table{border-collapse:collapse;width:100%}td{padding:10px 4px;border-bottom:1px solid #ddd}
td:last-child{text-align:right;white-space:nowrap;font-weight:700}footer{color:#555;font-size:17px}
"""

AVISO_BUENA = """<script>
document.addEventListener('submit',e=>{const b=e.target.querySelector('[data-espera]');
 if(b){if(b.disabled){e.preventDefault();return}b.disabled=true;b.textContent=b.dataset.espera}});
addEventListener('pageshow',()=>document.querySelectorAll('[data-espera]').forEach(b=>{b.disabled=false;b.textContent=b.dataset.texto}));
</script>"""
AVISO_MALA = """<script>
document.addEventListener('submit',e=>{if(e.target.id!=='pedir')return;e.preventDefault();
 fetch('/pedir',{method:'POST',body:new URLSearchParams(new FormData(e.target))}).then(r=>{location=r.url})});
</script>"""


def dia_largo(d: date) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month]}"


def dias() -> list[date]:
    """Los ocho días siguientes que abre: de martes a sábado."""
    todos = (date.today() + timedelta(days=n) for n in range(1, 20))
    return [d for d in todos if d.weekday() in (1, 2, 3, 4, 5)][:8]


class Tienda:
    def __init__(self, mala: bool, registro: Path | None, espera: float):
        self.mala, self.registro, self.espera = mala, registro, espera
        self.llave = threading.Lock()
        self.clientas: dict[str, dict] = {}

    def clienta(self, sid: str) -> dict:
        with self.llave:
            return self.clientas.setdefault(sid, {"datos": None, "citas": [], "papeles": set(), "aviso": "", "anulada": None})

    def apunta(self, ruta: str, datos: dict) -> None:
        if self.registro:
            with self.llave, open(self.registro, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ruta": ruta, "datos": datos}, ensure_ascii=False) + "\n")


class Pagina(BaseHTTPRequestHandler):
    tienda: Tienda

    def log_message(self, *a):
        pass

    # entrada y salida
    def _preparar(self):
        galleta = SimpleCookie(self.headers.get("Cookie", "")).get("sid")
        self.sid, self.nueva = (galleta.value, False) if galleta else (secrets.token_hex(8), True)
        self.yo = self.tienda.clienta(self.sid)
        partes = urlsplit(self.path)
        self.ruta, self.q = partes.path, {k: v[0] for k, v in parse_qs(partes.query).items()}

    def _cabeceras(self, codigo, **mas):
        self.send_response(codigo)
        if self.nueva:
            self.send_header("Set-Cookie", f"sid={self.sid}; Path=/; HttpOnly; SameSite=Lax")
        for k, v in mas.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()

    def _pagina(self, titulo, cuerpo, aviso=""):
        aviso = aviso or self.yo["aviso"]
        self.yo["aviso"] = ""
        texto = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><link rel="icon" href="data:,">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(titulo)} · Peluquería Mari Pili</title>
<style>{ESTILO}</style></head><body><header><a class="casa" href="/">Peluquería Mari Pili</a>
<nav aria-label="Menú"><a href="/pedir">Pedir hora</a><a href="/citas">Mis citas</a><a href="/precios">Precios</a>
<a href="/alta">Hazte clienta</a></nav></header><main>{aviso}<h1>{escape(titulo)}</h1>{cuerpo}</main>
<footer>Calle Mayor, 12. Abrimos de martes a sábado, de 10:00 a 14:00 y de 17:00 a 20:00.<br>
¿Prefieres llamar? 91 555 01 23</footer>{AVISO_MALA if self.tienda.mala else AVISO_BUENA}</body></html>""".encode()
        self._cabeceras(200, Content_Type="text/html; charset=utf-8", Content_Length=str(len(texto)), Cache_Control="no-store")
        self.wfile.write(texto)

    def _ir(self, ruta):
        self._cabeceras(303, Location=ruta, Content_Length="0")

    def _avisa(self, texto, mal=False, extra=""):
        self.yo["aviso"] = f'<div class="aviso{" mal" if mal else ""}" role="status">{escape(texto)} {extra}</div>'

    def _error(self, texto):
        return f'<div class="aviso mal" role="alert">{escape(texto)}</div>'

    # trozos
    def _boton(self, texto, espera):
        return f'<button class="boton fuerte" data-texto="{texto}" data-espera="{espera}">{texto}</button>'

    def _opciones(self, nombre, opciones, elegida=""):
        return "".join(f'<label class="opcion"><input type="radio" name="{nombre}" value="{v}" required'
                       f'{" checked" if v == elegida else ""}>{escape(t)}</label>' for v, t in opciones)

    def _cuando(self, d):
        return (f'<fieldset><legend>¿Qué día?</legend>{self._opciones("dia", [(x.isoformat(), dia_largo(x).capitalize()) for x in dias()], d.get("dia", ""))}</fieldset>'
                f'<fieldset><legend>¿A qué hora?</legend>{self._opciones("hora", [(h, h) for h in HORAS], d.get("hora", ""))}</fieldset>')

    def _cita(self, c):
        return f"{dia_largo(c['dia'])} a las {c['hora']}"

    def _busca(self, id):
        return next((c for c in self.yo["citas"] if c["id"] == id), None)

    def _que_falla(self, d, servicio=True):
        faltan = [n for c, n in (("servicio", "qué te quieres hacer"), ("dia", "el día"), ("hora", "la hora"))
                  if (servicio or c != "servicio") and not d.get(c)]
        if faltan:
            return f"Te falta elegir {' y '.join(faltan)}."
        if d["dia"] not in [x.isoformat() for x in dias()] or d["hora"] not in HORAS or (
                servicio and d["servicio"] not in SERVICIOS):
            return "Ese día o esa hora ya no se pueden elegir. Elige otros."
        return ""

    # páginas
    def do_GET(self):
        self._preparar()
        {"/": self.inicio, "/pedir": self.pedir, "/citas": self.citas, "/cambiar": self.cambiar,
         "/precios": self.precios, "/alta": self.alta}.get(self.ruta, self.perdida)()

    def perdida(self):
        self._pagina("No encontramos esa página", '<p><a class="boton fuerte" href="/">Ir al inicio</a></p>')

    def inicio(self):
        self._pagina("Pide hora sin llamar", '<p>Elige qué te quieres hacer, el día y la hora. No hace falta pagar nada '
                     'ahora: se paga en la peluquería.</p><p><a class="boton fuerte" href="/pedir">Pedir hora</a> '
                     '<a class="boton" href="/precios">Ver precios</a></p>')

    def precios(self):
        filas = "".join(f"<tr><td>{escape(n)}</td><td>{p} €</td></tr>" for n, p in SERVICIOS.values())
        self._pagina("Precios", f"<table>{filas}</table><p>Es lo que se paga, con el IVA incluido. Se paga en la "
                     'peluquería, en efectivo o con tarjeta.</p><p><a class="boton fuerte" href="/pedir">Pedir hora</a></p>')

    def pedir(self, d=None, error=""):
        d = d or {}
        servicios = [(k, f"{n}: {p} €") for k, (n, p) in SERVICIOS.items()]
        nombre = escape(d.get("nombre") or (self.yo["datos"] or {}).get("nombre", ""))
        self._pagina("Pedir hora", f"""<form method="post" action="/pedir" id="pedir">
<input type="hidden" name="papel" value="{secrets.token_hex(6)}">
<fieldset><legend>¿Qué te quieres hacer?</legend>{self._opciones("servicio", servicios, d.get("servicio", ""))}</fieldset>
{self._cuando(d)}<label class="campo" for="nombre">¿A nombre de quién?</label>
<input type="text" id="nombre" name="nombre" value="{nombre}" required autocomplete="off">
<p>{self._boton("Reservar", "Reservando…")}</p><p class="ayuda">Podrás cambiarla o anularla gratis en «Mis citas».</p></form>""",
                     error and self._error(error))

    def citas(self):
        tarjetas = "".join(f"""<div class="cita"><b>{escape(self._cita(c)).capitalize()}</b><br>{SERVICIOS[c['servicio']][0]},
{SERVICIOS[c['servicio']][1]} €. A nombre de {escape(c['nombre'])}.<p><a class="boton" href="/cambiar?id={c['id']}">Cambiar día u hora</a>
<form method="post" action="/anular"><input type="hidden" name="id" value="{c['id']}"><button class="boton">Anular</button></form></p></div>"""
                           for c in sorted(self.yo["citas"], key=lambda c: (c["dia"], c["hora"])))
        self._pagina("Mis citas", tarjetas or '<p>No tienes ninguna cita.</p><p><a class="boton fuerte" href="/pedir">Pedir hora</a></p>')

    def cambiar(self, d=None, error=""):
        c = self._busca((d or self.q).get("id"))
        if not c:
            self._avisa("Esa cita ya no existe.", mal=True)
            return self._ir("/citas")
        d = d or {"dia": c["dia"].isoformat(), "hora": c["hora"]}
        self._pagina("Cambiar la cita", f"""<p>Ahora la tienes el <b>{escape(self._cita(c))}</b>.</p>
<form method="post" action="/cambiar"><input type="hidden" name="id" value="{c['id']}">{self._cuando(d)}
<p>{self._boton("Guardar el cambio", "Guardando…")} <a class="boton" href="/citas">Dejarla como está</a></p></form>""",
                     error and self._error(error))

    def alta(self, d=None, error=""):
        yo = self.yo["datos"]
        if yo and not d:
            return self._pagina("Ya eres clienta", f"""<p><b>{escape(yo['nombre'])}</b><br>Teléfono: {escape(yo['telefono'])}
{'<br>Correo: ' + escape(yo['correo']) if yo['correo'] else ''}</p><form method="post" action="/baja">
<button class="boton">Borrar mis datos</button></form>""")
        d = d or {}
        campos = "".join(f'<label class="campo" for="{c}">{t}</label><input type="text" id="{c}" name="{c}" '
                         f'value="{escape(d.get(c, ""))}" autocomplete="off"><p class="ayuda">{a}</p>'
                         for c, t, a in (("nombre", "Tu nombre", ""), ("telefono", "Tu teléfono", "Para avisarte si hay algún cambio en tu cita."),
                                         ("correo", "Tu correo, si quieres", "No hace falta. Solo para mandarte el recordatorio.")))
        self._pagina("Hazte clienta", "<p>Así te avisamos si hay algún cambio. No mandamos publicidad ni damos tus datos "
                     f'a nadie, y puedes borrarlos cuando quieras.</p><form method="post" action="/alta">{campos}'
                     f'<p>{self._boton("Apuntarme", "Apuntando…")}</p></form>', error and self._error(error))

    # acciones
    def do_POST(self):
        self._preparar()
        largo = min(int(self.headers.get("Content-Length") or 0), 100_000)
        d = {k: v[0] for k, v in parse_qs(self.rfile.read(largo).decode("utf-8", "replace")).items()}
        if self.ruta == "/_restablecer":
            self.tienda.clientas.clear()
            return self._ir("/")
        self.tienda.apunta(self.ruta, d)
        {"/pedir": self.hacer_pedir, "/cambiar": self.hacer_cambiar, "/anular": self.hacer_anular, "/alta": self.hacer_alta,
         "/deshacer": self.hacer_deshacer, "/baja": self.hacer_baja}.get(self.ruta, lambda d: self.perdida())(d)

    def hacer_pedir(self, d):
        mala = self.tienda.mala
        fallo = self._que_falla(d) or ("" if d.get("nombre", "").strip() else "Te falta poner a nombre de quién es la cita.")
        if fallo:
            return self.pedir(d, fallo)
        dia = date.fromisoformat(d["dia"])
        if not mala:
            with self.tienda.llave:
                repetido = d.get("papel") in self.yo["papeles"]
                self.yo["papeles"].add(d.get("papel"))
            ocupada = any((c["dia"], c["hora"]) == (dia, d["hora"]) for c in self.yo["citas"])
            if repetido or ocupada:
                self._avisa("Esa cita ya la tenías reservada. No la hemos repetido.")
                return self._ir("/citas")
        c = {"id": secrets.token_hex(4), "dia": dia, "hora": d["hora"], "servicio": d["servicio"], "nombre": d["nombre"].strip()}
        self.yo["citas"].append(c)
        self._avisa(f"Cita reservada: {self._cita(c)}.")
        time.sleep(self.tienda.espera)
        self._ir("/citas")

    def hacer_cambiar(self, d):
        c, fallo = self._busca(d.get("id")), self._que_falla(d, servicio=False)
        if c and fallo:
            return self.cambiar(d, fallo)
        if not c:
            return self.cambiar(d)
        dia = date.fromisoformat(d["dia"])
        if any(o is not c and (o["dia"], o["hora"]) == (dia, d["hora"]) for o in self.yo["citas"]):
            return self.cambiar(d, "A esa hora ya tienes otra cita. Elige otra.")
        c["dia"], c["hora"] = dia, d["hora"]
        self._avisa(f"Cita cambiada. Ahora es el {self._cita(c)}.")
        self._ir("/citas")

    def hacer_anular(self, d):
        c = self._busca(d.get("id"))
        if not c:
            self._avisa("Esa cita ya estaba anulada.")
        elif self.tienda.mala:
            self._avisa("Hecho")
        else:
            self.yo["citas"].remove(c)
            self.yo["anulada"] = c
            self._avisa(f"Cita anulada: {self._cita(c)}.", extra=f'<form method="post" action="/deshacer"><input type="hidden" '
                        f'name="id" value="{c["id"]}"><button class="boton">Deshacer</button></form>')
        self._ir("/citas")

    def hacer_deshacer(self, d):
        c = self.yo["anulada"]
        if c and c["id"] == d.get("id"):
            self.yo["citas"].append(c)
            self.yo["anulada"] = None
            self._avisa(f"Has recuperado tu cita: {self._cita(c)}.")
        self._ir("/citas")

    def hacer_alta(self, d):
        nombre, telefono, correo = (d.get(c, "").strip() for c in ("nombre", "telefono", "correo"))
        if self.tienda.mala:
            if not re.fullmatch(r"\d{9}", telefono):
                return self.alta({"nombre": nombre, "telefono": telefono, "correo": correo}, "Error")
        else:
            cifras = re.sub(r"^(\+|00)34", "", re.sub(r"[^\d+]", "", telefono))
            fallo = ("Te falta poner tu nombre." if not nombre
                     else "Te falta poner tu teléfono." if not cifras
                     else f"El teléfono tiene que tener 9 cifras y has puesto {len(cifras)}." if not re.fullmatch(r"\d{9}", cifras)
                     else "Al correo le falta algo. Tiene que ser como nombre@ejemplo.es, o puedes dejarlo vacío."
                     if correo and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo) else "")
            if fallo:
                return self.alta({"nombre": nombre, "telefono": telefono, "correo": correo}, fallo)
            telefono = f"{cifras[:3]} {cifras[3:6]} {cifras[6:]}"
        self.yo["datos"] = {"nombre": nombre, "telefono": telefono, "correo": correo}
        self._avisa(f"Hecho, {nombre}. Te avisaremos al {telefono}.")
        self._ir("/alta")

    def hacer_baja(self, d):
        self.yo["datos"] = None
        self._avisa("Hemos borrado tus datos. Tus citas siguen como estaban.")
        self._ir("/alta")


def crear(version: str, puerto: int, registro: Path | None = None, espera: float | None = None) -> ThreadingHTTPServer:
    mala = version == "mala"
    tienda = Tienda(mala, registro, (8 if mala else 1) if espera is None else espera)
    return ThreadingHTTPServer(("127.0.0.1", puerto), type("PaginaDe", (Pagina,), {"tienda": tienda}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", choices=("mala", "buena"), required=True)
    p.add_argument("--puerto", type=int, default=8941)
    p.add_argument("--registro", type=Path)
    a = p.parse_args()
    crear(a.version, a.puerto, a.registro).serve_forever()
