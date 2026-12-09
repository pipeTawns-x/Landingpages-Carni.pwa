# Despliegue de la tienda: Netlify y GitHub Pages

La tienda se publica en dos lugares, y los dos salen de la rama `main`:

| Sitio | Dirección | Base |
|---|---|---|
| Netlify | https://carniwebpwa.netlify.app/ | `/` |
| GitHub Pages | https://pipetawns-x.github.io/Landingpages-Carni.pwa/ | `/Landingpages-Carni.pwa/` |

## Qué se publica

La tienda es Django: el servidor arma cada página. Netlify y GitHub Pages no corren servidor, así que los dos publican una **copia estática** de las páginas de la tienda:

- la portada;
- el catálogo completo en una sola página;
- una página por categoría;
- una ficha por producto;
- el acceso, la bolsa, la privacidad y la despedida.

La copia la hace un solo script, el mismo para los dos sitios. Por eso no pueden quedar distintos:

```bash
bash backend/scripts/export_static_site.sh <base> <carpeta-nueva>
```

El script hace tres cosas:

1. Llena una base de datos desechable (SQLite) con el catálogo de `supabase/seed.sql`.
2. Recorre las páginas de la tienda con `manage.py export_static_site`.
3. Ajusta cada dirección a la base del sitio.

No lee Supabase y no necesita ningún secreto.

**Qué no funciona en la copia:** pedir, pagar e iniciar sesión, porque necesitan el servidor. Cada página carga `demo.js`, que detiene esos formularios y le avisa al visitante que es una vista de demostración. La búsqueda en vivo y el filtro con texto tampoco responden.

## Antes de subir a `main`

1. **CI en verde en `pruebas`:** ruff, las pruebas de Django, el build de Vite y gitleaks.
2. **Assets de Vite al día.** Si cambiaron plantillas, componentes o estilos de `src/`, corre `npm run build:django` (dentro de Docker o del devcontainer) y sube también `backend/static/vite/`. La copia usa los assets que están en git; no compila Vite.
3. **Copia local revisada:**

   ```bash
   bash backend/scripts/export_static_site.sh /Landingpages-Carni.pwa/ /tmp/sitio/Landingpages-Carni.pwa
   cd /tmp/sitio && python3 -m http.server 8765
   ```

   Abre `http://127.0.0.1:8765/Landingpages-Carni.pwa/` en Brave y recorre la portada, el catálogo, una categoría, una ficha y el acceso. En el log del servidor no debe aparecer ningún `404`.
4. **Nada del curso en `main`.** No entran `practicas/`, `docs/entrega-lms-*` ni las secciones de EBAC. Eso vive en `practicas-ebac`.
5. **Secretos:** corre `gitleaks git --redact` sobre los commits nuevos. Si encuentra algo, no se sube.

## Cómo se despliega

Con un push a `main` arrancan los dos despliegues solos:

- **GitHub Pages:** el workflow `Deploy to GitHub Pages` (`.github/workflows/deploy-pages.yml`) corre el script con la base `/Landingpages-Carni.pwa/` y publica el resultado. También se puede lanzar a mano desde Actions con *Run workflow*.
- **Netlify:** el build de `netlify.toml` corre el script con la base `/` y publica la carpeta `dist`.

## Después del push: comprobar los dos sitios

```bash
gh run list --workflow deploy-pages.yml --branch main --limit 1
for url in https://pipetawns-x.github.io/Landingpages-Carni.pwa/ https://carniwebpwa.netlify.app/; do
  for page in "" productos/ acceso/ carrito/; do
    curl -s -o /dev/null -w "%{http_code} $url$page\n" "$url$page"
  done
done
```

- El workflow debe terminar en `success`, y cada página debe responder `200`.
- Netlify no tiene comando aquí. Revisa su último deploy en el panel de Netlify (*Deploys*) o con `curl`, como arriba.
- Al final, abre los dos sitios en Brave y comprueba que se vea la versión nueva.

## Si algo falla

- **Un build fallido no rompe nada:** Netlify deja publicado el deploy anterior, y Pages conserva el último artefacto.
- **Si se publicó algo roto:** revierte el commit en `main` con `git revert <commit>` y súbelo. Los dos sitios vuelven a la versión anterior. Nunca uses `git push --force` sobre `main`.
- **No vuelvas a `npm run build` como despliegue.** Ese build de Vite ya solo genera `admin-customers`, `admin-orders` y `offline`, sin la tienda, y dejaría los sitios sin portada.
- **No pongas un respaldo SPA (`/* → /index.html`) en `netlify.toml`.** La copia tiene una carpeta por página, y una ruta que no existe debe dar el `404.html` de la copia.

## Quién lo hace

Cuando Eduardo dice «pushé a main», el agente `devops-captain` hace esta revisión completa:

1. Mira qué cambió.
2. Comprueba el workflow de Pages y el deploy de Netlify.
3. Revisa las páginas en los dos sitios.
4. Reporta lo que vio, con evidencia.
