# Calibrado de La Charo

Rondas de verdad contra las webs de mentira de `pruebas/web/`, con `pruebas/aceptacion.py`. La mala tiene tres fallos a propósito; la buena es la misma, arreglada.

## Prueba final: seis de seis (2026-12-11, commit `bd460a9`)

| Pareja | Web | Resultado | Graves | Quejas | Tardó |
|---|---|---|---|---|---|
| 3 | mala, ronda 1 | NO FIRMA ✓ los tres fallos | 4 | 0 | 8 min |
| 3 | buena, ronda 2 | FIRMA ✓ arregladas 4 de 4 | 0 | 4 | 7 min |
| 4 | mala, ronda 1 | NO FIRMA ✓ los tres fallos | 3 | 3 | 7 min |
| 4 | buena, ronda 2 | FIRMA ✓ arregladas 5 de 6 | 0 | 2 | 6 min |
| 5 | mala, ronda 1 | NO FIRMA ✓ los tres fallos | 5 | 2 | 10 min |
| 5 | buena, ronda 2 | FIRMA ✓ arregladas 6 de 7 | 0 | 2 | 6 min |

Las que no se dieron por arregladas eran una queja que sigue en la web buena: al volver atrás, el formulario de alta sale vacío. Charo la da por seria y el notario la baja siempre a queja, que es lo que tiene que pasar.

Cada ronda gasta entre un 4 y un 18 % de una sesión. Más, cuantas más graves tenga que repetir el notario.

## Antes de los arreglos de la revisión

Dos parejas más, también acertadas: mala NO FIRMA (8 y 9 min) y buena FIRMA (5 y 6 min). No cuentan para la prueba final, porque después se cambiaron cosas.
