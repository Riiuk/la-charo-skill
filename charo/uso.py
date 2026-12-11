"""Cuánto uso de la cuenta se lleva gastado."""

import json
import time
from dataclasses import dataclass
from pathlib import Path

NO_EMPEZAR = 88
PARAR = 94
CADUCA = 15 * 60


@dataclass(frozen=True)
class Uso:
    sesion: float
    semana: float
    reinicia: int
    cuando: float = 0.0

    @property
    def maximo(self) -> float:
        return max(self.sesion, self.semana)


def leer(ruta: Path | None = None, ahora: float | None = None) -> Uso | None:
    """Lo que haya apuntado la barra de estado, si el usuario la tiene. None si falta, está roto o es viejo."""
    ruta = ruta or Path.home() / ".claude" / "uso-sesion.json"
    ahora = time.time() if ahora is None else ahora
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        cinco, siete = datos["limites"]["five_hour"], datos["limites"].get("seven_day") or {}
        uso = Uso(cinco["used_percentage"], siete.get("used_percentage", 0), cinco["resets_at"], datos["ts"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return uso if ahora - uso.cuando <= CADUCA else None
