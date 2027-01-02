# Trabajadores, perfil de la clienta y entrada con código

Pedido de Eduardo del 2026-12-30, textual en Engram #4405 (léelo completo antes de escribir). Rama `practicas-ebac`, sin ramas nuevas. Un solo orquestador hace los commits: el chat «pairprograming carnimvp». Pruebas: Django con `docker compose run pruebas`, Jest y TypeScript dentro de `carni-panel`.

## Lo que se construye

1. **Tablero de quien trabaja**: el mismo kanban del panel, con solo sus pedidos y solo sus etapas.
   - Carnicero: Por tomar → En preparación → Listo (para recoger o para envío).
   - Repartidor del día: Listo para ruta → En ruta → Entregado.
   - La administradora sigue viendo las cinco: Pagado, En preparación, Listo, En camino, Entregado.
   - Se mueve con el botón, arrastrando, o deslizando la tarjeta en el celular.
2. **Vista «Trabajadores»** (antes Productividad): alta y baja, cómo va cada quien y un switch «Reparte hoy».
3. **Perfil de la clienta** con nivel de diseño: foto, tarjeta 3D de su nivel, compras, puntos, direcciones.
4. **Su foto en la web**: el icono de cuenta se vuelve su foto con su nombre; en el menú, una tarjeta con foto, nombre y zona, arriba de Categorías.
5. **Mensajes de riesgo en el Asistente**: lista tipo WhatsApp, etiqueta, detalle con hora y zona, y «Negar el acceso».
6. **Entrar y registrarse con código** por correo (Mailpit) y por SMS (Twilio), con captcha.
7. **Una sola aplicación en Docker**: tienda, correo y login se prenden y se apagan juntos.

**Pedido y todavía sin construir** (no se dijo a tiempo; lo señaló la revisión del 31 de diciembre): los dos agentes de Artex, el que ataca y el que protege; mover los pedidos desde WhatsApp; y el estado «cerca de la ubicación» para quien reparte.

## Quién toca qué (superficies que no se cruzan)

| Chat | Archivos suyos |
|---|---|
| Orquestador | `src/components/TableroDeTrabajo/**`, `src/panel/**`, `backend/panel/**`, `backend/templates/panel/**`, `backend/cuentas/{models,equipo,identidad,sesion}.py` y sus migraciones, `backend/api/views/trabajo.py`, `backend/api/urls.py`, `backend/asistente/**`, `backend/ventas/productividad.py`, `AGENTS.md`, este documento |
| Perfil de la clienta | `src/cuenta/**`, `src/ui/site-shell.ts` y su prueba, `css/components/{mi-cuenta,site-shell}.css`, `backend/ventas/templates/ventas/parciales/_cabecera.html`, `backend/cuentas/foto.py`, `backend/api/views/{cuenta,foto}.py` y sus pruebas |
| Entrada con código | `src/acceso/**`, `backend/static/ventas/acceso.js`, `backend/ventas/views/acceso.py`, `backend/ventas/templates/ventas/acceso.html` y su CSS, `backend/ventas/tests_js/**`, `supabase/config.toml`, `supabase/templates/**`, `.devcontainer/docker-compose.yml`, `backend/config/**` |

Si un chat necesita un archivo de otro, no lo toca: lo pide al orquestador con el cambio exacto.

## Acuerdos entre las piezas

- `GET /api/v1/cuenta/` agrega `foto` (`"/api/v1/cuenta/foto/?v=…"` o `null`), `ubicacion` (colonia o ciudad de su dirección, nunca la calle, o `null`) y `papel` (`"carnicero"`, `"repartidor"` o `null`).
- `PUT /api/v1/cuenta/foto/` recibe la imagen ya recortada en el navegador; `DELETE` la quita; `GET` la entrega solo a su dueña.
- `MiCuenta.tsx` importa `Trabajo` de `@src/components/TableroDeTrabajo/Trabajo` y, en esa sección, el marco lleva `data-ancho="tablero"` y ocupa toda la pantalla. `#trabajo` en la dirección la abre directo.
- El HTML de las páginas no lleva nombre ni foto (se guardan para verse sin internet): los pone el navegador con la respuesta de la API.
- Una cuenta bloqueada recibe 403 al abrir la sesión, con el texto «Esta cuenta está suspendida. Escríbenos por WhatsApp.».

## Bitácora

- 2026-12-31 00:10. En el LMS, SQL son 5 módulos y SQL avanzado 4: ocho entregas, ya hechas (`docs/entregas/sql/`). No se repiten.
- Referencias elegidas en 21st.dev (licencia MIT, vistas una por una): kanban `uvain/kanban-board` y `rmahammad/kanban-card-movement`; perfil `klyv-ui/profile-card` e `isaiahbjork/profile-card`; menú `kuratlielia/user-menu`; tarjeta 3D `tom_ui/tilt-card`; mensajes `uvain/access-request-inbox` e `infiniterraetincelle/support-inbox`; código `ddoemonn/otp-input`; switch `educalvolpz/animated-toggle`.
- 2026-12-31 00:20. Diseño del tablero de trabajo (orquestador):
  - `cuentas.Trabajador` gana `reparte` y `reparte_desde`; `papel` sale de ahí. `cuentas.CuentaBloqueada` guarda cuenta, motivo, cuándo y quién.
  - `ventas.OrderAssignment` sigue diciendo quién prepara; `ventas.OrderRoute` (nueva) dice quién lo lleva: pedido único, persona, salida y entrega.
  - `ventas/avance.py` reúne lo que hoy hace `pedido_mover` después de validar (estado, asignación, puntos); lo usan el panel y la API, para que las reglas vivan en un solo lugar.
  - `GET /api/v1/trabajo/tablero/` → `{papel, columnas: [{id, titulo, corto}], pedidos: {columna: [...]}, movimientos}`; `POST /api/v1/trabajo/pedidos/<uuid>/mover/` con `{a, codigo?}`. 404 si el pedido no es suyo ni está libre, 409 si alguien ya lo tomó, 422 si esa etapa no le toca.
  - Tomar es atómico: el primero gana. Nunca lleva dinero. Dirección completa y teléfono solo en ruta y solo para quien lo lleva.
  - «Entregado» del repartidor pasa por `ventas.delivery.redeem` (código de la clienta, cinco intentos).

### 2026-12-31 00:40 · pause at 95 % of the 5-hour window (resets 04:40)
Written, nothing committed:
- Worker's board: server (`cuentas/tablero.py`, `ventas/avance.py`, API) and React (`src/components/TableroDeTrabajo/**`, 10 tests OK). Not looked at on a screen yet.
- Trabajadores: `/panel/trabajadores/` with the switch, sign-up and removal; Ajustes → Equipo is gone; Productividad answers 301.
- Mensajes de riesgo in the Asistente: `asistente/resumen.py`, `asistente/views.py` (revisada, negar, devolver), `panel/parciales/riesgo.html`, `static/panel/riesgo.css`, `VisitaCerrada` (0003), `panel/test_riesgo.py`.
- Outside readers: `public/robots.txt`, `config/lectores.py` (403 by name), 120 pages a minute, signed pass of our reader (`ventas/lectores.py`).
- Example store: Luis delivers (4th sample account), team, routes, messages of risk; `/acceso/?suspendida=1`.
Next, in this order:
1. Re-run `panel.test_riesgo api.tests.test_permisos panel.test_preview_seed config panel ventas`, then Jest in two shards.
2. Connect: `src/cuenta/__tests__/secciones.test.tsx` still describes the old Trabajo; then drop `useTrabajo` and `src/cuenta/secciones/Trabajo.tsx`.
3. Build (`construye.sh carni-final 8046`) and look at 1280 and 390 px: board of Beto and of Luis, Trabajadores, Asistente#riesgo, Mi cuenta.
4. Check the profile chat's diff; resume the code chat (it wrote nothing); it must know `config/settings.py` has DISALLOWED_USER_AGENTS and `acceso.html` the suspended notice.
5. Stripe name in the root `.env`, test payment; docs (AGENTS.md, README 1584); GGA commits; gitleaks; push; store on 8000; three tabs in Brave.

### 2026-12-31 04:42 · how the orders are handed out
Eduardo, word for word in Engram #4427; the part that decides: «tenemos 4 pedidos y tenemos 3 carniceros […] va a asignar los primeros 3 a los 3 carniceros, y el primero que se desocupe le asigna el 4º pedido»; «2 carniceros nunca van a poder agarrar un mismo pedido […] que agarre el más rápido, y el segundo pues se le recargue la web y le aparezcan las otras opciones que están disponibles»; «todas esas métricas nos van a servir a los administradores para tomar decisiones, por ejemplo, en bonos».
- A rule in Django (`cuentas/turnos.py`), not a model of AI: the same orders and people always give the same answer. For WhatsApp he asked for a model of AI: that stays open. It runs when a board is read and when an order moves.
- Two ways, chosen by the owner in Trabajadores: automatic (default) and each one takes theirs. In automatic nobody jumps the line; in the other one a refusal (409) brings the board with what is left.
- Here means the board asked in the last 15 minutes. What the store dealt and was not started goes to another when its person leaves; what they started, took by hand or the owner gave them stays.
- An order with its refund under way is neither dealt nor counted as something in hand: it would hold that person's turn.
- Evidence: `api.tests.test_turnos` and `test_tablero`, 36 OK on SQLite and on Postgres 17 (three of them with eight and six threads at the same moment, which only Postgres can show). Jest `src/components/TableroDeTrabajo` 13 OK.

### 2026-12-31 05:10 · seen on the screen, nothing committed yet
- Race with two real browsers (Beto and Marta press order 2 at once): Marta keeps it, Beto reads «Ya lo tomó Marta.» and gets 3 and 9. In automatic, Beto finishes 4 and reads «Te tocó el 3.».
- Looked at 1280 and 390 px: both boards, Trabajadores, Mensajes de riesgo with its sheet, Pedidos of the panel, profile, header and menu. No cut text, no sideways scroll.
- The limit of pages a minute (`STORE_PAGES_PER_MINUTE`, 120) stopped the static copy of the store: the exporter now carries the pass of our reader.
- The root `.env` has the name `STRIPE_SECRET_KEY` (line 6; the other lines did not change). Nothing reads that file yet: the keys go to a process by name, never printed.
- The example store builds its data again when the file is missing or empty (`.devcontainer/tienda.sh`).
- Tests of the touched parts: 621 OK in five parts; the only failure is `cuentas.tests.test_supabase_config` (the mail now carries a code), which belongs to the sign-in chat.
Next:
1. Full Django (`partes.sh 5`, one container, five processes) and Jest in two shards, `ts:check`.
2. When the sign-in chat ends: check its diff and screens; ask for the 403 text of a suspended account and `test_supabase_config`.
3. Stripe in test mode in the example store: `settings_preview` uses the real test key when `carni.sh` hands it over (only `sk_test_`), with the secret of `stripe listen`; pay with the published test card; see the order born, dealt and refunded.
4. Commits by path through GGA, in this order: worker's board and turns; Trabajadores; risk messages; readers from outside; profile and photo; sign-in with a code and one Docker app; docs. gitleaks. Push `practicas-ebac` (two docs commits were already waiting).
5. His store on 8000 (copy `/datos` first) and the tabs in his Brave: Carla, Beto, Marta, Luis, the owner.

### 2026-12-31 05:10 · the reviewer of the commits is signed out
- Full Django: 3,551 tests in five parts, 3 failures, all of the sign-in chat (`test_acceso_page` ×2, `test_supabase_config`). React: 844 OK. Types: only the 5 old errors.
- `git commit` stops: GGA asks Claude and its login ended. Only Eduardo can run `claude auth login`. Never `--no-verify`. The first commit is staged and its message is in the scratchpad (`commits/1.txt`); the order of the rest is in the entry above, with Trabajadores and the risk messages in one commit because they share `panel/views_secciones.py` and `api/tests/test_permisos.py`.
- Everything that does not need a commit goes on: the sign-in chat, Stripe in test mode, his store on 8000 and the tabs.

### 2026-12-31 05:15 · Stripe in the example store, design (to write when the sign-in chat ends)
- The test key answers: test mode, MX, pesos, no sessions yet.
- One `.env` for the project: the one in the root of the main checkout, also from a worktree. `carni.sh` takes from it only the names it needs (`sed -n 's/^NAME=//p'`), never `docker compose --env-file`: line 10 is a value without a name and Compose could print it in its error.
- `carni.sh prender`: with a `sk_test_` key and the Stripe CLI, `CARNI_STRIPE_KEY` and `CARNI_STRIPE_WEBHOOK_SECRET` (from `stripe listen --print-secret`) go to the `tienda` service, and `stripe listen` forwards `checkout.session.*` and `refund.*` to `/checkout/pagos/stripe/webhook/` (check the prefix in `config/urls.py`); `apagar` stops it. A live key is never taken; without key or CLI, the simulated provider stays.
- `config/settings_preview.py`: `CARNI_STRIPE_TEST`; `config/urls_preview.py` installs the fake provider only without it. One test for each case in `config/test_preview.py`.
- Real check: buy as Carla, pay with the published test card, see the order born, dealt to who is free, delivered with its code, and another one refunded from the panel.

### 2026-12-31 05:32 · Stripe in test mode, for real; the sign-in chat ended
- Sign-in with a code by mail and SMS, captcha (test keys), `carni.sh prender|apagar|estado`, one Docker app: done by the sign-in chat; its suite 3,552 OK. Its notes: `side-session-notes/…/acceso-codigo-recibo.md`; not tried: Twilio, real Turnstile keys, the published Supabase.
- `carni.sh` reads the one `.env` of the main folder by name (`STRIPE_SECRET_KEY`, `CARNI_SMS`, `TWILIO_*`), turns off Compose's own reading of it, and starts `stripe listen`. Settings refuse a live key or a key without its webhook secret. Tests: `config.test_carni_script`, `config.test_preview`.
- Real check on 8046 with the published test card: order 10 ($270, pickup) and order 11 ($310, delivery) were born from Stripe's signed event; Marta finished 2, 3, 9 and 10 and each time got the next one; Luis left with 11, a wrong code left 4 tries, the right one delivered it; order 10 was refunded from the panel: Stripe returned 27000 centavos and the order was cancelled.
- Found on the way and fixed: a new order of the example store had no number of the day (`PreviewGateway._numbered`); the worker saw the store's own mark «[Tienda en línea]» as a note (`PanelOrder.customer_note`, also in the comanda and the detail); on a phone the chat of «Mi cuenta» left its field in the middle.
Next: full tests again; commits when GGA can sign in (`claude auth login`, only Eduardo); push; his store on 8000 with `carni.sh`; tabs.

### 2026-12-31 05:40 · all of it on in his store, waiting for his sign-in to save it
- Django 3,560 tests in five parts (two failed on a setting that the test settings do not have; fixed and their modules run again: 296 OK), React 844 OK, sign-in script 36 OK, ruff clean.
- His store on 8000 is on with `carni.sh prender`, with Stripe's test mode; its old data was put aside with its date and a copy is in the scratchpad. Four containers, about 240 MB in all.
- Open in his Brave: Carla (127.0.0.1:8000, so that Stripe brings her back signed in), Beto, Marta, Luis (`*.localhost:8000/productos/#trabajo`), the owner in Trabajadores, the mailbox (8025).
- Not saved in git yet: GGA needs `claude auth login`. Copy of every pending file and the seven commits ready to run, one by one: `~/agentic-global-respaldos/2026-12-31/carni-practicas-ebac-sin-commit.tgz` and `carni-commits.py` (`ver`, `uno 1` … `uno 7`). Then gitleaks and push of `practicas-ebac`.
- Twilio: there is no account signed in in his Brave. Four lines go in the root `.env`: `CARNI_SMS=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VERIFY_SERVICE_SID`.

### 2026-12-31 05:48 · a written phone no longer gives a job
- Found while closing the notes of the sign-in chat: the sign-up of a worker searched `profiles.phone`, which each person writes. In the published store, anyone could write a worker's phone and wait to be added in their place. The owner only saw a masked name.
- Now it searches the phone Supabase Auth verified with the code (`public.find_verified_account_by_phone`, migration `20261231000001`, django only). The cashier keeps the old door: there the customer is in front. In the example store the same question goes to the sign-in service (`login_de_ejemplo.cuenta_verificada`), so an account created there with its two codes can be added too; before, only the sample ones could.
- Consequence: the published store needs its SMS working before the owner can add anyone.
- Checks: failing tests first; `config`, `cuentas`, `api`, `panel.test_equipo` and the two of the phone 427 OK; every SQL test 2,134 OK with each change applied, reverted and applied again (this also covers the ones of 29 and 30 December that had not been run).
- Twilio's four lines do reach Docker: `carni.sh` reads them by name from the root `.env`.
- Still open for the published store: Supabase Auth itself answers differently for a mail with no account (422) and for a phone that already belongs to another one; the SMS has no line for the browser to fill the code in by itself; an independent review of the sign-in.

### 2026-12-31 10:26 · everything run again before saving it
- All the Django tests after the verified phone: 3,566 OK, 3 skipped, in five parts.
- `gitleaks` over the 172 pending files: one false positive, an invented value in `backend/config/test_carni_script.py`; written another way, the file scans clean.
- Why a second sign-in: the app and the `claude` of the terminal keep separate sign-ins, and GGA (`.gga:52`) uses the second one.

### 2026-12-31 10:58 · saved in git
- He opened the reviewer's sign-in, and every group went through GGA: `d454be53` (the bag), `24a4dda3` (board, server), `1b6e6749` (outside readers), `24fea293` (Trabajadores and risk messages), `6fc6e2fa` (sign-in with a code), `2bf83767` (board, screen), `b6a50438` (the customer's window), `a920995d` (the dot of the number), `56a83809` (built screens), `590a96c0` (README and rules), `777908df` (tests of `carni.sh`).
- What the review made better:
  - **A bag was lost.** Opening the paid order again emptied the bag the customer had started afterwards. Now each paid attempt empties its own bag once (`ventas/views/carrito.py`, `confirmado`); the test failed first.
  - The board and the level card moved to `src/components/TableroDeTrabajo/` and `src/components/TarjetaNivel/`, each with its `styles.scss`, as AGENTS.md asks of a React component. The compiled sheets say the same as before, compared rule by rule.
  - The worker's board writes «#9 · 28 dic», as the panel does.
  - Who works in the store is looked up once per request, so a person taken out in that instant gets a 403 and not a 500; one phone mask instead of two.
  - The tests of `carni.sh` could read the real `.env` and call the real Stripe if somebody ran them outside Docker (never in these runs: the container has neither). Now they only reach their temporary folder.
- Checks on the final code: Django 3,568 in five parts, all OK but one test of `carni.sh` that depended on how busy the machine was (its fake tool started after its folder was gone); fixed and run 96 times under load without a failure. React 845 OK, sign-in script 36 OK, ruff and `E501` clean, `gitleaks` over the 621 commits with no finding. His store on 8000 refreshed and looked at (board on a computer and a phone, level card).

### 2026-12-31 15:30 · four reviews of the whole round, and what they changed
Eduardo asked for them («corre el code review y una revision de como trabajaron agentes y el resultado en general con el aboga del diablo […] e incluso con los agentes de seguridad»). Code review, sign-in, permissions and data, and the devil's advocate read `061f058b..6f28bc74`. Every finding was checked in the code and fixed with a failing test first.
- **The hole of the sign-up was not closed.** `supabase/config.toml` still had `[auth.sms] enable_confirmations = false`, so a written phone counted as proved; only the example store was right. Now a test holds it, and «Confirm phone» has to be on in the published Supabase.
- Sign-in: ten tries per code in the server, a minute between text messages, no start with a test captcha key or with SMS and no captcha, the page never says whether a mail or a phone has an account, one method for each door of the sign-in service and no redirect followed, images pinned by digest, the session key changes on the way into the panel, a new photo ten times a minute at most.
- Orders: the trip, the books and the points close whichever door ends the order (`avance.settle`); an order on the road with nobody carrying it goes to who delivers; a paid order is not delivered without its code; an order with its refund under way does not advance, also in the database (`20261231000002`); a repeated departure keeps the trip.
- Team: taking someone off frees their trips and says what they left half done; choosing the same person by hand fixes the choice; Trabajadores says when the SMS are missing.
- Privacy: the customer's note goes whole only to who carries the order; a suspended account no longer writes in the chat; expired alerts are erased.
- Screen: an old answer no longer undoes a fresh move, and «Trabajo» offers to try again when the account does not load.
- Checks: Django 3,593 OK (3 skipped), React 847 OK, sign-in script 38 OK, SQL 2,150 OK with each change applied, reverted and applied again, ruff clean, types with only the 5 old errors.
- Open, for Eduardo: with a guest link on (off in the real store) the order pages show name, phone and address; whether the codes go through Django in the published store, because Supabase itself still answers differently for a taken phone. The sound for a new order was built on 2027-01-02 (below).
- GGA reads only `ts`, `tsx`, `js`, `jsx` and `py`: the settings, the SQL, the scripts and the templates had no reviewer until today.
- 2027-01-02, Eduardo: «Sí, ponlo», to sound and a notice on the board when an order arrives. Built in the same board: the switch «Avisos» of each device, a bell made by the browser (`src/lib/timbre.ts`), one reminder after a minute, the message that stays until somebody takes the order, the screen kept on and the page behind asking only while the store is open, and a ring too when the board stops receiving orders (the session lasts eight hours). Seen in Brave with real orders: it rang 17 s after the payment.
- Out of it: with the phone locked or the page closed nothing rings; that needs push, with its keys in the `.env` and the services of Google and Apple. The owner's board in the panel has no bell.
