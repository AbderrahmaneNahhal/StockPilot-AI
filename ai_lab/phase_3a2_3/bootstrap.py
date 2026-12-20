"""Create new fixture-only credentials and a separate revocation ledger."""
import sys

sys.path.insert(0, "/retrieval-recipe")
import bootstrap as retrieval_bootstrap


if __name__ == "__main__":
    retrieval_bootstrap.LEDGER_ID = "stockpilot-phase3a23-technical"
    retrieval_bootstrap.keys()
