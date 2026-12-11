# La Charo

La clienta más pesada que existe prueba tus productos antes de que salgan a producción. Es una skill de Claude Code: en cualquier proyecto terminado, escribe `/la-charo`.

1. **La ficha.** Claude te enseña a qué vendría Charo («pedir hora para el viernes») y le das el visto bueno.
2. **Tres visitas.** Un Claude aparte, que no puede ver tu código, usa la web como la usaría ella: sin leer, con prisas desde el móvil y cambiando de idea.
3. **El notario** repite las pegas graves. Las que no vuelven a pasar no cuentan.
4. **El resultado:** FIRMA, NO FIRMA o VISITA INCOMPLETA, con una hoja de reclamaciones en HTML para ti y un MD para que Claude lo arregle. Se guardan en `.charo/ronda-N/` de cada proyecto.

No firma si no consigue hacer lo que venía a hacer, si algo se rompe, se duplica o se pierde, o si no se entera de qué ha pasado. Lo demás son quejas, y tú decides.

De momento solo prueba webs. Las apps de escritorio son la fase 2.

## Cómo está hecho

- Diseño: [docs/superpowers/specs/2026-12-11-la-charo-design.md](docs/superpowers/specs/2026-12-11-la-charo-design.md)
- `SKILL.md`: lo que hace la sesión. `personaje/`: quién es Charo, sus visitas y el notario. `charo/`: el programa. `plantilla/`: el informe.
- Pruebas rápidas, sin gastar uso: `python3 -m unittest discover -s pruebas -t .`
- Prueba de verdad, que sí gasta: `python3 pruebas/aceptacion.py mala` y `buena`.

Letras del informe con licencia OFL, en `plantilla/fuentes/`.
