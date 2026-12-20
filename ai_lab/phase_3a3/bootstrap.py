"""Create private identities for the separate 3A.3 development recipe."""
import sys

sys.path.insert(0, "/retrieval-recipe")
import bootstrap as retrieval_bootstrap

if __name__ == "__main__":
    retrieval_bootstrap.LEDGER_ID = "stockpilot-phase3a3-technical"
    retrieval_bootstrap.keys()
