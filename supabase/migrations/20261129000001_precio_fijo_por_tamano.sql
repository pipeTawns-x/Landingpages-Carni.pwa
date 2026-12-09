-- precio_fijo_por_tamano: a standard size gets a label and, optionally, a fixed price (S13 de
-- odd/tasks/rediseno-moderno.md). ESCRITA PARA REVISION DE EDUARDO: no esta aplicada en ninguna base.
--
-- Eduardo, 2026-11-30: "mi hermana desde el panel estandariza precios por pieza dando una pieza en
-- tal precio y en tal peso". Engram #3368 S13: "una pieza de tal gramaje cuesta tanto".
--
-- Que arregla. product_sizes (20261124000001_precios_estandar_y_envio.sql:43-53) guarda solo
-- gramos, rounding_step e is_active, y el precio se deriva (gramos x $/kg, redondeado al paso;
-- backend/inventory/pricing.py `size_price`). Asi la dueña no puede decir "esta pieza de 500 g
-- cuesta $350" ni ponerle un nombre ("Pieza chica") para el panel y la tienda.
--
-- Que cambia (dos columnas nuevas, nulas por omision; ninguna fila existente cambia):
--   label ........ text, de 1 a 40 caracteres sin contar espacios de los bordes (como
--                  delivery_zones.name, 20261124000001:86); NULL si no tiene. El nombre que se
--                  muestra del tamaño.
--   fixed_price .. numeric(10,2) > 0. Si existe, ese es el precio EXACTO del tamaño; si es NULL,
--                  el tamaño sigue con su precio derivado (gramos x $/kg al rounding_step). Dinero
--                  nunca en float: numeric(10,2), igual que delivery_zones.fee.
-- Un fixed_price NaN pasa `> 0` en numeric (NaN es mayor que todo numero), por eso el CHECK lo
-- excluye aparte, como delivery_zones (20261124000001:92-95).
--
-- Donde se cobra. No hay ruta SQL de cotizacion que lea product_sizes: quote_line y quote_cart
-- (20261126000004_usd_redondeo.sql) no nombran tamaños (grep de product_sizes y rounding_step en
-- supabase/migrations: solo 20261124000001 y esta). El precio cobrado de un tamaño lo calcula el
-- servidor Django en backend/inventory/pricing.py (`size_price`) y backend/ventas/checkout_total.py;
-- ahi va la regla "fixed_price si existe, si no el derivado". Esta migracion solo da el dato
-- y la restriccion; no duplica la regla en SQL para que no haya dos calculos que se separen.
--
-- Que se rompe al aplicarla: nada. Las columnas son nulas y sin default; el codigo que no las lee
-- sigue igual. El modelo ventas.ProductSize (managed = False) debe declararlas para leerlas.
-- Bloqueo: ADD COLUMN sin default es solo catalogo; los dos CHECK recorren las filas de
-- product_sizes (decenas) bajo ACCESS EXCLUSIVE durante milisegundos.
-- Orden: despues de 20261128000010. Aplicarla antes de desplegar el codigo que lee las columnas.
--
-- Acceso: RLS, politicas, GRANT y REVOKE de product_sizes no cambian (los privilegios son de tabla,
-- no de columna): anon y authenticated leen los tamaños activos, authenticated escribe solo si
-- public.is_admin(), django lee y escribe todo. El precio fijo de un tamaño activo es publico, como
-- el derivado. Las pruebas estan ESCRITAS, NO CORRIDAS, en
-- supabase/tests/precio_fijo_por_tamano.sql. Cambiar esta frase cuando se corran de verdad.
--
-- La reversa va al final, en el bloque comentado; se niega a correr si alguna fila tiene
-- etiqueta o precio fijo, para no perder lo que la dueña escribio.

ALTER TABLE public.product_sizes
    ADD COLUMN label       text,
    ADD COLUMN fixed_price numeric(10,2),
    ADD CONSTRAINT product_sizes_label_length
        CHECK (char_length(btrim(label)) BETWEEN 1 AND 40),
    ADD CONSTRAINT product_sizes_fixed_price_positive
        CHECK (fixed_price > 0 AND fixed_price <> 'NaN'::numeric);

COMMENT ON TABLE public.product_sizes IS
    'Tamaños estandar de un producto: "340 g cuesta $265". Precio = fixed_price si existe; si es NULL, gramos x $/kg redondeado a rounding_step (derivado, no se guarda).';
COMMENT ON COLUMN public.product_sizes.label IS
    'Nombre del tamaño para el panel y la tienda ("Pieza chica"). De 1 a 40 caracteres sin espacios de borde; NULL si no tiene.';
COMMENT ON COLUMN public.product_sizes.fixed_price IS
    'Precio exacto de la pieza de estos gramos. NULL = el precio sigue derivado (gramos x $/kg al rounding_step). Lo cobra el servidor, nunca el cliente.';

-- DOWN
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.product_sizes WHERE label IS NOT NULL OR fixed_price IS NOT NULL) THEN
--         RAISE EXCEPTION 'precio_fijo_por_tamano: hay tamaños con etiqueta o precio fijo; quitalos a mano antes de revertir';
--     END IF;
-- END $$;
-- ALTER TABLE public.product_sizes
--     DROP CONSTRAINT product_sizes_fixed_price_positive,
--     DROP CONSTRAINT product_sizes_label_length,
--     DROP COLUMN fixed_price,
--     DROP COLUMN label;
-- COMMENT ON TABLE public.product_sizes IS
--     'Tamaños estandar de un producto por kilo: "340 g cuesta $265". Precio = gramos x $/kg redondeado a rounding_step; no se guarda.';
