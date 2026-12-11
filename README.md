# 👵 La Charo

Una **skill para [Claude Code](https://claude.com/claude-code)** que hace de la clienta más pesada que existe y prueba tu web antes de que salga a producción. Si ella es capaz de usarla y **firma**, es un buen producto.

<p align="center">
  <img src="docs/img/no-firma.png" alt="Hoja de reclamaciones de La Charo con el sello NO FIRMA, los encargos que no consiguió y la captura del primer fallo con un círculo rojo" width="720">
</p>

## ✨ Qué hace

Rosario «Charo» Cifuentes tiene 68 años, el pelo azul y un nieto ingeniero que *«te lo hace en una tarde y gratis»*. No lee nada, pulsa tres veces, escribe el teléfono con espacios, lo deja todo a medias porque la llama su hija y desconfía de los precios.

La hace **un Claude aparte y encerrado**: no ve tu código, ni tus archivos, ni la conversación. Solo tiene un navegador. Por eso encuentra lo que tú ya no ves.

Una ronda son cuatro pasos:

1. **La ficha.** Tu sesión te enseña a qué vendría Charo (*«pedir hora para el viernes»*) y le das el visto bueno.
2. **Tres visitas**, sin recordar las anteriores:

   | Visita | Qué hace |
   |--------|----------|
   | *«Que yo de esto sé»* | Entra en el ordenador sin leer nada, segurísima |
   | *«Espera, que me llama mi hija»* | En el móvil y con prisas: pulsa dos veces, lo deja a medias, da atrás |
   | *«Pues ahora ya no lo quiero»* | Cambia de idea, anula, escribe cosas raras y desconfía de todo |

3. **El notario.** Otro Claude, sin personaje, repite cada pega grave. La que no vuelve a pasar no cuenta.
4. **El resultado**, que lo calcula un programa: ni Charo ni tu sesión opinan.

## ✍️ Cuándo firma

| Resultado | Qué significa |
|-----------|---------------|
| **FIRMA** | Ha probado todo y no hay nada grave |
| **NO FIRMA** | Hay al menos una pega grave confirmada |
| **VISITA INCOMPLETA** | Algo se quedó sin probar. No cuenta como firma |

Es **grave** si no consigue hacer lo que venía a hacer, si algo se rompe, se duplica o se pierde, o si no se entera de qué ha pasado. Todo lo demás son **quejas**: salen en el informe y tú decides.

## 📄 Los informes

Cada ronda deja dos en `.charo/ronda-N/` de tu proyecto:

- **`informe.html`**, para ti: una hoja de reclamaciones con capturas y círculos rojos. Es un solo archivo y se abre sin internet.
- **`informe.md`**, para Claude Code: sin chistes, con los pasos, lo que pasa, lo que debería pasar y pistas técnicas. Con eso lo arregla.

En la ronda siguiente se comprueba primero si lo de antes está arreglado.

## 🚀 Cómo se invoca

- Con el comando: **`/la-charo`**
- En lenguaje natural: *«que pase La Charo»*, *«llama a La Charo»*, *«pásaselo a La Charo»*…

Se lanza desde la misma sesión en la que trabajas y tarda unos 10 minutos. Mientras, no cambies la app ni cierres la sesión. Solo viene cuando la llamas.

## 📦 Instalación

Copia esta carpeta en tu directorio de skills de Claude Code:

```bash
git clone https://github.com/Riiuk/la-charo-skill.git ~/.claude/skills/la-charo
```

Luego recarga las skills (`/reload-skills`) o reinicia la sesión. La skill queda disponible en **todos** tus proyectos.

Hace falta:

- **Linux** o **macOS** (en Windows, dentro de WSL). Está probada en Linux.
- **Python 3.12** o más nuevo, sin librerías.
- **[pnpm](https://pnpm.io/es/installation)**, para el [navegador de Playwright](https://github.com/microsoft/playwright-mcp) (se descarga solo).
- **Google Chrome**.

## ⚠️ Antes de usarla

- **Rompe de verdad.** Trabaja siempre sobre un duplicado de los datos. La skill lo pide y, si no está claro cuál es el original, se para.
- **Gasta de tu plan de Claude.** En las pruebas, entre un 4 y un 18 % de una sesión por ronda. Las visitas usan Sonnet.
- **De momento solo prueba webs.** Las apps de escritorio vendrán después.

## 🗂️ Estructura

```
la-charo/
├── SKILL.md       # Lo que hace tu sesión: la ficha, lanzar la ronda y contar el resultado
├── la-charo       # El programa: empezar, siguiente, estado, perdonar y dejarlo
├── charo/         # Cómo se la encierra, cómo va la ronda y cómo se decide si firma
├── personaje/     # Quién es Charo, sus tres visitas, el notario y el secretario
├── plantilla/     # La hoja de reclamaciones
├── pruebas/       # Pruebas, y dos webs de mentira para comprobar que Charo acierta
└── docs/          # Cómo le ha ido en las pruebas
```

Las pruebas rápidas no gastan nada: `python3 -m unittest discover -s pruebas -t .`

Las de verdad sí: `python3 pruebas/aceptacion.py mala` (no debe firmar) y `python3 pruebas/aceptacion.py buena` (debe firmar).

## ⚖️ Licencia

Copyright © 2026 Santiago Fuentes ([@Riiuk](https://github.com/Riiuk))

Distribuida bajo la licencia **[GNU GPL-3.0](LICENSE)**. Eres libre de usar, estudiar, modificar y redistribuir esta skill; si distribuyes una versión modificada, debes publicar tu código bajo la misma licencia GPL-3.0.

Las letras del informe (Atkinson Hyperlegible Next, Archivo y Playwrite ES) llevan la licencia OFL, incluida en `plantilla/fuentes/`.
