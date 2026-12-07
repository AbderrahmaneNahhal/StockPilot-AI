"""Charge les exemples de catalogue dans la seule base fictive de recette."""

from uuid import uuid4

from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.domain import normalize_name
from app.db.session import get_engine
from app.modules.auth.models import User
from app.modules.auth.security import hash_password
from app.modules.catalog.images import image_path
from app.modules.catalog.models import Brand, Category
from app.modules.catalog.schemas import ProductCreate
from app.modules.catalog.service import save_product


def seed(samples, username, password):
    with Session(get_engine()) as session, session.begin():
        if session.scalar(text("SELECT current_database()")) != "stockpilot_recipe_test":
            raise RuntimeError("Base de recette fictive requise")
        if session.scalar(select(User.id).where(User.username == username)):
            return
        category = Category(name="Papeterie fictive", name_key=normalize_name("Papeterie fictive"))
        brand = Brand(name="Marque fictive", name_key=normalize_name("Marque fictive"))
        viewer = User(username=username, password_hash=hash_password(password),
                      role="SALES_AGENT", display_name="Recette fictive Phase 2.2")
        session.add_all((category, brand, viewer))
        session.flush()
        extras = [
            {"sku": f"REC-Z{number:02}", "name": f"Papier témoin {number:02}"}
            for number in range(1, 11)
        ]
        for sample in samples + extras:
            product = save_product(
                session,
                ProductCreate(
                    **sample, category_id=category.id, brand_id=brand.id,
                    packagings=[
                        {"name": "Boîte", "unit": "BOX", "factor": "1", "is_reference": True},
                        {"name": "Carton", "unit": "CARTON", "factor": "12"},
                    ],
                ),
                None,
                do_commit=False,
                is_demo=True,
            )
            if sample["sku"] == "REC-02":
                product.image_key = uuid4().hex + ".jpg"
                Image.new("RGB", (64, 64), "#276758").save(image_path(product.image_key))
