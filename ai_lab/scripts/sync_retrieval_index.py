"""Synchronize the E5 vector index in the isolated document recipe."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session

from benchmark_retrieval import CORPUS, index_catalog, read_corpus, write
from matching_fixtures import isolated_url, seed
from app.modules.catalog.intelligent_search import E5_SPACE
from app.modules.catalog.models import Product
from app.modules.catalog.vector_search import VectorStore
from app.modules.catalog.vector_sources import text_sources


DATABASE = "stockpilot_e2e_documents_demo_test"


def run(output, seed_demo):
    from retrieval_encoders import Encoder

    database = create_engine(isolated_url(DATABASE), hide_parameters=True)
    encoder = Encoder("e5", "cpu")
    with Session(database) as session:
        if session.scalar(text("SELECT current_database()")) != DATABASE:
            raise ValueError("Base documentaire isolée requise.")
        if seed_demo:
            catalogue, _, _ = read_corpus(CORPUS)
            seed(session, catalogue)
            for item in catalogue["products"]:
                session.execute(update(Product).where(Product.id == UUID(item["id"]), Product.description != item["description"])
                                .values(description=item["description"]))
            session.commit()
        keys = session.scalars(select(Product.id).where(Product.is_active).order_by(Product.id)).all()
    stats = []
    for offset in range(0, len(keys), 8):
        with Session(database) as session:
            stats.append(index_catalog(VectorStore(session), E5_SPACE, keys[offset:offset + 8], lambda key: text_sources(session, key),
                                       lambda values: encoder.text(values, query=False)))
            session.commit()
    result = {"model": E5_SPACE.model, "products": len(keys), "encoded": sum(part["encoded"] for part in stats),
              "segments": stats, "resources": encoder.resources()}
    write(output, result)
    print(json.dumps({key: result[key] for key in ("model", "products", "encoded")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed-demo", action="store_true")
    args = parser.parse_args()
    run(args.output, args.seed_demo)
