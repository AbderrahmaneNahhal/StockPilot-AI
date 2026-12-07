\set ON_ERROR_STOP on
SELECT collname, collprovider, collversion
FROM pg_collation WHERE collname IN ('fr-x-icu','C','pg_c_utf8')
ORDER BY collname COLLATE "C";

WITH sample(label, value, name_key) AS (
    VALUES ('lower','cahier','cahier'), ('upper','CAHIER','cahier'),
           ('accent','café','cafe'), ('plain','cafe','cafe'),
           ('darija','stilo zreq','stilo zreq'), ('ar','دفتر','دفتر'),
           ('mix','دفتر A4','دفتر a4'), ('punct','cahier-A4','cahier-a4')
)
SELECT array_agg(label ORDER BY value COLLATE "default") AS default_sort,
       array_agg(label ORDER BY value COLLATE "C") AS binary_sort,
       array_agg(label ORDER BY value COLLATE "fr-x-icu") AS french_icu,
       array_agg(label ORDER BY name_key COLLATE "C", label COLLATE "C") AS normalized_sort
FROM sample;

SELECT similarity('cahier','caiher') AS typo_fr,
       similarity('دفتر','دفتر A4') AS ar_mixed;
