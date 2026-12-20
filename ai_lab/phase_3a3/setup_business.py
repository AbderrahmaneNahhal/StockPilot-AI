"""Reuse the qualified school supplies fixture, adding one fictitious pen reference."""
import sys
from uuid import UUID

sys.path.insert(0, "/tools-recipe")
from setup import setup
from recipe import BUSINESS, FIXTURE_USER, admin


if __name__ == "__main__":
    setup()
    with admin(BUSINESS) as db:
        product, category = UUID(int=104), UUID(int=401)
        db.execute("""INSERT INTO products (id,sku,name,name_key,description,category_id,is_active,characteristics)
                      VALUES (%s,'ECOLE-STY-1','Stylo bleu fictif','stylo bleu fictif','',%s,true,'{}') ON CONFLICT DO NOTHING""", (product, category))
        for item, name, unit, factor, reference in ((604, "Pièce", "OTHER", 1, True), (204, "Carton", "CARTON", 20, False), (205, "Boîte", "BOX", 10, False)):
            db.execute("""INSERT INTO product_packagings (id,product_id,name,name_key,unit,factor,is_reference)
                          VALUES (%s,%s,%s,lower(%s),%s,%s,%s) ON CONFLICT DO NOTHING""",
                       (UUID(int=item), product, name, name, unit, factor, reference))
        db.execute("""INSERT INTO stock_balances (product_id,location_id,saleable,damaged,quarantine,reserved,initialized)
                      VALUES (%s,%s,80,0,0,5,true) ON CONFLICT DO NOTHING""", (product, UUID(int=301)))
        # Technical alias fixtures exercise the existing catalogue resolution rules. They are
        # attributed to the fictitious recipe account, never to a human evaluation annotator.
        for alias_id, product_id, label in ((701, 101, "cahier"), (702, 102, "cahier"), (704, 104, "stylo")):
            db.execute("""INSERT INTO product_aliases (id,product_id,original,normalized,language,source,status,validated_by)
                          VALUES (%s,%s,%s,%s,'fr','fixture','VALIDATED',(SELECT id FROM users WHERE username=%s))
                          ON CONFLICT DO NOTHING""", (UUID(int=alias_id), UUID(int=product_id), label, label, FIXTURE_USER))
