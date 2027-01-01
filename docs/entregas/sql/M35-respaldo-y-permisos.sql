-- Tarea M74 - Eduardo Torres Aguilar
-- Módulo 35, administración: crear una base, cargarla, dar permisos, respaldarla y restaurarla
--
-- La clase usa SQL Server. Aquí la misma base, Paperclip, se hace en PostgreSQL 17, que es lo que
-- usa mi proyecto. Arriba de cada punto va, comentada, la versión del enunciado para SQL Server.
-- Corre en un servidor vacío que se prende solo para esto; no toca la base de la tienda.
--
--   SQL Server                       PostgreSQL
--   FILENAME = 'C:\BasesDeDatos\…'   TABLESPACE: la carpeta donde vive la base
--   BULK INSERT                      \copy (la versión de quien se conecta) o COPY (la del servidor)
--   LOGIN y USER                     ROLE con LOGIN: aquí son una sola cosa
--   GRANT SELECT ON SCHEMA::Ventas   USAGE en el esquema y SELECT en sus tablas, también las que vengan
--   BACKUP … .bak                    pg_dump --format=custom
--   RESTORE DATABASE                 pg_restore --create
--
-- Para correrlo, desde la raíz del proyecto (CLAVE es una contraseña cualquiera, solo de esta prueba):
--
--   docker run -d --rm --name paperclip -e POSTGRES_PASSWORD="$CLAVE" \
--     -v "$PWD/docs/entregas/sql/M35-csv:/csv:ro" postgres:17.5-bookworm
--   docker exec paperclip install -d -o postgres /BasesDeDatos /Respaldos
--   docker exec -i -u postgres -e CLAVE paperclip psql -X -f - < docs/entregas/sql/M35-respaldo-y-permisos.sql

\set ON_ERROR_STOP on
\getenv clave CLAVE


-- 1. La base Paperclip en su propia carpeta, con mi usuario como dueño.
--    CREATE DATABASE Paperclip ON (NAME = Paperclip, FILENAME = 'C:\BasesDeDatos\Paperclip.mdf');
--    ALTER AUTHORIZATION ON DATABASE::Paperclip TO Eduardo;
CREATE ROLE eduardo LOGIN PASSWORD :'clave';
CREATE TABLESPACE basesdedatos OWNER eduardo LOCATION '/BasesDeDatos';
CREATE DATABASE "Paperclip" OWNER eduardo TABLESPACE basesdedatos;

SELECT d.datname AS base, pg_get_userbyid(d.datdba) AS dueno, pg_tablespace_location(d.dattablespace) AS carpeta
FROM pg_database AS d
WHERE d.datname = 'Paperclip';


-- 2. Los dos esquemas y las cinco tablas. Desde aquí entro como su dueño.
--    CREATE SCHEMA RH;
--    GO
--    CREATE SCHEMA Ventas;
--    GO
--    CREATE TABLE RH.Departamentos (IDDepartamento INT NOT NULL);
--    CREATE TABLE RH.Empleados (IDEmpleado INT NOT NULL);
--    CREATE TABLE Ventas.Clientes (IDCliente INT NOT NULL);
--    CREATE TABLE Ventas.Ordenes (IDOrden INT NOT NULL);
--    CREATE TABLE Ventas.Productos (IDProducto INT NOT NULL);
\connect "Paperclip" eduardo

CREATE SCHEMA "RH";
CREATE SCHEMA "Ventas";

CREATE TABLE "RH"."Departamentos" ("IDDepartamento" integer NOT NULL PRIMARY KEY);
CREATE TABLE "RH"."Empleados"     ("IDEmpleado"     integer NOT NULL PRIMARY KEY);
CREATE TABLE "Ventas"."Clientes"  ("IDCliente"      integer NOT NULL PRIMARY KEY);
CREATE TABLE "Ventas"."Ordenes"   ("IDOrden"        integer NOT NULL PRIMARY KEY);
CREATE TABLE "Ventas"."Productos" ("IDProducto"     integer NOT NULL PRIMARY KEY);


-- 3. Un archivo CSV para cada tabla: 10, 100, 200, 500 y 1000 filas.
--    BULK INSERT RH.Departamentos FROM 'C:\CSV\Departamentos.csv' WITH (FIRSTROW = 2, ROWTERMINATOR = '\n');
--    (y así con las otras cuatro)
\copy "RH"."Departamentos" FROM '/csv/Departamentos.csv' WITH (FORMAT csv, HEADER match)
\copy "RH"."Empleados" FROM '/csv/Empleados.csv' WITH (FORMAT csv, HEADER match)
\copy "Ventas"."Clientes" FROM '/csv/Clientes.csv' WITH (FORMAT csv, HEADER match)
\copy "Ventas"."Ordenes" FROM '/csv/Ordenes.csv' WITH (FORMAT csv, HEADER match)
\copy "Ventas"."Productos" FROM '/csv/Productos.csv' WITH (FORMAT csv, HEADER match)

-- Cuántas filas tiene cada una. La misma consulta se repite al final, después de restaurar.
CREATE VIEW public.conteos AS
SELECT 'RH.Departamentos' AS tabla, count(*) AS filas FROM "RH"."Departamentos"
UNION ALL SELECT 'RH.Empleados', count(*) FROM "RH"."Empleados"
UNION ALL SELECT 'Ventas.Clientes', count(*) FROM "Ventas"."Clientes"
UNION ALL SELECT 'Ventas.Ordenes', count(*) FROM "Ventas"."Ordenes"
UNION ALL SELECT 'Ventas.Productos', count(*) FROM "Ventas"."Productos";

SELECT * FROM public.conteos ORDER BY filas;


-- 4. UsuarioVentas: entra a la base y solo lee lo que está en Ventas.
--    CREATE LOGIN UsuarioVentas WITH PASSWORD = '…';
--    CREATE USER UsuarioVentas FOR LOGIN UsuarioVentas;
--    GRANT SELECT ON SCHEMA::Ventas TO UsuarioVentas;
\connect "Paperclip" postgres
CREATE ROLE "UsuarioVentas" LOGIN PASSWORD :'clave';

\connect "Paperclip" eduardo
GRANT USAGE ON SCHEMA "Ventas" TO "UsuarioVentas";
GRANT SELECT ON ALL TABLES IN SCHEMA "Ventas" TO "UsuarioVentas";
ALTER DEFAULT PRIVILEGES IN SCHEMA "Ventas" GRANT SELECT ON TABLES TO "UsuarioVentas";

-- La prueba, ya con ese usuario: Ventas sí; RH no; y en Ventas no puede escribir.
--    EXECUTE AS USER = 'UsuarioVentas';
\connect "Paperclip" "UsuarioVentas"
SELECT current_user AS quien, count(*) AS clientes FROM "Ventas"."Clientes";

\set ON_ERROR_STOP off
SELECT count(*) FROM "RH"."Empleados";
INSERT INTO "Ventas"."Clientes" ("IDCliente") VALUES (0);
\set ON_ERROR_STOP on


-- 5. El respaldo, en su propia carpeta.
--    BACKUP DATABASE Paperclip TO DISK = 'C:\Respaldos\Paperclip.bak';
\connect postgres postgres
\! pg_dump --format=custom --create --file=/Respaldos/Paperclip.backup Paperclip && ls -l /Respaldos


-- 6. Se borra la base y se restaura desde el archivo.
--    DROP DATABASE Paperclip;
--    RESTORE DATABASE Paperclip FROM DISK = 'C:\Respaldos\Paperclip.bak';
DROP DATABASE "Paperclip";
SELECT count(*) AS bases_con_ese_nombre FROM pg_database WHERE datname = 'Paperclip';

\! pg_restore --create --exit-on-error --dbname=postgres /Respaldos/Paperclip.backup


-- 7. Volvió igual: las mismas filas y los mismos permisos. El usuario no viaja en el respaldo: es del
--    servidor, no de la base, igual que un LOGIN de SQL Server.
\connect "Paperclip" eduardo
SELECT * FROM public.conteos ORDER BY filas;

SELECT s.esquema,
       has_schema_privilege('UsuarioVentas', s.esquema, 'USAGE') AS puede_entrar
FROM (VALUES ('RH'), ('Ventas')) AS s (esquema);


-- En la tienda: lo mismo ya trabaja en Carni.
--   * backend/scripts/respaldo.sh hace el respaldo, lo restaura en un PostgreSQL vacío y compara tabla
--     por tabla cuántos renglones hay y qué dicen. Si algo no es igual, no lo da por bueno.
--   * supabase/migrations/20261230000002_usuario_de_respaldo.sql crea el usuario que lo hace: lee todo
--     y no cambia nada, ni por medio de una función.
--   * «Corte de caja» baja todos los cortes de caja en un archivo para Excel (backend/ventas/hoja.py).


-- Para abrir Paperclip.backup en otro PostgreSQL 17, donde no existen mi usuario ni mi carpeta:
--   createdb Paperclip
--   pg_restore --no-owner --no-privileges --no-tablespaces --dbname=Paperclip Paperclip.backup
-- Los permisos de UsuarioVentas van dentro del respaldo; se piden quitando --no-privileges cuando ese
-- usuario ya existe en el servidor.
