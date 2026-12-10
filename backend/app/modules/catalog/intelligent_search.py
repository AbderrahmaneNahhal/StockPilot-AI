"""Use the private qualified encoder when available and preserve the lexical result."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException as TransportError
from threading import BoundedSemaphore
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.schema import has_tables
from app.modules.catalog.hybrid_rank import EncoderSaturated, EncoderUnavailable, merge_candidates, with_lexical_fallback
from app.modules.catalog.match_repository import PostgresCandidates, load_candidates
from app.modules.catalog.matching import MatchInput, match
from app.modules.catalog.vector_search import Space, VectorStore, vector_literal

E5_SPACE = Space("intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3", 384, "text-rgb-v1-fp32")
ENCODER_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="catalog-encoder")
ENCODER_SLOT = BoundedSemaphore(4)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class LocalEncoder:
    def __init__(self, origin: str, timeout=.35):
        self.origin = origin
        self.timeout = timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def text(self, values, *, query):
        # urllib's socket timeout does not bound DNS resolution. Limit the
        # response deadline, blocking calls and queued work independently.
        if not ENCODER_SLOT.acquire(blocking=False):
            raise EncoderSaturated("Encodeur occupé.")
        try:
            pending = ENCODER_POOL.submit(self.request_vectors, values, query)
        except RuntimeError as error:
            ENCODER_SLOT.release()
            raise EncoderUnavailable() from error
        pending.add_done_callback(lambda _: ENCODER_SLOT.release())
        return pending.result(timeout=self.timeout)

    def request_vectors(self, values, query):
        request = Request(self.origin + "/encode", data=json.dumps({"values": values, "query": query}).encode(),
                          headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                body = json.loads(response.read(512 * 1024))
            if (body["repo"], body["revision"], body["dimensions"]) != (E5_SPACE.model, E5_SPACE.revision, E5_SPACE.dimensions):
                raise ValueError("Espace vectoriel inattendu.")
            vectors = body["vectors"]
            if len(vectors) != len(values):
                raise ValueError("Nombre de vecteurs inattendu.")
            for vector in vectors:
                vector_literal(E5_SPACE, vector)
            return vectors
        except HTTPError as error:
            with error:
                if error.code == 429:
                    raise EncoderSaturated() from error
            raise EncoderUnavailable() from error
        except URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise TimeoutError() from error
            raise EncoderUnavailable() from error
        except (ValueError, KeyError, TypeError) as error:
            raise EncoderUnavailable() from error
        except TimeoutError:
            raise
        except (OSError, TransportError) as error:
            raise EncoderUnavailable() from error


def intelligent_match(session: Session, line: MatchInput, lexical: PostgresCandidates | None = None):
    lexical = lexical or PostgresCandidates(session)
    baseline = match(line, lexical)
    origin = get_settings().catalog_encoder_url
    if not origin or not line.description.strip() or baseline["state"] == "EXACT":
        return baseline
    if not has_tables(session.connection(), "product_embeddings"):
        return {**baseline, "fallback": "empty_index"}

    def retrieve():
        query = LocalEncoder(origin).text([line.description], query=True)[0]
        dense = VectorStore(session).search(E5_SPACE, query, kinds=("enriched", "alias"), supplier_id=line.supplier_id)
        if not dense:
            return {**baseline, "fallback": "empty_index"}
        return merge_candidates(line, baseline, {"dense": dense}, lambda ids: load_candidates(session, ids),
                                lexical.brands(line.description))

    return with_lexical_fallback(baseline, retrieve)


def catalog_query(session: Session, query: str):
    aliases_ready = has_tables(session.connection(), "product_aliases")
    lexical = PostgresCandidates(session, None if aliases_ready else {
        "sku", "barcode", "supplier_reference", "designation", "supplier_designation", "trigram", "terms",
    })
    possible_code = re.fullmatch(r"(?=.*\d)[A-Za-z0-9_./-]{5,64}", query)
    reference = query if possible_code or any(lexical.references(MatchInput(reference=query))) else None
    return intelligent_match(session, MatchInput(query, reference), lexical)
