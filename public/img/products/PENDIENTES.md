# Fotos del catálogo: de dónde sale la imagen de cada producto

Cada uno de los 54 productos con foto de `supabase/seed.sql` (y de su respaldo `src/data/semillaCatalogo.json`) tiene **su propia ruta y sus propios bytes**: ningún producto comparte foto con otro. Lo comprueba `node --test tests/visual/fotos-unicas.test.cjs`.

Eduardo: «usa las que ya están en el proyecto [...] Primero asigna esas a los productos que les correspondan. Donde un producto no tenga foto propia, genera una nueva [...] marcada como de ejemplo. Nunca repitas la misma foto en dos productos.»

Resultado: **21 fotos que ya existían** (asignadas por lo que muestran, no por el nombre del archivo) y **33 fotos de ejemplo generadas**. Ninguna de las 33 es una foto del inventario real de la tienda.

## 1. Fotos existentes y el producto que muestran

| Producto | Archivo bajo `public/img/` | Qué se vio al revisarla |
|---|---|---|
| Bistec de Res | `products/res.webp` | Rebanadas de res marmoleada sobre tabla. |
| Rib Eye | `products/tomahawk.webp` | Ojo de costilla sin hueso sobre rejilla. El archivo se llamaba `tomahawk`, pero no tiene hueso largo. |
| Porterhouse | `products/porterhouse.webp` | T-bone grande con filete y strip. |
| T-Bone | `products/ney_york_strip.webp` | Corte con el hueso en T. El archivo se llama `ney_york_strip` por error. |
| Filete Mignon | `products/filet_mignon.webp` | Medallones gruesos de lomo fino. |
| Top Sirloin | `products/top_sirloin.webp` | Corte grueso sazonado, sin hueso. |
| Arrachera | `products/skirt_steak.webp` | Dos piezas planas sobre tabla (nombre del archivo conservado). |
| Flank Steak | `products/flak_steak.webp` | Pieza plana y fibrosa con romero (nombre del archivo conservado). |
| Vacío en Oferta | `products/bravette_steak.webp` | Sin cambio; ver «Dudas» abajo. |
| Chuleta de Cerdo | `products/cerdo.webp` | Charola de chuletas de cerdo. |
| Lomo de Cerdo | `comercio-v1/categoria-cerdo.webp` | Rodajas magras de lomo sin hueso, con ajo y chiles. |
| Retazo con Hueso | `comercio-v1/categoria-carnes-rojas.webp` | Trozos de res y un hueso con carne. |
| Pollo Entero | `comercio-v1/categoria-pollo.webp` | Pollo crudo completo sobre tabla (corrección previa; SHA-256 `89e09472c3e1ca7b74414079ec72c1610aeec3c102cab31c3f3dd00686aedb98`). |
| Pierna y Muslo | `products/pollo-detalle.webp` | Encuadre de las piernas y muslos del collage de pollo. |
| Ranchera | `products/embutidos.webp` | Longaniza enrollada «en rueda» sobre plato. |
| Longaniza | `comercio-v1/categoria-embutidos.webp` | Embutido rojo en tripa larga, amarrado con hilo. |
| Bistec Adobado | `products/preparadas.webp` | Dos bistecs cubiertos con adobo seco. |
| Paquete Asador 4 a 6 Personas | `products/premium.webp` | Surtido de cortes de res para el asador. |
| Paquete Parrillada Familiar 8 a 10 Personas | `comercio-v1/categoria-ofertas.webp` | Res, embutidos, pollo y leña juntos. |
| Gorra Bordada | `comercio-v1/categoria-merch.webp` | Gorra negra sobre mesa, junto a un mandil y una taza. |
| Hielera Rígida | `products/merch-detalle.webp` | Encuadre donde la hielera ocupa el primer plano. |

## 2. Fotos de ejemplo generadas (33)

Generadas en esta Mac con `mflux-generate-flux2` (FLUX.2 klein 4B, 4 bits, 4 pasos, 768 × 768), sin llamar a ninguna API externa, y convertidas a WebP con `cwebp -q 82`. Todas llevan el sufijo `-ejemplo` y **son ilustraciones de referencia, no el producto**: no deben presentarse como la foto real del corte (LFPC art. 32). Cuando la carnicería tenga una foto real, se sustituye el archivo y se quita el sufijo en `supabase/seed.sql` y `src/data/semillaCatalogo.json`.

Tratamiento común a todas: «professional food photography, rustic dark wooden table, kraft paper, soft natural window light from the left, shallow depth of field, moody warm tones, no text, no logo, no people», añadido al final del prompt de la fila.

| Producto | Archivo en `products/` | Semilla | Prompt (antes del tratamiento común) |
|---|---|---|---|
| Molida de Res Especial | `molida-de-res-ejemplo.webp` | 101 | a heap of fresh raw ground beef on kraft paper, no packaging |
| Diezmillo | `diezmillo-ejemplo.webp` | 203 | a raw beef chuck steak slice, thick, red meat with white marbling streaks and a bit of fat, raw not cooked |
| Falda para Deshebrar | `falda-para-deshebrar-ejemplo.webp` | 103 | a raw flat beef plate skirt cut, long muscle fibers, ready for slow cooking |
| Chambarete con Tuétano | `chambarete-con-tuetano-ejemplo.webp` | 201 | a thick cross-cut beef shank slice (osso buco style) showing a round bone with marrow in the center, raw |
| Tomahawk | `tomahawk-ejemplo.webp` | 124 | a raw bone-in tomahawk ribeye steak with a long frenched rib bone |
| New York Strip | `new-york-strip-ejemplo.webp` | 304 | a raw boneless beef new york strip steak, bright red uncooked meat with a white fat cap along one long edge, not seared |
| Costilla de Cerdo | `costilla-de-cerdo-ejemplo.webp` | 202 | raw pork spare ribs rack cut into strips, with the rib bones clearly visible, raw pink meat |
| Pierna de Cerdo sin Hueso | `pierna-de-cerdo-sin-hueso-ejemplo.webp` | 106 | a large raw boneless pork leg roast, tied lean meat |
| Carnitas Surtidas | `carnitas-surtidas-ejemplo.webp` | 107 | a pile of cooked mexican carnitas assortment, shredded golden pork pieces, in a clay dish |
| Manteca de Cerdo | `manteca-de-cerdo-ejemplo.webp` | 108 | a rustic jar of white pork lard, lid open, wooden spoon |
| Pechuga Completa | `pechuga-completa-ejemplo.webp` | 301 | a raw bone-in chicken breast with the rib cage and both wing joints attached, skin on, seen from above, no legs |
| Media Pechuga sin Alas | `media-pechuga-sin-alas-ejemplo.webp` | 111 | a single raw skinless chicken breast half, clean, no wing |
| Mitad de Pollo a lo Largo | `mitad-de-pollo-a-lo-largo-ejemplo.webp` | 302 | half of a raw chicken split lengthwise through the backbone, one breast, one wing, one thigh and one drumstick visible, cut face showing the bones |
| Mitad de Pollo a lo Ancho | `mitad-de-pollo-a-lo-ancho-ejemplo.webp` | 303 | two raw chicken pieces side by side: the upper half of a chicken cut across the body with breasts and wings, and the lower half with two thighs and drumsticks |
| Alas Naturales | `alas-naturales-ejemplo.webp` | 114 | raw natural chicken wings, whole with three segments, unseasoned |
| Alas Adobadas | `alas-adobadas-ejemplo.webp` | 115 | raw chicken wings coated in red adobo marinade, ready for the grill |
| Salchicha Argentina | `salchicha-argentina-ejemplo.webp` | 116 | thick raw argentine pork sausages for the grill, three links |
| Tocino | `tocino-ejemplo.webp` | 117 | thick sliced raw bacon strips laid on kraft paper |
| Chistorra | `chistorra-ejemplo.webp` | 118 | thin cured chistorra sausage, a coiled thin red sausage |
| Jamón de Pierna | `jamon-de-pierna-ejemplo.webp` | 119 | freshly sliced ham from the leg, pink thin slices on paper |
| Chorizo Rojo | `chorizo-rojo-ejemplo.webp` | 120 | raw red pork chorizo links colored by guajillo chile, with dried guajillo chiles |
| Chorizo Verde | `chorizo-verde-ejemplo.webp` | 121 | green toluca-style chorizo links, with cilantro and green chiles |
| Chorizo Argentino | `chorizo-argentino-ejemplo.webp` | 122 | fresh argentine chorizo links, lightly seasoned, pale pink |
| Pollo Marinado | `pollo-marinado-ejemplo.webp` | 123 | raw chicken pieces marinated in citrus and achiote, orange red, on kraft paper |
| Paquete Carnitas por Kilo | `paquete-carnitas-por-kilo-ejemplo.webp` | 109 | a kilo of carnitas wrapped in kraft paper next to corn tortillas, red salsa and chopped onion |
| Cuchillo Cebollero | `cuchillo-cebollero-ejemplo.webp` | 126 | a stainless steel 20 cm chef knife with black handle on a wooden cutting board |
| Tabla para Picar | `tabla-para-picar-ejemplo.webp` | 127 | a hardwood butcher cutting board with a juice groove, empty |
| Delantal de Carnicero | `delantal-de-carnicero-ejemplo.webp` | 128 | a waxed canvas butcher apron folded on the table, leather straps |
| Carbón de Mezquite | `carbon-de-mezquite-ejemplo.webp` | 129 | a paper bag of mesquite charcoal with lumps of charcoal spilling out |
| Leña de Mezquite | `lena-de-mezquite-ejemplo.webp` | 130 | a bundle of dry mesquite firewood logs tied with twine |
| Bolsa de Hielo | `bolsa-de-hielo-ejemplo.webp` | 131 | a plastic bag of ice cubes, 5 kg bag |
| Limón con Sal y Chile | `limon-con-sal-y-chile-ejemplo.webp` | 132 | cut limes with coarse salt and red chili powder in a small bag |
| Cebolla Cambray | `cebolla-cambray-ejemplo.webp` | 133 | a bunch of spring onions with green stalks and white bulbs |

Se regeneraron con otra semilla y otro prompt porque la primera toma no mostraba el corte: Chambarete con Tuétano (201), Costilla de Cerdo (202), Diezmillo (203), Pechuga Completa (301), Mitad de Pollo a lo Largo (302), Mitad de Pollo a lo Ancho (303) y New York Strip (304). La tabla de arriba lista la semilla y el prompt que se usó al final.

## 3. Sin foto todavía (33)

Son los productos que agregaron los letreros de la tienda (fotos del 17 de diciembre de 2026). No se les generó
imagen: falta tomarles la foto en la tienda. Al poner una, se quita de esta lista.

- [ ] Surtido de Pollo
- [ ] Filete de Pollo
- [ ] Nuggets de Pollo
- [ ] Fajita de Pollo Empanizada
- [ ] Menudencia de Pollo
- [ ] Trocito de Cerdo
- [ ] Molida de Cerdo
- [ ] Chuleta Ahumada
- [ ] Espinazo de Cerdo
- [ ] Chamorro de Cerdo
- [ ] Costilla de Cerdo Barbecue
- [ ] Costilla de Cerdo Marinada
- [ ] Carne al Pastor
- [ ] Bistec Molido de Cerdo
- [ ] Bistec de Cerdo
- [ ] Bistec de Cerdo para Empanizar
- [ ] Rellena
- [ ] Chicharrón Prensado
- [ ] Molida Mixta
- [ ] Carne para Cocido
- [ ] Milanesa Preparada
- [ ] Hígado de Res
- [ ] Aguja de Res
- [ ] Costilla Norteña
- [ ] Picaña
- [ ] Tripa de Res
- [ ] Filete de Tilapia
- [ ] Papa Francesa
- [ ] Salchicha para Asar
- [ ] Queso Panela
- [ ] Papas Gajo
- [ ] Queso Asadero Grande
- [ ] Queso Asadero Chico

## 4. Dudas que conviene que Eduardo mire

- **Cortes de ejemplo débiles:** Costilla de Cerdo no deja ver los huesos, Mitad de Pollo a lo Largo y a lo Ancho son aproximaciones, y Tomahawk y Chistorra salen más cocidos de lo que serían crudos. El modelo sigue bien la luz y el fondo, pero no el corte exacto. Son los primeros a reemplazar con fotos reales.
- **Vacío en Oferta** conserva `bravette_steak.webp`: la sección redonda muestra músculos separados por grasa, no la pieza plana de bavette que dice el catálogo. No había mejor candidata entre las fotos existentes.
- **Arrachera y Flank Steak** conservan sus archivos; la pieza de `flak_steak.webp` es la que más se parece a arrachera, y la de `skirt_steak.webp` a un bavette. Revisar con la carnicería cuál va con cuál.
- **Sin producto en el catálogo:** `products/rib-eye.webp` muestra otro T-bone y queda sin usar; `comercio-v1/categoria-preparadas.webp` (cerdo y bistec en adobo), `comercio-v1/categoria-otros.webp` (huevos, queso, leche) y `comercio-v1/categoria-cortes-especiales.webp` (un filete con mantequilla) se quedaron sin usar. Los collages de `products/` (`pollo`, `merch`, `otrosproductos`, `frutasverduras`) y las variantes `-alto`/`-detalle` son recortes de la misma escena que los originales, así que tampoco se reutilizaron.
- `otrosproductos.webp` (salsas, frijol, arroz) y `frutasverduras.webp` no corresponden a ningún producto del catálogo actual; por eso Limón con Sal y Chile, Cebolla Cambray, Carbón, Leña y Bolsa de Hielo tienen foto de ejemplo propia.
- Los nueve PNG de `carrusel_products/` son copias byte a byte de los PNG homónimos de `products/`; no aportan fotos nuevas.

Al incorporar una foto real: comprobar la imagen contra el producto, actualizar `supabase/seed.sql` y `src/data/semillaCatalogo.json` y ejecutar `node --test tests/visual/fotos-unicas.test.cjs`.
