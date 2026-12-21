-- ============================================================
-- Seed — Carnicería El Señor de La Misericordia (San Luis Potosí)
-- ============================================================
--
-- Catálogo de 9 categorías y 87 productos. Los 55 precios de los letreros de
-- la tienda (fotos del 17 de diciembre de 2026) son los reales y los comprueba
-- backend/inventory/test_wall_prices.py. Lo que no sale en los letreros
-- conserva el precio de ejemplo de agosto de 2026: falta que la dueña lo
-- confirme. Esto es solo el arranque de una base nueva; después, el precio y
-- la existencia se cambian en el panel.
--
-- REGLA DE IMÁGENES: ninguna foto se repite. De los 34 productos que agregaron
-- los letreros, el T-Bone usa una foto que ya existía y 33 van sin foto ('')
-- hasta que la tienda tome la suya. Los otros 53:
-- Las rutas apuntan a archivos bajo public/img/. 20 productos usan una foto
-- que ya existía (asignada por lo que muestra, no por el nombre del archivo);
-- los otros 33 usan una imagen de ejemplo generada, con sufijo -ejemplo en
-- img/products/. De dónde sale cada una y con qué prompt: img/products/PENDIENTES.md.
-- Lo comprueba tests/visual/fotos-unicas.test.cjs.
--
-- price_per_lb NO se escribe a mano: se calcula como price_per_kg × 0.45359237
-- (1 lb = 0.45359237 kg, el mismo factor con el que se cobra). Escribirlo a mano en 87 filas es pedir un error.
--
-- Cada producto dice de qué es su precio (unidad: kg, piece o package), la
-- regla de la migración 20261113000001: "Paquete ..." es paquete salvo que
-- diga "por kilo"; Merch y Otros van por pieza; lo demás por kilo. Lo que no
-- es kg se cuenta en piezas y solo se vende por piezas; lo kg se vende por
-- dinero y por peso (este seed no siembra cortes con peso por pieza).
-- Donde el letrero dice otra cosa, manda el letrero: la chistorra, el chorizo
-- argentino y la salchicha para asar van por paquete; la tilapia, las papas y
-- el queso panela, por kilo.
--
-- min_quantity_kg lo agrega la migración 202608210001. Lo que se vende al
-- peso arranca en 0.250 kg —un cuarto de kilo, el mínimo que da el cuchillo—
-- y lo que se vende por pieza va en 0.
-- ============================================================

TRUNCATE TABLE order_items, orders, favorites, promotions, products, categories
    RESTART IDENTITY CASCADE;

-- ============================================================
-- Categorías
-- ============================================================

INSERT INTO categories (name, slug, image_url, is_active, "order") VALUES
    ('Carnes Rojas',      'carnes-rojas',      '/img/products/res.webp',            true, 1),
    ('Cortes Especiales', 'cortes-especiales', '/img/products/premium.webp',        true, 2),
    ('Cerdo',             'cerdo',             '/img/products/cerdo.webp',          true, 3),
    ('Pollo',             'pollo',             '/img/products/pollo.webp',          true, 4),
    ('Embutidos',         'embutidos',         '/img/products/embutidos.webp',      true, 5),
    ('Preparadas',        'preparadas',        '/img/products/preparadas.webp',     true, 6),
    ('Ofertas',           'ofertas',           '/img/products/premium.webp',        true, 7),
    ('Merch',             'merch',             '/img/products/merch.webp',          true, 8),
    ('Otros',             'otros',             '/img/products/otrosproductos.webp', true, 9);

-- ============================================================
-- Productos
-- ============================================================
--
-- Se insertan con SELECT sobre una lista de VALUES para dos cosas: resolver
-- category_id por slug en vez de por un número que se rompe al reordenar, y
-- derivar price_per_lb del precio por kilo.

INSERT INTO products
    (category_id, name, description, price_per_kg, price_per_lb,
     image_url, stock, min_quantity_kg, is_active,
     price_unit, stock_unit, sale_modes)
SELECT
    (SELECT id FROM categories WHERE slug = v.slug),
    v.nombre,
    v.descripcion,
    v.precio_kg,
    ROUND(v.precio_kg * 0.45359237, 2),
    v.imagen,
    v.stock,
    v.minimo,
    true,
    v.unidad,
    CASE WHEN v.unidad = 'kg' THEN 'kg' ELSE 'piece' END,
    CASE WHEN v.unidad = 'kg' THEN ARRAY['money', 'weight'] ELSE ARRAY['pieces'] END
FROM (VALUES

    -- ---------- Carnes Rojas ----------
    ('carnes-rojas', 'Bistec de Res',
     'Corte delgado de pulpa, listo para el sartén o el comal. El de diario.',
     260.00, '/img/products/res.webp', 80, 0.250, 'kg'),

    ('carnes-rojas', 'Molida de Res Especial',
     'Molida del día, sin relleno ni recortes de grasa. Para picadillo, albóndigas o hamburguesa.',
     240.00, '/img/products/molida-de-res-ejemplo.webp', 100, 0.250, 'kg'),

    ('carnes-rojas', 'Diezmillo',
     'Corte del cuarto delantero, con buen jaspeado. Aguanta cocción larga sin secarse.',
     230.00, '/img/products/diezmillo-ejemplo.webp', 60, 0.250, 'kg'),

    ('carnes-rojas', 'Falda para Deshebrar',
     'La de la tinga y los tacos de hebra. Se cuece, se deshebra y rinde.',
     240.00, '/img/products/falda-para-deshebrar-ejemplo.webp', 55, 0.250, 'kg'),

    ('carnes-rojas', 'Chambarete con Tuétano',
     'Con hueso y tuétano incluido. La base del caldo de res.',
     189.00, '/img/products/chambarete-con-tuetano-ejemplo.webp', 45, 0.500, 'kg'),

    ('carnes-rojas', 'Retazo con Hueso',
     'Para caldo y cocido. Rendidor y con sabor.',
     145.00, '/img/comercio-v1/categoria-carnes-rojas.webp', 70, 0.500, 'kg'),

    -- ---------- Cortes Especiales ----------
    ('cortes-especiales', 'Tomahawk',
     'Rib eye con el hueso largo entero. Corte de exhibición: pesa de 1.2 a 1.5 kg por pieza.',
     520.00, '/img/products/tomahawk-ejemplo.webp', 15, 0.800, 'kg'),

    ('cortes-especiales', 'Rib Eye',
     'El más jaspeado del lomo alto. La grasa se derrite adentro y lo mantiene jugoso.',
     230.00, '/img/products/tomahawk.webp', 30, 0.300, 'kg'),

    ('cortes-especiales', 'Porterhouse',
     'Dos cortes en uno, separados por el hueso en T: New York de un lado, filete del otro.',
     579.00, '/img/products/porterhouse.webp', 18, 0.400, 'kg'),

    ('cortes-especiales', 'Filete Mignon',
     'La parte más suave del animal. Poca grasa, textura de mantequilla.',
     380.00, '/img/products/filet_mignon.webp', 20, 0.250, 'kg'),

    ('cortes-especiales', 'New York Strip',
     'Lomo corto con su cordón de grasa al borde. Firme, con carácter.',
     220.00, '/img/products/new-york-strip-ejemplo.webp', 25, 0.300, 'kg'),

    ('cortes-especiales', 'Top Sirloin',
     'Sirloin de la parte alta. El equilibrio entre precio y suavidad.',
     389.00, '/img/products/top_sirloin.webp', 35, 0.300, 'kg'),

    ('cortes-especiales', 'Arrachera',
     'Diafragma marinado. Se sella rápido y se corta contra la fibra, nunca a favor.',
     270.00, '/img/products/skirt_steak.webp', 40, 0.300, 'kg'),

    ('cortes-especiales', 'Flank Steak',
     'Corte plano de la falda, de fibra larga. Ideal para asar entero y rebanar.',
     399.00, '/img/products/flak_steak.webp', 28, 0.300, 'kg'),

    -- ---------- Cerdo ----------
    ('cerdo', 'Chuleta de Cerdo',
     'Con hueso, grosor de dos dedos. Se dora por fuera y queda jugosa adentro.',
     170.00, '/img/products/cerdo.webp', 70, 0.250, 'kg'),

    ('cerdo', 'Costilla de Cerdo',
     'Costillar cortado en tiras. Para el asador o para hornear lento.',
     160.00, '/img/products/costilla-de-cerdo-ejemplo.webp', 55, 0.500, 'kg'),

    ('cerdo', 'Pierna de Cerdo sin Hueso',
     'Pulpa limpia, sin hueso. Para hornear entera o cortar en bistec.',
     179.00, '/img/products/pierna-de-cerdo-sin-hueso-ejemplo.webp', 60, 0.250, 'kg'),

    ('cerdo', 'Lomo de Cerdo',
     'Magro y parejo. Se reseca si se pasa de cocción: cuidado con el fuego.',
     170.00, '/img/comercio-v1/categoria-cerdo.webp', 50, 0.250, 'kg'),

    ('cerdo', 'Carnitas Surtidas',
     'Surtido de maciza, cuerito y buche, ya preparado. Se pide por kilo.',
     215.00, '/img/products/carnitas-surtidas-ejemplo.webp', 40, 0.250, 'kg'),

    ('cerdo', 'Manteca de Cerdo',
     'Manteca de la casa, de la fritura de carnitas. Para frijoles y tamales.',
     60.00, '/img/products/manteca-de-cerdo-ejemplo.webp', 30, 0.500, 'kg'),

    -- ---------- Pollo ----------
    -- Regla del oficio: la pierna NO se vende sola. Sale unida al muslo,
    -- que es como llega del despiece y como la pide el cliente.
    ('pollo', 'Pierna y Muslo',
     'Va siempre en pieza unida, como se despieza: la pierna no se vende suelta. Jugosa y rendidora.',
     80.00, '/img/products/pollo-detalle.webp', 150, 0.500, 'kg'),

    ('pollo', 'Pechuga Completa',
     'Pechuga entera con alas. La más magra del pollo.',
     130.00, '/img/products/pechuga-completa-ejemplo.webp', 90, 0.250, 'kg'),

    ('pollo', 'Media Pechuga sin Alas',
     'Media pechuga limpia, sin ala. Para milanesas o para rellenar.',
     140.00, '/img/products/media-pechuga-sin-alas-ejemplo.webp', 85, 0.250, 'kg'),

    ('pollo', 'Pollo Entero',
     'Pollo completo, limpio. Se lleva entero o se parte aquí sin costo.',
     119.00, '/img/comercio-v1/categoria-pollo.webp', 60, 1.000, 'kg'),

    ('pollo', 'Mitad de Pollo a lo Largo',
     'Partido de la pechuga a la rabadilla: media pechuga, un ala, pierna y muslo. Para el asador.',
     125.00, '/img/products/mitad-de-pollo-a-lo-largo-ejemplo.webp', 50, 0.500, 'kg'),

    ('pollo', 'Mitad de Pollo a lo Ancho',
     'Partido a la mitad del cuerpo: arriba las pechugas y alas, abajo piernas y muslos.',
     125.00, '/img/products/mitad-de-pollo-a-lo-ancho-ejemplo.webp', 50, 0.500, 'kg'),

    ('pollo', 'Alas Naturales',
     'Alas limpias, sin sazonar. Enteras, con los tres segmentos.',
     109.00, '/img/products/alas-naturales-ejemplo.webp', 95, 0.500, 'kg'),

    ('pollo', 'Alas Adobadas',
     'Alas en adobo de la casa, listas para el asador. Ya vienen sazonadas.',
     140.00, '/img/products/alas-adobadas-ejemplo.webp', 80, 0.500, 'kg'),

    -- ---------- Embutidos ----------
    ('embutidos', 'Salchicha Argentina',
     'Salchicha gruesa de cerdo para asador. Se abre a lo largo y va al choripán.',
     145.00, '/img/products/salchicha-argentina-ejemplo.webp', 70, 0.250, 'kg'),

    ('embutidos', 'Longaniza',
     'Longaniza de cerdo en tripa larga, sin porcionar. Se corta al gusto.',
     135.00, '/img/comercio-v1/categoria-embutidos.webp', 75, 0.250, 'kg'),

    ('embutidos', 'Tocino',
     'Tocino de panza, rebanado grueso. Para el asador o para la mañana.',
     180.00, '/img/products/tocino-ejemplo.webp', 60, 0.250, 'kg'),

    ('embutidos', 'Chistorra',
     'Chistorra delgada y curada. Se hace rápido y suelta mucha grasa con sabor.',
     85.00, '/img/products/chistorra-ejemplo.webp', 45, 0, 'package'),

    ('embutidos', 'Jamón de Pierna',
     'Jamón de pierna rebanado al momento, del grosor que pidas.',
     155.00, '/img/products/jamon-de-pierna-ejemplo.webp', 65, 0.250, 'kg'),

    -- ---------- Preparadas ----------
    ('preparadas', 'Chorizo Rojo',
     'Chorizo de cerdo con chile guajillo y pimentón. El color viene de la especia, no de colorante.',
     160.00, '/img/products/chorizo-rojo-ejemplo.webp', 90, 0.250, 'kg'),

    ('preparadas', 'Chorizo Verde',
     'Al estilo Toluca: cilantro, epazote y chile verde. Verde de hierba, no de tinte.',
     149.00, '/img/products/chorizo-verde-ejemplo.webp', 70, 0.250, 'kg'),

    ('preparadas', 'Chorizo Argentino',
     'Chorizo fresco de cerdo, poco condimentado. El del choripán.',
     140.00, '/img/products/chorizo-argentino-ejemplo.webp', 65, 0, 'package'),

    ('preparadas', 'Ranchera',
     'Longaniza ranchera en rueda, ya sazonada. Va directo a la parrilla.',
     159.00, '/img/products/embutidos.webp', 60, 0.250, 'kg'),

    ('preparadas', 'Bistec Adobado',
     'Bistec de res en adobo de la casa. Reposa mínimo doce horas antes de venderse.',
     299.00, '/img/products/preparadas.webp', 55, 0.250, 'kg'),

    ('preparadas', 'Pollo Marinado',
     'Pollo en marinada de cítricos y achiote. Para el asador, sin más trabajo.',
     139.00, '/img/products/pollo-marinado-ejemplo.webp', 70, 0.500, 'kg'),

    -- ---------- Ofertas ----------
    ('ofertas', 'Vacío en Oferta',
     'Bavette de la semana, a precio de temporada. Sujeto a existencia.',
     379.00, '/img/products/bravette_steak.webp', 20, 0.300, 'kg'),

    ('ofertas', 'Paquete Asador 4 a 6 Personas',
     'Arrachera, chorizo argentino, cebolla cambray y carbón. Precio por paquete, no por kilo.',
     1599.00, '/img/products/premium.webp', 12, 0, 'package'),

    ('ofertas', 'Paquete Parrillada Familiar 8 a 10 Personas',
     'Rib eye, costilla de cerdo, pollo marinado, embutidos surtidos y guarnición. Por paquete.',
     3249.00, '/img/comercio-v1/categoria-ofertas.webp', 8, 0, 'package'),

    ('ofertas', 'Paquete Carnitas por Kilo',
     'Kilo de carnitas surtidas con tortillas, salsa y cebolla. Encargo del día anterior.',
     389.00, '/img/products/paquete-carnitas-por-kilo-ejemplo.webp', 15, 0, 'kg'),

    -- ---------- Merch (por pieza, nunca por kilo) ----------
    ('merch', 'Gorra Bordada',
     'Gorra con el logo de la carnicería, bordado. Talla ajustable.',
     250.00, '/img/comercio-v1/categoria-merch.webp', 40, 0, 'piece'),

    ('merch', 'Hielera Rígida',
     'Hielera de 24 litros con el logo. Mantiene frío toda la jornada.',
     890.00, '/img/products/merch-detalle.webp', 10, 0, 'piece'),

    ('merch', 'Cuchillo Cebollero',
     'Cuchillo de acero inoxidable de 20 cm. El de uso diario en la tabla.',
     650.00, '/img/products/cuchillo-cebollero-ejemplo.webp', 18, 0, 'piece'),

    ('merch', 'Tabla para Picar',
     'Tabla de madera dura con canal para los jugos.',
     420.00, '/img/products/tabla-para-picar-ejemplo.webp', 22, 0, 'piece'),

    ('merch', 'Delantal de Carnicero',
     'Delantal de lona encerada, resistente a manchas.',
     380.00, '/img/products/delantal-de-carnicero-ejemplo.webp', 25, 0, 'piece'),

    -- ---------- Otros (por pieza o por bolsa) ----------
    ('otros', 'Carbón de Mezquite',
     'Bolsa de 3 kg. Prende parejo y aguanta la brasa.',
     120.00, '/img/products/carbon-de-mezquite-ejemplo.webp', 50, 0, 'piece'),

    ('otros', 'Leña de Mezquite',
     'Manojo de leña seca. Para el ahumado o para arrancar el asador.',
     95.00, '/img/products/lena-de-mezquite-ejemplo.webp', 35, 0, 'piece'),

    ('otros', 'Bolsa de Hielo',
     'Bolsa de 5 kg de hielo en cubo.',
     35.00, '/img/products/bolsa-de-hielo-ejemplo.webp', 80, 0, 'piece'),

    ('otros', 'Limón con Sal y Chile',
     'Bolsa de limón partido con sal y chile en polvo, lista para la carne asada.',
     45.00, '/img/products/limon-con-sal-y-chile-ejemplo.webp', 60, 0, 'piece'),

    ('otros', 'Cebolla Cambray',
     'Manojo de cebolla cambray con rabo, para el asador.',
     55.00, '/img/products/cebolla-cambray-ejemplo.webp', 45, 0, 'piece'),

    -- ========== Letreros de la tienda, fotos del 17 de diciembre de 2026 ==========
    -- Los productos que los letreros agregan. Van al final para no mover el id de
    -- los de arriba. Con existencia 0, porque nadie los ha contado, y sin foto (''),
    -- menos el T-Bone: el proyecto ya tenía la foto de uno.
    -- ---------- Pollo ----------
    ('pollo', 'Surtido de Pollo',
     'Piezas de pollo surtidas.',
     90.00, '', 0, 0.250, 'kg'),

    ('pollo', 'Filete de Pollo',
     'Pechuga de pollo en filetes.',
     240.00, '', 0, 0.250, 'kg'),

    ('pollo', 'Nuggets de Pollo',
     'Nuggets de pollo empanizados.',
     140.00, '', 0, 0.250, 'kg'),

    ('pollo', 'Fajita de Pollo Empanizada',
     'Tiras de pollo ya empanizadas.',
     200.00, '', 0, 0.250, 'kg'),

    ('pollo', 'Menudencia de Pollo',
     'Patas, mollejas e hígados de pollo.',
     70.00, '', 0, 0.250, 'kg'),

    -- ---------- Puerco ----------
    ('cerdo', 'Trocito de Cerdo',
     'Carne de puerco en trocitos.',
     150.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Molida de Cerdo',
     'Carne de puerco molida.',
     180.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Chuleta Ahumada',
     'Chuleta de puerco ahumada.',
     160.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Espinazo de Cerdo',
     'Espinazo de puerco, con hueso.',
     140.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Chamorro de Cerdo',
     'Chamorro de puerco, con hueso.',
     110.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Costilla de Cerdo Barbecue',
     'Costilla de puerco para barbecue.',
     170.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Costilla de Cerdo Marinada',
     'Costilla de puerco ya marinada.',
     190.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Carne al Pastor',
     'Carne de puerco adobada al pastor.',
     160.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Bistec Molido de Cerdo',
     'Bistec de puerco molido.',
     130.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Bistec de Cerdo',
     'Bistec de puerco en rebanadas.',
     150.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Bistec de Cerdo para Empanizar',
     'Bistec de puerco cortado para empanizar.',
     170.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Rellena',
     'Rellena de puerco.',
     90.00, '', 0, 0.250, 'kg'),

    ('cerdo', 'Chicharrón Prensado',
     'Chicharrón de puerco prensado.',
     170.00, '', 0, 0.250, 'kg'),

    -- ---------- Res ----------
    ('carnes-rojas', 'Molida Mixta',
     'Carne molida mixta.',
     230.00, '', 0, 0.250, 'kg'),

    ('carnes-rojas', 'Carne para Cocido',
     'Carne de res con hueso, para caldo y cocido.',
     180.00, '', 0, 0.250, 'kg'),

    ('carnes-rojas', 'Milanesa Preparada',
     'Milanesa de res ya preparada.',
     190.00, '', 0, 0.250, 'kg'),

    ('carnes-rojas', 'Hígado de Res',
     'Hígado de res por kilo.',
     110.00, '', 0, 0.250, 'kg'),

    ('cortes-especiales', 'T-Bone',
     'Corte de res con el hueso en T.',
     250.00, '/img/products/ney_york_strip.webp', 0, 0.250, 'kg'),

    ('carnes-rojas', 'Aguja de Res',
     'Corte de aguja, de res.',
     230.00, '', 0, 0.250, 'kg'),

    ('carnes-rojas', 'Costilla Norteña',
     'Costilla de res en tiras delgadas.',
     210.00, '', 0, 0.250, 'kg'),

    ('cortes-especiales', 'Picaña',
     'Corte de res con su capa de grasa.',
     270.00, '', 0, 0.250, 'kg'),

    ('carnes-rojas', 'Tripa de Res',
     'Tripa de res por kilo.',
     140.00, '', 0, 0.250, 'kg'),

    -- ---------- Otros ----------
    ('otros', 'Filete de Tilapia',
     'Filete de pescado por kilo.',
     180.00, '', 0, 0.250, 'kg'),

    ('otros', 'Papa Francesa',
     'Papas cortadas a la francesa, para freír.',
     90.00, '', 0, 0.250, 'kg'),

    ('embutidos', 'Salchicha para Asar',
     'Paquete de salchicha para el asador.',
     75.00, '', 0, 0, 'package'),

    ('otros', 'Queso Panela',
     'Queso panela por kilo.',
     140.00, '', 0, 0.250, 'kg'),

    ('otros', 'Papas Gajo',
     'Papas cortadas en gajo.',
     100.00, '', 0, 0.250, 'kg'),

    ('otros', 'Queso Asadero Grande',
     'Queso asadero, la pieza grande.',
     90.00, '', 0, 0, 'piece'),

    ('otros', 'Queso Asadero Chico',
     'Queso asadero, la pieza chica.',
     45.00, '', 0, 0, 'piece')

) AS v(slug, nombre, descripcion, precio_kg, imagen, stock, minimo, unidad);

-- ============================================================
-- Verificaciones — fallan ruidosamente si el catálogo quedó mal
-- ============================================================

DO $$
DECLARE
    v_dup INTEGER;
    v_huerfano INTEGER;
    v_categorias INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_dup FROM (
        SELECT lower(trim(name)) FROM products GROUP BY 1 HAVING COUNT(*) > 1
    ) d;
    IF v_dup > 0 THEN
        RAISE EXCEPTION 'Hay % nombres de producto duplicados', v_dup;
    END IF;

    SELECT COUNT(*) INTO v_huerfano FROM products WHERE category_id IS NULL;
    IF v_huerfano > 0 THEN
        RAISE EXCEPTION '% productos quedaron sin categoría: un slug no coincide', v_huerfano;
    END IF;

    SELECT COUNT(DISTINCT category_id) INTO v_categorias FROM products;
    IF v_categorias <> 9 THEN
        RAISE EXCEPTION 'Se esperaban 9 categorías con producto, hay %', v_categorias;
    END IF;

    RAISE NOTICE 'Seed OK: % productos en % categorías',
        (SELECT COUNT(*) FROM products), v_categorias;
END $$;

-- ============================================================
-- Saldo de apertura del libro de inventario
-- ============================================================
--
-- Regla 4: products.stock = suma de stock_movements por producto. El stock
-- sembrado arriba entra al libro como un movimiento de apertura, el mismo que
-- escribe la migración 20261128000001 para las filas que ya existían. Si la
-- tabla todavía no existe (la base de supabase/tests/correr.sh siembra antes
-- de las migraciones de comercio), no hace nada: la migración lo cubre.

DO $$
BEGIN
    IF to_regclass('public.stock_movements') IS NULL THEN
        RETURN;
    END IF;
    INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref)
    SELECT p.id, p.stock - coalesce(m.ledger, 0), 'adjustment',
           'saldo inicial: stock que existía antes del libro', 'seed'
    FROM public.products p
    LEFT JOIN (SELECT sm.product_id, sum(sm.delta) AS ledger
                 FROM public.stock_movements sm GROUP BY sm.product_id) m ON m.product_id = p.id
    WHERE p.stock <> coalesce(m.ledger, 0)
    ORDER BY p.id;
END $$;
