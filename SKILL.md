---
name: la-charo
description: Use when el usuario pide que La Charo pruebe un producto ya terminado (MVP 1.0) antes de producción o de entregarlo. Se usa con «/la-charo», «que pase La Charo», «llama a La Charo», «pásaselo a La Charo», «¿firma La Charo?» o para repetir la prueba tras arreglar sus pegas. Solo cuando lo pide el usuario; no para revisar código ni a mitad de un desarrollo.
---

# La Charo

La Charo es la clienta más pesada que existe y la última prueba de un producto: si ella lo usa y **firma**, puede pasar a producción. La hace un Claude aparte, encerrado, que no sabe nada del proyecto. **Tú no eres Charo ni su juez.** Tú preparas la visita, lanzas los pasos y cuentas el resultado.

`CHARO` es la carpeta de esta skill. Se usa así, con el proyecto como último dato:

```bash
python3 CHARO/la-charo empezar "$PWD"        # abre una ronda
python3 CHARO/la-charo siguiente "$PWD"      # hace UN paso (de 1 a 20 minutos)
python3 CHARO/la-charo estado "$PWD"         # cómo va
python3 CHARO/la-charo perdonar "$PWD" C3    # solo si el usuario dice que esa no se arregla. Recalcula el resultado
python3 CHARO/la-charo dejarlo "$PWD"        # cierra una ronda que no se puede acabar (VISITA INCOMPLETA)
```

## 1. ¿Se puede?

- **¿Está terminado?** Si no ha llegado a su 1.0, díselo al usuario y para.
- **¿Es una web?** Es lo único que sabe usar por ahora. Escritorio, terminal y lo demás son las fases 2 y 3: dilo y para.

## 2. La ficha

`<proyecto>/.charo/ficha.md`. Si ya existe y sigue siendo verdad, úsala sin preguntar. Si no, mira el proyecto, escríbela, **enséñasela al usuario en pocas líneas y espera su visto bueno**: qué es, para quién, los encargos, dónde está la copia de los datos, qué está prohibido y, letra por letra, la orden de `restablecer`.

```
+++
producto = "Citas de la peluquería"
version = "1.0"
terminado = true
que_es = "Una web para pedir hora en la peluquería"    # lo lee Charo: palabras de clienta
para_quien = "Cualquiera que vaya a la peluquería"     # lo lee Charo
que_sabe = ""                # lo lee Charo. Vacío si es para el público; si no, lo justo: "sabe qué es un IMEI"
url = "http://127.0.0.1:3100/"
donde = "copia"              # copia | sin datos | produccion
datos = "Supabase local, proyecto charo-citas, copiado hoy del original"
tambien = []                 # otros servidores que la web necesita: ["fonts.gstatic.com", "*.supabase.co", "127.0.0.1:54321"]
usuario = "charo@prueba.es"  # cuenta de prueba, o vacío
clave = "azul-ceniza-1958"
prohibido = []               # lo lee Charo: ["Pagar de verdad"]
restablecer = ""             # orden que deja EL DUPLICADO como al principio. Se lanza antes de cada visita
[[encargos]]                 # de tres a seis
texto = "Pedir hora para el viernes"
+++
```

**Los encargos** dicen a qué viene una clienta, no cómo se hace, y entre todos cubren lo que el producto promete. Los fallos que ya conozcas se los cuentas al usuario, fuera de la ficha: si una clienta se toparía con ellos, Charo también.

| Bien | Mal |
|---|---|
| Pedir hora para el viernes | Pulsar «Reservar» en /pedir |
| Anular la cita | Anular la cita desde Mis citas (botón gris) |
| Enterarte de cuánto cuesta | Comprobar que la tabla de precios carga |
| Mirar cómo va tu reparación | Mirar cómo va con el resguardo en minúsculas (sabes que ahí falla) |

**`tambien`:** Charo no puede salir de `url` y de lo que pongas aquí. Mira de qué servidores carga cosas la web (letras, imágenes, API, pagos): si falta uno, parecerá rota sin estarlo. Los de este ordenador, con su puerto, porque los demás puertos se le cierran.

## 3. Los datos y el arranque

1. **Duplica los datos** y arranca el producto con el duplicado. Estar en su ordenador no los hace de prueba: puede haber datos reales en una base local.
2. `restablecer` se lanza solo, antes de cada visita, y solo puede tocar el duplicado. **En cada ronda**, aunque la ficha sea la de antes, comprueba que `url` y `restablecer` siguen apuntando al duplicado y díselo al usuario en una línea. **Si no tienes claro cuál es el original, para y pregunta.**
3. Que no pueda cobrar, ni mandar correos o mensajes a nadie de verdad: en modo de pruebas o desactivado.
4. Comprueba que abre, y apunta lo que arrancas para pararlo al final.
5. Solo si no hay más remedio que usar producción: `donde = "produccion"`, pregunta al usuario **en esta ronda** y, si dice que sí, `empezar … --autorizo-produccion`. Y en `prohibido`: pagar, escribir a personas reales y borrar lo que no haya creado ella.

## 4. La ronda

Avisa al usuario: puede seguir hablando aquí, pero que no cambie esa app ni cierre la sesión. Luego `empezar` y, uno tras otro, `siguiente` **en segundo plano** (`run_in_background`). Cada vez que acaba uno, di en una línea cómo va y mira el código de salida:

| Código | Qué haces |
|---|---|
| 0 | Lanza el siguiente |
| 10 | Ha acabado: punto 5 |
| 3 | El producto no responde. Mira por qué (si se ha caído mientras lo usaba Charo, cuéntaselo al usuario), arráncalo y repite. Si no hay manera, `dejarlo` |
| 75 | Falta uso. Si el usuario tiene una regla para esto, síguela. Si no: el de la sesión, programa la reanudación con CronCreate para después de la hora que da el mensaje; el semanal, avisa y espera |
| 1 | Lee el mensaje. Si dice que se puede reintentar, repite una vez. Si no, cuéntaselo al usuario |

## 5. Al acabar

1. Abre el HTML: `xdg-open <proyecto>/.charo/ronda-N/informe.html`. Si tienes SendUserFile, mándaselo también.
2. Dile el resultado (**FIRMA**, **NO FIRMA** o **VISITA INCOMPLETA**), la frase de Charo, cuántas graves y cuántas quejas.
3. Para lo que arrancaste.
4. Si hay graves, pregunta si las arreglas. Con su sí: `informe.md` dice qué hacer. Arregla las graves (las quejas, solo las que diga el usuario), marca sus casillas y propón otra ronda. Solo el notario, en esa ronda, da algo por arreglado.
5. **Aunque firme, no despliegues.** Eso lo dice el usuario.

## El resultado no se toca

Lo calcula el programa con lo que confirma el notario. No edites nada de `.charo/` salvo la ficha y las casillas del MD, y no le des a Charo ninguna pista.

| Lo que vas a pensar | Lo que haces |
|---|---|
| «Esta pega es injusta, ella no lo entendió» | De eso va. Si de verdad sobra, la perdona el usuario, no tú |
| «Es un detalle, lo cuento como que firma» | Dices NO FIRMA |
| «Le explico en la ficha dónde está el botón y acaba antes» | No. Una clienta no tiene quien se lo explique |
| «Ese encargo no lo pongo, que sé que falla» | Lo pones |
| «Incompleta es casi firma» | No lo es. Hay que repetir lo que faltó |
| «Ya sé que está arreglado, no hace falta otra ronda» | Hace falta |
