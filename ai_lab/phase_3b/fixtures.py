"""Independent technical policies, with a contradictory variant for abstention."""
from datetime import datetime, timezone
from uuid import uuid4
import sys

from ai_service.retrieval.corpus import Approval, Manifest
from ai_service.retrieval.encoder import E5
from ai_service.retrieval.store import Publisher

sys.path.insert(0, "/conversation-recipe")
from fixtures import policy
from recipe import AI_DATABASE, connect_as

run = uuid4().hex[:10]
documents = (
    policy(f"stylo-bleu-{run}", "stylos-fictifs", 8, "du stylo bleu",
           "carton extérieur ouvert admis si les lots restent scellés.", "un sachet vendu en lot est ouvert."),
    policy(f"stylo-noir-a-{run}", "stylos-conflit", 9, "du stylo noir", "lots scellés.", "un lot est ouvert."),
    policy(f"stylo-noir-b-{run}", "stylos-conflit", 16, "du stylo noir", "lots scellés.", "un lot est ouvert."),
)
manifest = Manifest(schema_version=2, collection="technical-rag-phase3b", version=f"r-{run}", purpose="technical",
                    documents=tuple(doc.meta for doc in documents), approval=Approval(state="draft"))
manifest = manifest.model_copy(update={"approval": Approval(state="approved", reviewer="fixture technique automatique",
                                                           reviewed_at=datetime.now(timezone.utc), payload_sha256=manifest.digest())})
Publisher(lambda: connect_as(AI_DATABASE, "stockpilot_ai_indexer", "indexer"),
          E5("http://encoder:9079", timeout=12)).publish(manifest, documents)
print("Technical fixture published.")
