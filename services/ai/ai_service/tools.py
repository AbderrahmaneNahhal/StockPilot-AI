"""AI possession proof and bounded client for the private Business Service."""

from urllib.request import ProxyHandler, Request, build_opener

from packages.answer_service.http import NoRedirect
from packages.contracts.tools_v1 import TOOL_PATH, ContextOptions, Discover, OfferResult, Resolution, Resolve
from packages.interservice.delegation import ForbiddenDelegation
from packages.interservice.tools import sign_call, verify_grant


class BusinessToolClient:
    def __init__(self, origin, private_key):
        self.url = str(origin).rstrip("/") + TOOL_PATH
        self.key = private_key
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def bind(self, token, business_key, parent, request_id):
        grant = verify_grant(token, business_key, self.key.public_key())
        if (grant.parent, grant.sub, grant.sid, grant.rid) != (parent.token_id, parent.subject, parent.session, request_id):
            raise ForbiddenDelegation()
        if grant.exp > parent.expires_at:
            raise ForbiddenDelegation()

        def call(data):
            proof = sign_call(self.key, token, grant, data.model_dump(mode="json"))
            request = Request(self.url, data=data.model_dump_json().encode(), method="POST", headers={
                "Content-Type": "application/json", "X-Tool-Grant": token, "X-Tool-Proof": proof,
            })
            with self.opener.open(request, timeout=0.55) as response:
                raw = response.read(16385)
            if len(raw) > 16384:
                raise ValueError("Réponse outil hors limite.")
            model = Resolution if isinstance(data, Resolve) else ContextOptions if isinstance(data, Discover) else OfferResult
            return model.model_validate_json(raw)

        return call
