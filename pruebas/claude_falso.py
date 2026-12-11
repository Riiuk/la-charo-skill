#!/usr/bin/env python3
"""Imita a «claude -p» en las pruebas. Qué hace lo dice la variable CHARO_FALSO."""

import json
import os
import subprocess
import sys
import time

HERRAMIENTAS = ["Read", "mcp__navegador__browser_navigate", "mcp__navegador__browser_take_screenshot",
                "mcp__libreta__apuntar_pega", "mcp__libreta__marcar_encargo", "mcp__libreta__despedirse"]


def di(**mensaje):
    print(json.dumps(mensaje), flush=True)


def limite(sesion, semana=0.5, estado="allowed"):
    di(type="rate_limit_event", rate_limit_info={"status": estado, "unifiedWindows": {
        "five_hour": {"utilization": sesion, "resetsAt": 1797000600},
        "seven_day": {"utilization": semana, "resetsAt": 1797462000}}})


def duerme():
    time.sleep(300)


caso = os.environ["CHARO_FALSO"]
guion = {"args": sys.argv[1:], "cwd": os.getcwd(), "mensaje": sys.stdin.read(),
         "carpeta": sorted(os.listdir())}
for i, a in enumerate(sys.argv):
    if a == "--mcp-config":
        guion["mcp"] = json.load(open(sys.argv[i + 1]))
        nav = guion["mcp"]["mcpServers"].get("navegador")
        if nav:
            guion["pw"] = json.load(open(nav["args"][nav["args"].index("--config") + 1]))
with open(os.environ["CHARO_FALSO_ARGS"], "w") as f:
    json.dump(guion, f)

if caso in ("herramienta-de-mas", "uso-95", "semana-95", "eterno"):
    hijo = subprocess.Popen(["sleep", "300"])
    with open(os.environ["CHARO_FALSO_ARGS"] + ".hijo", "w") as f:
        f.write(str(hijo.pid))

if caso == "revienta":
    print("se ha roto", file=sys.stderr)
    sys.exit(1)
if caso == "frase":
    print("  Para ser darle al tecladito, no está mal.  ")
    sys.exit(0)
tools = HERRAMIENTAS + (["Bash"] if caso == "herramienta-de-mas" else [])
if caso == "sin-libreta":
    tools = HERRAMIENTAS[:3]
print("una línea que no es json", flush=True)
di(type="system", subtype="init", tools=tools)
if caso in ("herramienta-de-mas", "sin-libreta"):
    duerme()
limite(0.42, 0.54)
if caso == "uso-95":
    limite(0.95)
    duerme()
if caso == "semana-95":
    limite(0.10, 0.95)
    duerme()
if caso == "rechazado":
    limite(0.80, estado="rejected")
    di(type="result", subtype="success", is_error=True, result="límite")
    sys.exit(1)
if caso == "eterno":
    duerme()
if caso == "error":
    di(type="result", subtype="error_during_execution", is_error=True, result="vaya")
    sys.exit(1)
di(type="result", subtype="success", is_error=False, result="adiós")
