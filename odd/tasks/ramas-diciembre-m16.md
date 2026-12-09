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
| T3 | Fusionar `pruebas` en `practicas-ebac`, más la sección educativa de M16 y el mensaje del LMS | merge inline; README delegado a carni-docs-curator (Haiku), en paralelo con T6 | en curso | |
| T4 | `frontend` al día, más el README del especialista de frontend | delegada (carni-frontend-specialist, Sonnet), en paralelo con T5 | hecho; avance rápido en GitHub | 7deab3a3 |
| T5 | `backend` al día, más el README del especialista de backend | delegada (carni-node-backend-planner, Sonnet), en paralelo con T4 | hecho; avance rápido en GitHub | 4eff2f80 |
| T6 | `main`: merge, más README de producto y auditoría de menciones al curso | merge inline; README delegado a carni-docs-curator (Haiku) | preparado en una copia aparte, sin subir | |
| T7 | GitHub Pages con la versión nueva: hace falta una copia estática de las páginas de Django | pendiente; se sube a `main` solo cuando esté lista | pendiente | |

## Comprobaciones

- Suite de Django sin variables del shell: `env -i PATH=/usr/bin:/bin .venv/bin/python manage.py test --parallel 1`.
- `ruff check` y `ruff format --check`.
- `gitleaks git --redact` antes de cada push.
- Después de cada push: «Carni CI» en GitHub y los enlaces del mensaje con `curl -I`.

## Fallas conocidas

- GitHub Pages y Netlify construyen `npm run build`. Desde f4141530 (2026-11-17) ese build ya no genera `index.html`, `products.html` ni `accessweb.html`: la tienda la sirve Django (`vite.config.js:31-35`). Si `main` recibe `pruebas` tal cual, Pages y Netlify se quedan sin portada. `main` todavía no tiene f4141530, y hoy Pages responde 200.

## Avance y evidencia

- L1 (2026-12-08, Eduardo, textual): «bueno y preparar mensajes con los links ya sabes tambien si lo recuerdas para esto haz los movimientos necesarios de la rama de pruebas a la rama practicas igual a main commitea y pushea actualiza todas las ramas ya sabes con la documentacion especializada en cada una de las ramas … haz esto y entregame el mensaje con los links para entrega para que el profesor pueda ver los cambios en la rama de practicas ebac e igual el como se a trabjado con las ramas por eso tambien quiero que actualices a maiin esto y por que para qu ein githu tabmien se pueda ver esta nueva version de la web no solo el deploy en vite si no tambien en github pages … e igual actualiza la documentacion y todoo ya sabes con la doc especializadas para la ramas -prcticas ebac - tono educativo -pruebas un tono infromal -frontend lo del frontend -backend lo del backend //ambos con su documentacion especializada como si fueran 2 expertos -main //este igual un 3er experto … entrega el mensjae solo incluye los links en practicas react y ya solo lo que cumpla con la entrega y nada mas enregamelo en el chat para copiar y pegar en la lms»
- L2 (Eduardo): «te equivocas solo piden los links del repo en los mensajes nada de un pdf». El enunciado guardado (Engram #2997) pide un PDF con el enlace y el código, pero la entrega la hace Eduardo y va solo con el mensaje.
- L3, T1: RED en el CI de GitHub, run de `pruebas` del 2026-12-08 22:12: `ImproperlyConfigured: DJANGO_SECRET_KEY is not set`. GREEN local: `env -i` + `manage.py test` → 2145 pruebas OK; ruff, todo en orden.
