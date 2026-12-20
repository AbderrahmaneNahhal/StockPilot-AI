"""Use the existing private fixture provisioning with a new ledger identity."""
import sys

sys.path.insert(0, "/retrieval-recipe")
import bootstrap as retrieval_bootstrap

retrieval_bootstrap.LEDGER_ID = "stockpilot-phase3b-technical"
retrieval_bootstrap.keys()
