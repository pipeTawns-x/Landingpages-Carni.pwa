# Ramas al día y entrega M16 · Carni-mvp

Objetivo: llevar el trabajo de `pruebas` a `practicas-ebac`, `frontend`, `backend` y `main`; cada rama lleva su propia documentación, y la entrega M16 sale en un mensaje del LMS con enlaces a `practicas-ebac`.
Por qué: el profesor revisa M16 en `practicas-ebac`, y las cinco ramas tienen que mostrar cómo se reparte el trabajo por departamento, con ayuda de agentes.
Base: `pruebas` 99ec75bc. Pruebas: Django (`manage.py test`, SQLite en memoria) y el CI de GitHub.

## Criterios de aceptación

- El CI de GitHub («Carni CI») queda en verde en `pruebas`. Hoy falla en «Run the test suite» con `DJANGO_SECRET_KEY is not set`.
- `practicas-ebac` contiene todo `pruebas` y una sección de M16 en tono educativo, que dice dónde se cumple cada punto del enunciado (vistas, `ventas.html`, URLs con nombre, pruebas).
- `pruebas` lleva documentación en tono informal.
- `frontend` y `backend` quedan al día con `pruebas`, cada una con su documentación de especialista.
- `main` explica la implementación real, sin mencionar prácticas ni el LMS.
- GitHub Pages tiene que mostrar la versión nueva. Bloqueo: ver «Fallas conocidas».
- Mensaje del LMS listo para copiar, solo con enlaces a `practicas-ebac` y solo con lo que pide la entrega.

## Qué NO hacer

- No se crean ramas ni PR que Eduardo no pidió. La única excepción es el PR a `main` desde la rama del worktree de la sesión.
- No se hace commit del trabajo del panel que está en curso en este worktree: `backend/panel/*`, `backend/inventory/*`, `backend/static/panel/*`, `backend/templates/panel/*`, `backend/ventas/templates/ventas/{inicio,tablero}.html`, `backend/ventas/views/tablero.py`, `odd/tasks/rediseno-moderno.md`, `odd/tasks/cierre-version-diciembre.md`, `.codex/`, `.agents/skills/`, `docs/design/mockups/` y `public/img/products-intro/`.
- Nada de `stash`, `reset --hard`, `checkout -- .` ni `clean` en `rama-pruebas`.
- No se toca el código de la web: Eduardo pidió «Ya no hagas más mejoras».
- No se crean archivos `.env.*` ni PDF.
- No se usa `--no-verify`.

## Archivos permitidos

- `backend/config/settings_test.py` (arreglo del CI).
- El `README.md` de cada rama.
- `docs/entrega-lms-m16.txt`, solo en `practicas-ebac`.
- Este documento.

## Tareas

| ID | Tarea | Ruta | Estado | Commit |
|---|---|---|---|---|
| T1 | Arreglar el CI: `settings_test.py` define la llave y el Postgres de relleno | inline | hecho; CI verde, run 48188505212 | d1bf4a0b |
| T2 | README de `pruebas` en tono informal | inline | hecho | 312eafc8 y el ajuste de agentes |
| T3 | Fusionar `pruebas` en `practicas-ebac`, más la sección educativa de M16 y el mensaje del LMS | merge inline; README delegado a carni-docs-curator (Haiku), en paralelo con T6 | hecho. El hook de merge mandó 3 archivos resueltos a GGA, ninguno de código. El segundo merge trae 840431f1. En local pasan las 2156 pruebas, y los 7 links del mensaje dan 200 | 447d89a1 y bf1829ed |
| T4 | `frontend` al día, más el README del especialista de frontend | delegada (carni-frontend-specialist, Sonnet), en paralelo con T5 | hecho; avance rápido en GitHub | 7deab3a3 |
| T5 | `backend` al día, más el README del especialista de backend | delegada (carni-node-backend-planner, Sonnet), en paralelo con T4 | hecho; avance rápido en GitHub | 4eff2f80 |
| T6 | `main`: merge, más README de producto y auditoría de menciones al curso | merge inline; README delegado a carni-docs-curator (Haiku) | hecho; sin los 31 archivos del curso, gitleaks limpio, CI verde (run 48245911047) | b0773c8f |
| T7 | GitHub Pages con la versión nueva: hace falta una copia estática de las páginas de Django | inline | hecho: `manage.py export_static_site` y `backend/scripts/export_static_site.sh`, 14 pruebas; deploy run 48245910955; todas las páginas dan 200 | 8466bdd3 |
| T8 | Netlify publica la misma copia estática, con base `/` | inline | hecho: las páginas de la tienda dan 200 y una ruta inexistente da 404 | 8466bdd3 |
| T9 | Manual de despliegue seguro | inline | hecho: `docs/despliegue.md` | 8466bdd3 |
| T10 | Agente para «pushé a main»: revisa los cambios y los dos despliegues | inline, mejora en el lugar de `devops-captain` | hecho | 840431f1 |
| T11 | `frontend` y `backend` con los últimos cuatro commits de `pruebas` | delegada (general-purpose, Sonnet), en paralelo con T3 | hecho. En ambas ramas el único conflicto fue `README.md`, y se quedó el de la rama. gitleaks no encontró nada. CI verde: run 48249752268 en `frontend`, run 48250764277 en `backend` | b377f00f y 078ebfaa |

## Comprobaciones

- Suite de Django sin variables del shell: `env -i PATH=/usr/bin:/bin .venv/bin/python manage.py test --parallel 1`.
- `ruff check` y `ruff format --check`.
- `gitleaks git --redact` antes de cada push.
- Después de cada push: «Carni CI» en GitHub y los enlaces del mensaje con `curl -I`.

## Fallas conocidas

- Resuelta con T7 y T8. Antes, GitHub Pages y Netlify construían `npm run build`. Desde f4141530 (2026-11-17) ese build ya no genera `index.html`, `products.html` ni `accessweb.html`: la tienda la sirve Django (`vite.config.js:31-35`). Si `main` recibe `pruebas` tal cual, Pages y Netlify se quedan sin portada. `main` todavía no tiene f4141530, y hoy Pages responde 200.

## Avance y evidencia

- L1 (2026-12-08, Eduardo, textual): «bueno y preparar mensajes con los links ya sabes tambien si lo recuerdas para esto haz los movimientos necesarios de la rama de pruebas a la rama practicas igual a main commitea y pushea actualiza todas las ramas ya sabes con la documentacion especializada en cada una de las ramas … haz esto y entregame el mensaje con los links para entrega para que el profesor pueda ver los cambios en la rama de practicas ebac e igual el como se a trabjado con las ramas por eso tambien quiero que actualices a maiin esto y por que para qu ein githu tabmien se pueda ver esta nueva version de la web no solo el deploy en vite si no tambien en github pages … e igual actualiza la documentacion y todoo ya sabes con la doc especializadas para la ramas -prcticas ebac - tono educativo -pruebas un tono infromal -frontend lo del frontend -backend lo del backend //ambos con su documentacion especializada como si fueran 2 expertos -main //este igual un 3er experto … entrega el mensjae solo incluye los links en practicas react y ya solo lo que cumpla con la entrega y nada mas enregamelo en el chat para copiar y pegar en la lms»
- L2 (Eduardo): «te equivocas solo piden los links del repo en los mensajes nada de un pdf». El enunciado guardado (Engram #2997) pide un PDF con el enlace y el código, pero la entrega la hace Eduardo y va solo con el mensaje.
- L3, T1: RED en el CI de GitHub, run de `pruebas` del 2026-12-08 22:12: `ImproperlyConfigured: DJANGO_SECRET_KEY is not set`. GREEN local: `env -i` + `manage.py test` → 2145 pruebas OK; ruff, todo en orden.
- L4 (Eduardo eligió «Add rule to AGENTS»): regla «Idioma del codigo» en `AGENTS.md`. En `pruebas` es el commit 5dd2864f, con gitleaks limpio y push hecho. En la copia de `practicas-ebac` va sin commit.
- L5, T3: el reintento del merge en `practicas-ebac` ya no falla por idioma. GGA (Haiku, 747 archivos) dio FAILED con otros tres hallazgos: el respaldo con flotantes en `src/lib/cotizarLinea.ts`, valores de relleno escritos en el código de una función sin nombre, y otro sobre documentar solo lo que existe (archivo listado: `backend/inventory/test_stock_rules.py`). Los hallazgos cambian en cada corrida. El hook no se salta.
- L6: pausa por la regla del 90. La ventana de 5 horas llegó a 88 % y se detuvo la segunda revisión de GGA. Se retoma así:
  1. Correr `gga run` en la copia, guardando la salida completa.
  2. Arreglar en `pruebas` los hallazgos reales.
  3. Volver a fusionar `pruebas` hasta la punta actual: el merge preparado parte de 312eafc8.
  4. Hacer el commit y el push a `practicas-ebac`.
  5. Comprobar que los links den 200.
  Hoy `origin/practicas-ebac` solo tiene el README viejo, así que el mensaje del LMS no se pega todavía.
- L7, T6: en la copia de `main` siguen `README.md` y `AGENTS.md` como no fusionados en el índice: los archivos ya están resueltos, pero falta el `git add`. Sigue sin commit ni push.
- L8 (2026-12-09, Eduardo, textual):
  - «Primero entregame el link para compartirle a compita, igual pues por GitHub page para que la pueda ver. Así que corre todos los comandos y ya».
  - «Ah, sí, cierto, Netlify. Pues arréglalo, o sea, públicalo y arréglalo. Y también deja ahí un manual para que cuando volvamos a mejorar otra cosa de la web y se tenga que volver a desplegar, pues se despliegue de manera segura».
  - «un agente para que también pues se encargue tanto de desplegar en Netlify como de desplegar en GitHub Page para que el despliegue sea en ambos y no se rompa».
  De estas tres peticiones nacieron T8, T9 y T10.
- L9: el hook de merge no estaba instalado. Eduardo lo copió el 2026-12-09, y `grep -c` dio 2. El guard bloquea `core.hooksPath`, y no se usó. Con el hook, el commit de `main` mandó a GGA solo `AGENTS.md` y `README.md`.
- L10 (2026-12-09, Eduardo, textual): «Arregla las ramas, pushea todo lo que tengas que hacer, déjame listo esa web ya pusheada … ¿Dónde está un agente trabajando en la práctica, subiendo, pusheando lo que se necesita para el main? ¿Dónde está otro agente pusheando y subiendo lo que se necesita para prácticas evac?».
  - Por eso T11 va delegada, en paralelo con T3.
  - En T3, las 13 referencias de línea de la tabla M16 del README de `practicas-ebac` se comprobaron contra el código fusionado.
