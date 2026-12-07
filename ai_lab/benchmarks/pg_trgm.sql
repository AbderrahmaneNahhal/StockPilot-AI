\set ON_ERROR_STOP on
SELECT extversion FROM pg_extension WHERE extname = 'pg_trgm';

WITH examples(label, left_text, right_text) AS (
    VALUES ('fr_accent', 'cahier quadrillé', 'cahier quadrille'),
           ('ar', 'دفتر كبير', 'دفتر صغير'),
           ('darija_latin', 'stilo zreq', 'stylo zreq'),
           ('mixte', 'دفتر A4', 'دفتر A5'),
           ('sku', 'FICT-A4-001', 'FICT-A4-002')
)
SELECT label, round(similarity(left_text, right_text)::numeric, 6), show_trgm(left_text)
FROM examples ORDER BY label COLLATE "C";

WITH samples(label, sample) AS (
    VALUES ('sku_dash', 'A-4'), ('sku_plain', 'A4'), ('fr_upper', 'CAHIER'),
           ('fr_lower', 'cahier'), ('fr_accent', 'café'), ('fr_plain', 'cafe'),
           ('ar', 'دفتر'), ('mixte', 'دفتر A4'), ('darija_latin', '9lam')
)
SELECT array_agg(label ORDER BY sample COLLATE "default", label COLLATE "C") AS default_sort
FROM samples;

SELECT collname, collprovider, collversion, pg_collation_actual_version(oid)
FROM pg_collation WHERE collname IN ('C', 'en_US.utf8')
ORDER BY collname COLLATE "C";
