"""Resume-safe synchronization of E5 text projections in the isolated recipe."""

import argparse
import json
import logging
from time import sleep

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.modules.catalog.intelligent_search import E5_SPACE, LocalEncoder
from app.modules.catalog.models import Product
from app.modules.catalog.vector_search import VectorStore
from app.modules.catalog.vector_sources import text_sources

logger = logging.getLogger(__name__)
RECIPE_DB = "stockpilot_e2e_phase2c1_test"


def synchronize(engine, encode):
    summary = {"stable": 0, "encoded": 0, "published": 0, "retry": 0}
    with Session(engine) as session:
        if session.scalar(text("SELECT current_database()")) != RECIPE_DB:
            raise RuntimeError("Indexation réservée à la base isolée de qualification.")
        identifiers = session.scalars(select(Product.id).order_by(Product.id)).all()
    for identifier in identifiers:
        with Session(engine) as session:
            planned = text_sources(session, identifier)
            existing = VectorStore(session).state(identifier, E5_SPACE)
        current = {source.key: source.fingerprint for source in planned}
        ready = {key: fingerprint for key, (fingerprint, status) in existing.items() if status == "READY"}
        if current == ready:
            summary["stable"] += 1
            continue
        changed = [source for source in planned if existing.get(source.key, (None,))[0] != source.fingerprint]
        vectors = {}
        for offset in range(0, len(changed), 8):
            batch = changed[offset:offset + 8]
            encoded = encode([str(source.content)[:2000] for source in batch])
            vectors.update((source.key, vector) for source, vector in zip(batch, encoded, strict=True))
        summary["encoded"] += len(vectors)
        with Session(engine) as session, session.begin():
            published = VectorStore(session).publish(identifier, E5_SPACE, planned, vectors,
                                                     lambda: text_sources(session, identifier))
            summary["published" if published else "retry"] += 1
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    if not settings.catalog_encoder_url:
        raise SystemExit("Encodeur CPU de recette requis.")
    encoder = LocalEncoder(settings.catalog_encoder_url, timeout=3)
    while True:
        try:
            report = synchronize(get_engine(), lambda values: encoder.text(values, query=False))
            print(json.dumps(report), flush=True)
        except Exception as error:
            if not args.watch:
                raise
            logger.warning("catalog_index_waiting type=%s", type(error).__name__)
        if not args.watch:
            return
        sleep(15)


if __name__ == "__main__":
    main()
