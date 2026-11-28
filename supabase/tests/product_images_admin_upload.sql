-- Subida de fotos por el administrador (migracion 20261127000001_product_images_admin_upload.sql).
--
-- Necesita el esquema `storage` y la migracion del bucket (20261117000001_product_images_bucket.sql).
-- correr.sh da ambos en comercio_v1_test (copia minima de storage en andamio/20_storage.sql) y corre
-- esta prueba como las demas. Todo va en una transaccion que se revierte.

BEGIN;
SELECT plan(14);

-- Un administrador y un cliente. El trigger de auth.users crea su perfil.
INSERT INTO auth.users (id, email, raw_user_meta_data) VALUES
    ('00000000-0000-0000-0000-0000000000a1', 'admin-foto@example.test', '{"full_name": "Admin"}'),
    ('00000000-0000-0000-0000-0000000000c1', 'cliente-foto@example.test', '{"full_name": "Cliente"}');
UPDATE public.profiles SET role = 'admin' WHERE id = '00000000-0000-0000-0000-0000000000a1';

SELECT is(
    (SELECT allowed_mime_types FROM storage.buckets WHERE id = 'product-images'),
    ARRAY['image/jpeg', 'image/png', 'image/webp', 'image/avif'],
    'el bucket acepta jpeg, png, webp y avif');
SELECT is(
    (SELECT file_size_limit FROM storage.buckets WHERE id = 'product-images'), 5242880::bigint,
    'el bucket corta en 5 MB');

-- Anonimo.
SET LOCAL ROLE anon;
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/anon.png', '{"mimetype": "image/png", "size": 1000}')$$,
    '42501', NULL, 'un anonimo no puede subir');
RESET ROLE;

-- Cliente autenticado.
SELECT set_config('request.jwt.claims',
    '{"sub": "00000000-0000-0000-0000-0000000000c1", "role": "authenticated"}', true);
SET LOCAL ROLE authenticated;
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/cliente.png', '{"mimetype": "image/png", "size": 1000}')$$,
    '42501', NULL, 'un cliente no puede subir');
RESET ROLE;

-- Administrador.
SELECT set_config('request.jwt.claims',
    '{"sub": "00000000-0000-0000-0000-0000000000a1", "role": "authenticated"}', true);
SET LOCAL ROLE authenticated;
SELECT lives_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/3f2a9c.webp', '{"mimetype": "image/webp", "size": 204800}')$$,
    'el administrador sube una foto webp');
SELECT lives_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/b81e.avif', '{"mimetype": "image/avif", "size": 5242880}')$$,
    'el administrador sube una foto avif de exactamente 5 MB');
SELECT lives_ok(
    $$INSERT INTO storage.objects (bucket_id, name) VALUES ('product-images', '7/prueba-permiso.jpg')$$,
    'la prueba de permiso de Storage (fila sin metadata) pasa');
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/animada.gif', '{"mimetype": "image/gif", "size": 1000}')$$,
    '42501', NULL, 'un gif es rechazado');
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/disfrazado.png', '{"mimetype": "text/html", "size": 1000}')$$,
    '42501', NULL, 'un archivo que no es imagen con nombre .png es rechazado');
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/pesada.jpg', '{"mimetype": "image/jpeg", "size": 5242881}')$$,
    '42501', NULL, 'una foto de mas de 5 MB es rechazada');
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', '7/seis-mb.webp', '{"mimetype": "image/webp", "size": 6291456}')$$,
    '42501', NULL, 'una foto de 6 MB es rechazada');
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name, metadata)
      VALUES ('product-images', 'otra/../7/x.png', '{"mimetype": "image/png", "size": 10}')$$,
    '42501', NULL, 'una ruta fuera de la carpeta de un producto es rechazada');
SELECT lives_ok(
    $$DELETE FROM storage.objects WHERE bucket_id = 'product-images' AND name = '7/3f2a9c.webp'$$,
    'el administrador puede borrar una foto');
RESET ROLE;

-- El cliente no borra lo que subio el administrador.
SELECT set_config('request.jwt.claims',
    '{"sub": "00000000-0000-0000-0000-0000000000c1", "role": "authenticated"}', true);
SET LOCAL ROLE authenticated;
DELETE FROM storage.objects WHERE bucket_id = 'product-images';
RESET ROLE;
SELECT is(
    (SELECT count(*) FROM storage.objects WHERE bucket_id = 'product-images' AND name = '7/b81e.avif'),
    1::bigint, 'un cliente no puede borrar fotos');

SELECT * FROM finish();
ROLLBACK;
