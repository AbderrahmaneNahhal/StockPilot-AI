"""Preview a manually pasted message against the synthetic catalogue."""

import argparse
from dataclasses import asdict
import json
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from matching_fixtures import ISOLATED_DATABASES, isolated_url
from app.modules.catalog.match_repository import PostgresCandidates, find_supplier
from app.modules.catalog.matching import MatchInput, match
from app.modules.catalog.order_text import parse_message


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", choices=sorted(ISOLATED_DATABASES), default="stockpilot_e2e_documents_demo_test")
    parser.add_argument("--supplier", help="Nom ou code du fournisseur fictif, si connu.")
    args = parser.parse_args()
    lines = parse_message(sys.stdin.read(4001))
    with Session(create_engine(isolated_url(args.database), hide_parameters=True)) as session:
        session.execute(text("SET TRANSACTION READ ONLY"))
        if session.scalar(text("SELECT current_database()")) != args.database:
            parser.error("Connexion à une base de recette inattendue.")
        catalog = PostgresCandidates(session)
        supplier = find_supplier(session, args.supplier)
        output = [{**asdict(line), "match": match(MatchInput(line.description, packaging=line.packaging,
                  supplier_id=supplier.id if supplier else None), catalog)} for line in lines]
    print(json.dumps({"supplier_identified": bool(supplier), "draft_lines": output}, default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
