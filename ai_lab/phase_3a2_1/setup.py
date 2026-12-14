"""Seed the school-supplies recipe and install its private technical registry."""

from pathlib import Path
from uuid import UUID
import sys

sys.path.insert(0, "/recipe")
from recipe import BUSINESS, FIXTURE_USER, admin, prepare_business

PRODUCT = UUID(int=101)
SECOND = UUID(int=102)
HIDDEN = UUID(int=103)
PACK = UUID(int=201)
LOCATION = UUID(int=301)
EMPTY = UUID(int=302)
VEHICLE = UUID(int=303)


def setup():
    prepare_business()
    with admin(BUSINESS) as db:
        db.execute(Path(__file__).with_name("tools.sql").read_text(encoding="utf-8"))
        category = UUID(int=401)
        db.execute("INSERT INTO categories (id,name,name_key) VALUES (%s,'Papeterie fictive','papeterie fictive') "
                   "ON CONFLICT DO NOTHING", (category,))
        for product, sku, label, visible in (
            (PRODUCT, "ECOLE-CAH-1", "Cahier A5 fictif", True),
            (SECOND, "ECOLE-CAH-2", "Cahier A4 fictif", True),
            (HIDDEN, "ECOLE-CAH-0", "Cahier A3 fictif", False),
        ):
            db.execute("""INSERT INTO products (id,sku,name,name_key,description,category_id,is_active,characteristics)
                          VALUES (%s,%s,%s,lower(%s),'',%s,%s,'{}') ON CONFLICT DO NOTHING""",
                       (product, sku, label, label, category, visible))
            db.execute("""INSERT INTO product_packagings (id,product_id,name,name_key,unit,factor,is_reference)
                          VALUES (%s,%s,'Pièce','piece','OTHER',1,true) ON CONFLICT DO NOTHING""",
                       (UUID(int=product.int+500), product))
        db.execute("""INSERT INTO product_packagings (id,product_id,name,name_key,unit,factor,is_reference)
                      VALUES (%s,%s,'Carton','carton','CARTON',12,false) ON CONFLICT DO NOTHING""", (PACK, PRODUCT))
        for place, label, kind in ((LOCATION,"Nord","WAREHOUSE"), (EMPTY,"Sud","WAREHOUSE"), (VEHICLE,"Camion","VEHICLE")):
            db.execute("""INSERT INTO stock_locations
                          (id,code,name,type,address,description,vehicle_plate,sales_agent_id,is_active)
                          VALUES (%s,%s,%s,%s,'','','',CASE WHEN %s = 'VEHICLE'
                          THEN (SELECT id FROM users WHERE username=%s) END,true) ON CONFLICT DO NOTHING""",
                       (place, label.upper(), label, kind, kind, FIXTURE_USER))
        db.execute("""INSERT INTO stock_balances
                      (product_id,location_id,saleable,damaged,quarantine,reserved,initialized)
                      VALUES (%s,%s,30,5,8,5,true) ON CONFLICT DO NOTHING""", (PRODUCT, LOCATION))


if __name__ == "__main__":
    setup()
