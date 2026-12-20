"""Business-owned reads shared by both recipe adapters."""

from decimal import Decimal
from uuid import uuid4

from sqlalchemy import and_, func, select
from sqlalchemy.orm import noload

from app.modules.catalog.match_repository import PostgresCandidates
from app.modules.catalog.matching import MatchInput, match
from app.modules.catalog.models import Product, ProductPackaging
from app.modules.stocks.models import StockBalance, StockLocation
from app.modules.stocks.queries import available_quantity, scope
from app.modules.stocks.service import exact_quantities
from packages.contracts.tools_v1 import AvailableStock, ContextOptions, Discover, FactEvidence, OfferResult, Packaging, Resolution, Resolve, VisibleOption


def resolve_product(session, data):
    line = MatchInput(description=data.label, reference=data.reference, packaging=data.packaging)
    result = match(line, PostgresCandidates(session))
    visible = [row for row in result["candidates"] if not row["conflicts"]]
    selected = result["proposed_product_id"]
    if result["state"] == "EXACT" or (result["state"] == "PROPOSED" and len(visible) == 1
                                      and {"designation", "validated_alias"} & visible[0]["sources"].keys()):
        for row in visible:
            if row["product_id"] == selected:
                return Resolution(status="unique", options=(option(row),))
    if visible and result["state"] in {"PROPOSED", "AMBIGUOUS"}:
        return Resolution(status="ambiguous", options=tuple(option(row) for row in visible))
    return Resolution(status="unavailable")


def option(row):
    return VisibleOption(id=row["product_id"], label=row["name"], reference=row["sku"])


@exact_quantities
def read_offer(session, actor, capabilities, data):
    observed = session.scalar(select(func.transaction_timestamp()))
    snapshot = uuid4()

    def fact(amount, unit, revision):
        return FactEvidence(evidence_id=uuid4(), snapshot_id=snapshot, observed_at=observed,
                            amount=amount, unit=unit, revision=str(revision))

    packaging, stock = None, None
    base_unit = session.scalar(select(ProductPackaging.name).join(Product).where(
        Product.id == data.product_id, Product.is_active, ProductPackaging.is_reference))
    if base_unit and "catalog.packaging.read" in capabilities and data.packaging_id:
        pack = session.scalar(select(ProductPackaging).where(
            ProductPackaging.product_id == data.product_id, ProductPackaging.id == data.packaging_id,
            ProductPackaging.is_active, ProductPackaging.is_saleable).options(noload(ProductPackaging.barcodes)))
        if pack:
            packaging = Packaging(packaging_id=pack.id, unit=pack.unit,
                                  units_per_pack=fact(pack.factor, base_unit, pack.version))
    if base_unit and "stock.available.read" in capabilities and data.location_id:
        row = session.execute(select(StockBalance.saleable, StockBalance.reserved, StockBalance.version)
                              .select_from(StockLocation).outerjoin(StockBalance, and_(
                                  StockBalance.location_id == StockLocation.id, StockBalance.product_id == data.product_id))
                              .where(StockLocation.id == data.location_id, StockLocation.is_active, scope(actor))).one_or_none()
        if row is not None:
            amount = available_quantity(row.saleable or Decimal(0), row.reserved or Decimal(0))
            count, remainder = divmod(amount, packaging.units_per_pack.amount) if packaging else (None, None)
            stock = AvailableStock(location_id=data.location_id, quantity=fact(amount, base_unit, row.version or 0),
                                   whole_packs=int(count) if count is not None else None, remainder=remainder)
    return OfferResult(snapshot_id=snapshot, observed_at=observed, packaging=packaging, stock=stock,
                       packaging_status="available" if packaging else "unavailable",
                       stock_status="available" if stock else "unavailable")


def discover_context(session, actor, capabilities, data):
    if not session.scalar(select(Product.id).where(Product.id == data.product_id, Product.is_active)):
        return ContextOptions()
    from app.modules.ai_gateway.conversation_routes import locations, options, packagings
    return ContextOptions(
        packagings=options(packagings(session, data.product_id, data.pack_unit))
        if data.packaging and "catalog.packaging.read" in capabilities else (),
        locations=options(locations(session, actor))
        if data.stock and "stock.available.read" in capabilities else (),
    )


def run_read(session, actor, capabilities, data):
    if isinstance(data, Resolve):
        return resolve_product(session, data)
    if isinstance(data, Discover):
        return discover_context(session, actor, capabilities, data)
    return read_offer(session, actor, capabilities, data)
