-- Stand-in of the Supabase Storage tables, for comercio_v1_test only.
--
-- Run as supabase_admin on the brand-new comercio_v1_test, right after 00_proyecto.sql. correr.sh
-- is the only caller. It never runs against `postgres` (the development database keeps the real
-- schema of the Storage service).
--
-- Why it exists: the policies of product photos live on storage.objects, and the `storage` schema
-- is created by the Storage service only in `postgres`. Without these two tables the migrations
-- 20261117000001_product_images_bucket.sql and 20261127000001_product_images_admin_upload.sql could
-- not run here, and their pgTAP tests never ran at all.
--
-- What is copied from the real schema (read from the catalog of the local container, 2026-11-28):
--   * the columns of storage.buckets and storage.objects that the migrations and the policies read,
--     with their types, defaults and the foreign key objects.bucket_id -> buckets.id;
--   * owner supabase_storage_admin, RLS on (not forced), and ALL privileges for postgres, anon,
--     authenticated and service_role, as in a real project;
--   * the schema owned by supabase_admin with USAGE for those roles.
-- postgres is not the owner and still creates policies on these tables: the cluster loads
-- supautils with policy_grants {"postgres": [..., "storage.buckets", "storage.objects", ...]}, the
-- same mechanism a real project uses. postgres and service_role hold BYPASSRLS, as in a real project.
-- What is NOT copied: the Storage service itself (file bytes, its own size and type checks before
-- the row is written), the bucket type enum and the triggers of the service. The bucket limits
-- (file_size_limit, allowed_mime_types) are checked here as stored values; the policy checks the
-- metadata row.

CREATE SCHEMA IF NOT EXISTS storage AUTHORIZATION supabase_admin;
GRANT USAGE ON SCHEMA storage TO postgres, anon, authenticated, service_role;
GRANT ALL ON SCHEMA storage TO supabase_storage_admin;

CREATE TABLE storage.buckets (
    id                 text PRIMARY KEY,
    name               text NOT NULL,
    owner              uuid,
    created_at         timestamptz DEFAULT now(),
    updated_at         timestamptz DEFAULT now(),
    public             boolean DEFAULT false,
    avif_autodetection boolean DEFAULT false,
    file_size_limit    bigint,
    allowed_mime_types text[],
    owner_id           text
);

CREATE TABLE storage.objects (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    bucket_id        text REFERENCES storage.buckets (id),
    name             text,
    owner            uuid,
    created_at       timestamptz DEFAULT now(),
    updated_at       timestamptz DEFAULT now(),
    last_accessed_at timestamptz DEFAULT now(),
    metadata         jsonb,
    path_tokens      text[],
    version          text,
    owner_id         text,
    user_metadata    jsonb
);

ALTER TABLE storage.buckets OWNER TO supabase_storage_admin;
ALTER TABLE storage.objects OWNER TO supabase_storage_admin;
ALTER TABLE storage.buckets ENABLE ROW LEVEL SECURITY;
ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;
GRANT ALL ON TABLE storage.buckets, storage.objects TO postgres, anon, authenticated, service_role;
