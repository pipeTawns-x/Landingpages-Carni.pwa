-- Fotos de producto: el administrador sube desde su navegador con SU sesion de Supabase.
--
-- Antes (20261117000001_product_images_bucket.sql) solo el rol service_role escribia en el bucket,
-- y Django guardaba esa llave maestra para subir fotos. Django ya no tiene esa llave: el navegador
-- del administrador sube con su propio JWT y Django solo valida y guarda la URL publica.
--
-- Barreras de esta migracion (todas sobre storage.objects, que ya trae RLS activo):
--   * subir y borrar en `product-images` solo si public.is_admin() (profiles.role = 'admin');
--     anon y un cliente autenticado siguen sin escribir ni listar.
--   * la ruta es `<id de producto>/<nombre>.<jpg|jpeg|png|webp|avif>`: nada fuera de la carpeta de
--     un producto, nada que suba de nivel, ninguna otra extension.
--   * el tipo y el peso que Storage registra en `metadata` (mimetype, size) se revisan aqui
--     tambien: solo image/jpeg, image/png, image/webp o image/avif y hasta 5 MB. Storage hace una
--     prueba de permiso antes de subir, con la fila todavia sin metadata; por eso un valor ausente
--     pasa esa prueba y la fila final, ya con metadata, se vuelve a revisar.
--   * el bucket repite el limite (file_size_limit, allowed_mime_types): es la barrera del servidor
--     de Storage, que corta el archivo antes de escribirlo.
--   * no hay UPDATE para el administrador: una foto nueva es un objeto nuevo (x-upsert false).
--
-- Prueba: supabase/tests/product_images_admin_upload.sql (pgTAP, en una transaccion que se revierte).
-- Se aplica solo al proyecto demo carni-demo, con `--dry-run` antes.

UPDATE storage.buckets
SET allowed_mime_types = ARRAY['image/jpeg', 'image/png', 'image/webp', 'image/avif'],
    file_size_limit = 5242880
WHERE id = 'product-images';

CREATE OR REPLACE FUNCTION public.product_image_object_ok(object_name text, object_metadata jsonb)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
SET search_path = ''
AS $$
    SELECT object_name ~ '^[1-9][0-9]{0,18}/[A-Za-z0-9_-]{1,80}\.(jpg|jpeg|png|webp|avif)$'
        AND coalesce(object_metadata ->> 'mimetype', 'image/jpeg')
            IN ('image/jpeg', 'image/png', 'image/webp', 'image/avif')
        AND coalesce(object_metadata ->> 'size', '0') ~ '^[0-9]{1,12}$'
        AND coalesce(object_metadata ->> 'size', '0')::bigint <= 5242880;
$$;

COMMENT ON FUNCTION public.product_image_object_ok(text, jsonb) IS
    'Ruta, tipo y peso aceptados para una foto de producto en el bucket product-images.';

REVOKE ALL ON FUNCTION public.product_image_object_ok(text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.product_image_object_ok(text, jsonb) TO authenticated;

CREATE POLICY product_images_admin_insert ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'product-images'
        AND public.is_admin()
        AND public.product_image_object_ok(name, metadata)
    );

CREATE POLICY product_images_admin_delete ON storage.objects
    FOR DELETE TO authenticated
    USING (bucket_id = 'product-images' AND public.is_admin());

-- DOWN
-- DROP POLICY product_images_admin_delete ON storage.objects;
-- DROP POLICY product_images_admin_insert ON storage.objects;
-- DROP FUNCTION public.product_image_object_ok(text, jsonb);
-- UPDATE storage.buckets SET allowed_mime_types = ARRAY['image/jpeg', 'image/png', 'image/webp']
--     WHERE id = 'product-images';
