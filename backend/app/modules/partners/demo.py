from sqlalchemy import select
from app.core.config import get_settings
from app.modules.catalog.models import Product
from app.modules.partners.models import Customer, Supplier, ProductSupplier
from app.modules.partners.schemas import CustomerCreate, SupplierCreate, AssociationInput
from app.modules.partners.service import save_contact, save_association


def seed_partners(session):
    if get_settings().app_env not in {"development", "test"}:
        raise ValueError("Démonstration réservée au développement et aux tests.")
    from sqlalchemy import text

    session.execute(text("SELECT pg_advisory_xact_lock(71003)"))
    customers = suppliers = links = 0
    for index in range(1, 16):
        code = f"CLI-DEMO-{index:03d}"
        if not session.scalar(select(Customer.id).where(Customer.code == code)):
            save_contact(
                session,
                Customer,
                CustomerCreate(
                    code=code,
                    name=f"[FICTIF] Client exemple {index}",
                    city=["Casablanca", "Rabat", "Fès", "Marrakech", "Tanger"][index % 5],
                    classification=["Papeterie", "Librairie", "École", "Revendeur", "Autre"][
                        index % 5
                    ],
                    customer_type="INDIVIDUAL" if index % 5 == 0 else "PROFESSIONAL",
                    is_active=index % 7 != 0,
                ),
                None,
                do_commit=False,
            )
            customers += 1
    choices = []
    for index in range(1, 9):
        code = f"FOU-DEMO-{index:03d}"
        supplier = session.scalar(select(Supplier).where(Supplier.code == code))
        if supplier is None:
            supplier = save_contact(
                session,
                Supplier,
                SupplierCreate(
                    code=code,
                    name=f"[FICTIF] Fournisseur exemple {index}",
                    city=["Casablanca", "Rabat", "Tanger"][index % 3],
                    country="Maroc" if index < 8 else "Pays fictif de démonstration",
                    is_active=index != 7,
                ),
                None,
                do_commit=False,
            )
            suppliers += 1
        choices.append(supplier)
    session.flush()
    # Associer uniquement les produits de démonstration : jamais les produits existants réels.
    for product in session.scalars(
        select(Product).where(Product.is_demo).order_by(Product.sku).limit(10)
    ):
        for index, supplier in enumerate(choices[:2], 1):
            reference = f"FICTIF-{product.sku}-{index}"
            if not session.scalar(
                select(ProductSupplier.id).where(
                    ProductSupplier.product_id == product.id,
                    ProductSupplier.supplier_id == supplier.id,
                    ProductSupplier.reference == reference,
                )
            ):
                save_association(
                    session,
                    product.id,
                    AssociationInput(
                        supplier_id=supplier.id,
                        reference=reference,
                        designation=f"[FICTIF] Référence propre au fournisseur {index}",
                    ),
                    None,
                    do_commit=False,
                )
                links += 1
    session.commit()
    print(
        f"Démonstration FICTIVE : {customers} clients, {suppliers} fournisseurs, {links} associations ajoutés ; aucun compte ni transaction."
    )


def cleanup_batches(session, apply=False):
    from app.modules.transfers.models import ImportBatch
    from app.modules.auth.security import now

    batches = list(
        session.scalars(
            select(ImportBatch).where(
                ImportBatch.expires_at < now(), ImportBatch.status == "PREVIEW"
            )
        )
    )
    if apply:
        for batch in batches:
            batch.payload = []
            batch.report = {**batch.report, "sample": [], "issues": []}
            batch.status = "EXPIRED"
        session.commit()
    print(
        f"Lots temporaires expirés : {len(batches)}. "
        + (
            "Contenu temporaire effacé, historique conservé."
            if apply
            else "Simulation sans modification."
        )
    )
