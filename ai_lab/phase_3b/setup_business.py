"""Fictitious BIC colour variants and isolated sale-agent stock."""
import runpy
import sys
from uuid import UUID

sys.path.insert(0, "/recipe")
from recipe import BUSINESS, DENIED_USER, FIXTURE_USER, admin

runpy.run_path("/conversation-recipe/setup_business.py", run_name="__main__")
with admin(BUSINESS) as db:
    db.execute("UPDATE users SET role='SALES_AGENT', updated_at=now() WHERE username=%s", (FIXTURE_USER,))
    db.execute("UPDATE users SET role='ADMIN', updated_at=now() WHERE username=%s", (DENIED_USER,))
    db.execute("UPDATE products SET name='Stylo BIC bleu fictif', name_key='stylo bic bleu fictif' WHERE id=%s", (UUID(int=104),))
    db.execute("""INSERT INTO products (id,sku,name,name_key,description,category_id,is_active,characteristics)
                  VALUES (%s,'ECOLE-STY-2','Stylo BIC noir fictif','stylo bic noir fictif','',%s,true,'{}')
                  ON CONFLICT DO NOTHING""", (UUID(int=105), UUID(int=401)))
    for item, name, unit, factor, base in ((605, "Pièce", "OTHER", 1, True), (206, "Carton", "CARTON", 25, False)):
        db.execute("""INSERT INTO product_packagings (id,product_id,name,name_key,unit,factor,is_reference)
                      VALUES (%s,%s,%s,lower(%s),%s,%s,%s) ON CONFLICT DO NOTHING""",
                   (UUID(int=item), UUID(int=105), name, name, unit, factor, base))
    db.execute("""INSERT INTO product_aliases (id,product_id,original,normalized,language,source,status,validated_by)
                  VALUES (%s,%s,'stylo','stylo','fr','fixture','VALIDATED',(SELECT id FROM users WHERE username=%s))
                  ON CONFLICT DO NOTHING""", (UUID(int=705), UUID(int=105), FIXTURE_USER))
    for product, saleable in ((104, 80), (105, 55)):
        db.execute("""INSERT INTO stock_balances (product_id,location_id,saleable,damaged,quarantine,reserved,initialized)
                      VALUES (%s,%s,%s,0,0,5,true) ON CONFLICT DO NOTHING""",
                   (UUID(int=product), UUID(int=303), saleable))
