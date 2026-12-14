from threading import Event
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.core.config import get_settings
from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.hybrid_rank import EncoderSaturated, EncoderUnavailable
from app.modules.catalog.intelligent_search import E5_SPACE, LocalEncoder
from app.modules.catalog.models import Product, ProductPackaging
from app.modules.catalog.vector_search import Source, Space, VectorStore, vector_literal
from app.modules.catalog.vector_sources import text_sources
from app.modules.partners.models import Supplier
from app.modules.stocks.models import StockMovement


@pytest.fixture
def products(db, taxonomies):
    category, brand = taxonomies
    rows = [Product(sku=f"VECTEUR-{i}", name=f"Stylo de test {i}", name_key=f"stylo de test {i}",
                    category_id=category.id, brand_id=brand.id) for i in (1, 2)]
    db.add_all(rows)
    db.flush()
    for item in rows:
        db.add(ProductPackaging(product_id=item.id, name="Boîte", name_key="boite", unit="BOX", factor=1, is_reference=True))
    db.commit()
    return rows


def test_dimensions_versions_scope_and_idempotent_publication(db, products):
    one, two = products
    supplier = Supplier(code="VEC-FIC", name="Vendeur fictif", name_key="vendeur fictif")
    db.add(supplier)
    db.flush()
    store = VectorStore(db)
    space = Space("model/first", "v1", 3, "prep-v1")
    available = [Source("name", "name", "text", "A"),
                 Source("alias:fake", "alias", "text", "Nom réservé", supplier.id)]
    assert store.publish(one.id, space, available, {"name": [1, 0, 0], "alias:fake": [0, 1, 0]}, lambda: available)
    other = [Source("name", "name", "text", "B")]
    assert store.publish(two.id, space, other, {"name": [0, 1, 0]}, lambda: other)
    assert store.search(space, [0, 1, 0], kinds=("alias",)) == []
    scoped = store.search(space, [0, 1, 0], kinds=("alias",), supplier_id=supplier.id)
    assert scoped[0]["product_id"] == one.id and scoped[0]["similarity"] == 1
    assert store.search(space, [0, 1, 0], kinds=("name",))[0]["product_id"] == two.id
    for incompatible in (Space("model/first", "v2", 3, "prep-v1"), Space("model/second", "v1", 3, "prep-v1"),
                         Space("model/first", "v1", 3, "prep-v2")):
        assert store.search(incompatible, [1, 0, 0], kinds=("name",)) == []
    before = db.scalar(text("SELECT max(calculated_at) FROM product_embeddings"))
    assert store.publish(one.id, space, available, {}, lambda: available)
    assert db.scalar(text("SELECT max(calculated_at) FROM product_embeddings")) == before
    for bad in ([1, 0], [0, 0, 0], [1, float("inf"), 0]):
        with pytest.raises(ValueError):
            vector_literal(space, bad)


def test_invalidation_and_restart_recheck_live_product_and_image(db, products):
    first = products[0]
    store = VectorStore(db)
    space = Space("model/example", "v1", 2, "prep")
    source = [Source("name", "name", "text", first.name), Source("image:one", "image", "image", b"fixture")]
    assert store.publish(first.id, space, source, {"name": [1, 0], "image:one": [0, 1]}, lambda: source)
    db.commit()
    first.name = "Nouveau produit fictif"
    db.flush()
    assert store.search(space, [1, 0], kinds=("name", "image")) == []
    changed = [Source("name", "name", "text", first.name)]
    assert not store.publish(first.id, space, source, {}, lambda: changed)
    assert store.publish(first.id, space, changed, {"name": [1, 1]}, lambda: changed)
    assert store.search(space, [0, 1], kinds=("image",)) == []
    db.rollback()
    assert store.search(space, [0, 1], kinds=("image",))[0]["source_key"] == "image:one"


def test_global_alias_collision_invalidates_combined_and_excludes_ambiguous_alias(db, products, accounts):
    one, two = products
    reviewer = accounts["users"]["ADMIN"].id

    def alias(product):
        return ProductAlias(product_id=product, original="Terme global partagé", normalized="terme global partage",
                            language="fr", source="test", status="VALIDATED", validated_by=reviewer)

    db.add(alias(one.id))
    db.flush()
    original = text_sources(db, one.id)
    combined = next(source for source in original if source.kind == "combined")
    assert "partagé" in combined.content
    store = VectorStore(db)
    space = Space("model/example", "v1", 2, "prep")
    assert store.publish(one.id, space, original, {source.key: [1, 1] for source in original}, lambda: text_sources(db, one.id))
    db.add(alias(two.id))
    db.flush()
    assert store.search(space, [1, 1], kinds=("combined",)) == []
    assert "partagé" not in next(source.content for source in text_sources(db, one.id) if source.kind == "combined")


@pytest.mark.parametrize("unavailable", [None, TimeoutError, EncoderUnavailable, EncoderSaturated])
def test_intelligent_catalog_endpoint_ranks_and_falls_back_without_modifying_stock(api_client, db, auth_headers,
                                                                                   products, monkeypatch, unavailable):
    monkeypatch.setattr(get_settings(), "catalog_encoder_url", "http://catalog-encoder:9079")
    source = [Source("enriched", "enriched", "text", "Boîte de stylos")]
    dense_vector = [1] + [0] * (E5_SPACE.dimensions - 1)
    assert VectorStore(db).publish(products[0].id, E5_SPACE, source, {"enriched": dense_vector}, lambda: source)
    db.commit()
    before = [db.scalar(select(func.count()).select_from(model)) for model in (Product, StockMovement)]

    def encode(_self, values, *, query):
        assert not db.in_transaction()
        if unavailable:
            raise unavailable()
        return [dense_vector for _ in values]

    monkeypatch.setattr(LocalEncoder, "text", encode)
    endpoint = "/api/v1/products/intelligent-search"
    assert api_client.get(endpoint, params={"q": "essai"}).status_code == 401
    response = api_client.get(endpoint, params={"q": "جديد تماماً"}, headers=auth_headers())
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    result = response.json()
    assert result["state"] == "UNKNOWN" and result["proposed_product_id"] is None
    if unavailable is None:
        assert result["candidates"][0]["retrieval"]["dense"]["source_kind"] == "enriched"
    else:
        assert result["candidates"] == [] and result["fallback"] in {"encoder_unavailable", "timeout", "saturated"}
    assert [db.scalar(select(func.count()).select_from(model)) for model in (Product, StockMovement)] == before


@pytest.mark.parametrize(("failure", "fallback", "revoked"), [
    (None, None, False),
    (TimeoutError, "timeout", False),
    (EncoderUnavailable, "encoder_unavailable", False),
    (EncoderSaturated, "saturated", False),
    (None, None, True),
])
def test_catalog_search_releases_pool_and_refreshes_after_encoding(monkeypatch, failure, fallback, revoked):
    from app.modules.catalog import intelligent_search, routes
    from app.modules.catalog.matching import MatchInput

    engine = create_engine("sqlite://", poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=.05)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE fixture (snapshot INT)"))
        connection.execute(text("INSERT INTO fixture VALUES (1)"))
    principal = SimpleNamespace(role="ADMIN")
    checks = []

    def current_user(session, _credentials):
        snapshot = session.scalar(text("SELECT snapshot FROM fixture"))
        checks.append(snapshot)
        if revoked and snapshot == 2:
            raise HTTPException(401)
        return principal

    def build_input(session, query):
        return MatchInput(query), session.scalar(text("SELECT snapshot FROM fixture"))

    def encode(_self, values, *, query):
        assert query and values == ["stylo"]
        assert engine.pool.checkedout() == 0
        assert not session.in_transaction()
        # Simulate a concurrent publication using the only physical connection.
        with engine.begin() as connection:
            connection.execute(text("UPDATE fixture SET snapshot=2"))
        if failure:
            raise failure()
        return [[1.]]

    monkeypatch.setattr(get_settings(), "catalog_encoder_url", "http://catalog-encoder:9079")
    monkeypatch.setattr(routes, "current_user", current_user)
    monkeypatch.setattr(intelligent_search, "catalog_input", build_input)
    monkeypatch.setattr(intelligent_search, "has_tables", lambda *_args: True)
    monkeypatch.setattr(intelligent_search, "match", lambda _line, snapshot: {"state": "PROPOSED", "snapshot": snapshot})
    monkeypatch.setattr(intelligent_search, "combine", lambda _s, _l, snapshot, baseline, _vec: {**baseline, "dense": snapshot})
    monkeypatch.setattr(LocalEncoder, "text", encode)

    with Session(engine) as session:
        if revoked:
            with pytest.raises(HTTPException) as error:
                routes.search_products(session, Response(), credentials=None, q="stylo")
            assert error.value.status_code == 401
        else:
            answer = routes.search_products(session, Response(), credentials=None, q="stylo")
            assert answer == {"state": "PROPOSED", "snapshot": 2, **({"fallback": fallback} if fallback else {"dense": 2})}
    assert checks == [1, 2]
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_encoder_deadline_also_bounds_dns_and_rejects_extra_queued_work(monkeypatch):
    from threading import BoundedSemaphore
    from app.modules.catalog import intelligent_search

    monkeypatch.setattr(intelligent_search, "ENCODER_SLOT", BoundedSemaphore(1))
    released, completed = Event(), Event()

    def slow(_self, _values, _query):
        try:
            released.wait(timeout=3)
        finally:
            completed.set()

    monkeypatch.setattr(LocalEncoder, "request_vectors", slow)
    instance = LocalEncoder("http://catalog-encoder:9079", timeout=.01)
    try:
        with pytest.raises(TimeoutError):
            instance.text(["fictif"], query=True)
        with pytest.raises(EncoderUnavailable):
            instance.text(["fictif"], query=True)
    finally:
        released.set()
        assert completed.wait(timeout=2)
