/**
 * The canonical routes of the store, served by Django (backend/ventas/urls.py): the landing at
 * "/" (ventas:landing) and each product sheet at /productos/<id>/ (ventas:producto). The React
 * shell links here, never to the old static files.
 */
export const RUTA_INICIO = '/';

export const rutaDelProducto = (id: number | string): string => `/productos/${id}/`;
