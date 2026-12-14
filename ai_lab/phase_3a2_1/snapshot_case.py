"""Prove the composite read excludes a concurrent fixture update."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys
from uuid import uuid4

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.modules.ai_gateway.tool_authorization import authorization_epoch
from app.modules.ai_gateway.tools_routes import snapshot_read
from app.modules.auth.models import User
from packages.contracts.tools_v1 import Offer
from setup import LOCATION, PACK, PRODUCT

sys.path.insert(0, "/recipe")
from recipe import BUSINESS, BUSINESS_ROLE, FIXTURE_USER, admin, business_url


def main():
    engine = create_engine(business_url(BUSINESS, BUSINESS_ROLE, "business_db"), hide_parameters=True)
    sid = uuid4()
    with admin(BUSINESS) as conn:
        subject = conn.execute("SELECT id FROM users WHERE username=%s", (FIXTURE_USER,)).fetchone()[0]
        conn.execute("""INSERT INTO auth_sessions (id,user_id,refresh_hash,csrf_hash,expires_at)
                        VALUES (%s,%s,'fixture','fixture',%s)""",
                     (sid,subject,datetime.now(timezone.utc)+timedelta(minutes=2)))
    with Session(engine) as session:
        epoch = authorization_epoch(session.get(User, subject))
        session.rollback()
        changed = False

        def mutate(connection, cursor, statement, params, ctx, many):
            nonlocal changed
            if changed or "product_packagings.factor" not in statement:
                return
            changed = True
            with admin(BUSINESS) as writer:
                writer.execute("UPDATE product_packagings SET factor=10, version=2 WHERE id=%s", (PACK,))
                writer.execute("UPDATE stock_balances SET saleable=40, version=1 WHERE product_id=%s AND location_id=%s",
                               (PRODUCT, LOCATION))

        event.listen(engine,"after_cursor_execute",mutate)
        call = Offer(request_id=uuid4(),product_id=PRODUCT,packaging_id=PACK,location_id=LOCATION)
        caps = ("catalog.packaging.read","stock.available.read")
        try:
            old = snapshot_read(session,subject,sid,epoch,caps,call)
            new = snapshot_read(session,subject,sid,epoch,caps,call)
            assert changed
            assert (old.packaging.units_per_pack.amount,old.stock.quantity.amount) == (Decimal(12),Decimal(25))
            assert (new.packaging.units_per_pack.amount,new.stock.quantity.amount) == (Decimal(10),Decimal(35))
        finally:
            with admin(BUSINESS) as writer:
                writer.execute("UPDATE product_packagings SET factor=12, version=1 WHERE id=%s", (PACK,))
                writer.execute("UPDATE stock_balances SET saleable=30, version=0 WHERE product_id=%s AND location_id=%s",
                               (PRODUCT, LOCATION))
                writer.execute("UPDATE auth_sessions SET revoked=true WHERE id=%s",(sid,))
    engine.dispose()
    Path("/evidence21/snapshot.json").write_text(json.dumps(
        {"isolation":"REPEATABLE READ READ ONLY","old_pair":["12","25"],"next_pair":["10","35"],"fixtures_restored":True},
        indent=2)+"\n")
    print("snapshot qualified")


if __name__ == "__main__":
    main()
