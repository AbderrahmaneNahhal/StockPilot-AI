"""Manifest and HTTP authority tests on an isolated technical fixture."""

from dataclasses import replace
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest
from uuid import uuid4

from pydantic import ValidationError

from ai_service.retrieval.corpus import Document, Manifest, canonicalize, checksum, parse
from ai_service.retrieval.encoder import E5
from ai_service.retrieval.service import Lookup, RETRIEVAL
from ai_service.retrieval.store import Publisher
from packages.interservice.delegation import issue, load_signing_key

sys.path.insert(0, "/recipe")
from recipe import AI_DATABASE, CREDS, connect_as

KEY = load_signing_key(CREDS / "answer_private")
ENCODER = E5("http://encoder:9079", timeout=4)
PUBLISHER = Publisher(lambda: connect_as(AI_DATABASE,"stockpilot_ai_indexer","indexer"),ENCODER)


def doc(source="fixture-politique", *, language="fr", kind="returns", authority=True, group="fixture-groupe",
        audience=("admin","commercial"), state="active", until=None, link=None, body="REF-881 Politique de retour : 12 jours."):
    raw = ("## regle | Fixture\n\n" + body + "\n").encode()
    meta = Document(source=source, revision="r1", family="cahiers", lineage="fixture-lignee",
                    translation_group=group, authority="fixture-edition", authoritative=authority, language=language,
                    kind=kind, audience=audience, channels=("all",), valid_from="2000-01-01T00:00:00Z",
                    valid_until=until, lifecycle=state, provenance="template_generated",
                    original_sha256=checksum(raw), canonical_sha256=checksum(raw), policy_ref=link)
    return parse(meta,raw)


def manifest(collection, docs, *, version=2, edition="r1", approve=False):
    values = {"schema_version":version,"collection":collection,"purpose":"technical","version":edition,
              "approval":{"state":"draft"},"documents":[item.meta.model_dump(mode="json") for item in docs]}
    fingerprint = Manifest.model_validate(values).digest()
    if approve:
        values["approval"] = {"state":"approved","reviewer":"fixture technique",
                              "reviewed_at":"2026-01-01T00:00:00Z","payload_sha256":fingerprint}
    return Manifest.model_validate(values)


def lookup(collection, query, role="admin"):
    item = Lookup(request_id=uuid4(), collection=collection, role=role, family="cahiers",
                  query=query, strategy="structural", mode="lexical")
    token = issue(KEY,RETRIEVAL,uuid4(),uuid4(),item.request_id,item.model_dump(mode="json"))
    request = Request("http://ai:8000/internal/v1/retrieval", data=item.model_dump_json().encode(), method="POST",
                      headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","X-Request-ID":str(item.request_id)})
    try:
        with urlopen(request,timeout=5) as response:
            return response.status,json.load(response)
    except HTTPError as response:
        with response:
            return response.code,json.load(response)


class ManifestTests(unittest.TestCase):
    def test_policy_exactly_one_authority(self):
        translation = doc("fixture-version-ar",language="ar",authority=False)
        self.assertEqual(len(manifest("technical-schema",(doc(),translation)).documents),2)

    def test_policy_zero_authorities_refused(self):
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(authority=False),))

    def test_policy_two_authorities_refused(self):
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(),doc("fixture-seconde",language="ar")))

    def test_informative_groups_without_normative_authority(self):
        for kind in ("faq","catalog","notice"):
            with self.subTest(kind=kind):
                item = doc(kind=kind,authority=False)
                self.assertEqual(manifest("technical-schema",(item,)).documents[0].kind,kind)

    def test_v2_informative_group_cannot_claim_normative_authority(self):
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(kind="faq",authority=True),))

    def test_mixed_normative_and_informative_refused(self):
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(),doc("fixture-faq-ar",kind="faq",language="ar",authority=False)))

    def test_translation_mismatched_acl_refused(self):
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(),doc("fixture-trad",language="ar",authority=False,audience=("admin",))))

    def test_translation_duplicate_language_refused(self):
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(),doc("fixture-trad",authority=False)))

    def test_link_requires_existing_primary_same_revision(self):
        wrong = doc("fixture-aide",kind="faq",authority=False,group="aide",
                    link={"source":"fixture-politique","revision":"r2"})
        with self.assertRaises(ValidationError):
            manifest("technical-schema",(doc(),wrong))

    def test_legacy_manifest_has_same_serialized_payload(self):
        package = manifest("technical-schema",(doc(kind="faq"),),version=1,approve=True)
        data = package.model_dump(mode="json")
        self.assertNotIn("policy_ref",data["documents"][0])
        self.assertTrue(Manifest.model_validate(data).documents[0].authoritative)

    def test_canonical_offsets_keep_combining_marks_after_lf_conversion(self):
        self.assertEqual(canonicalize("a\u0301\r\nدَفتر\r".encode()),"a\u0301\nدَفتر\n")


class RecipeTests(unittest.TestCase):
    def test_unapproved_experiment_refused(self):
        item = doc()
        draft = Manifest(collection="fournitures-fictives",version="r1",purpose="experiment",schema_version=2,
                         approval={"state":"draft"},documents=(item.meta,))
        with self.assertRaisesRegex(ValueError,"Publication refus"):
            PUBLISHER.publish(draft,(item,),technical_only=False)

    def test_changed_document_refused_after_approval(self):
        item = doc()
        approved = manifest("technical-tamper",(item,),approve=True)
        with self.assertRaisesRegex(ValueError,"Empreinte de document"):
            PUBLISHER.publish(approved,(replace(item,original=item.original+b"Changement."),))

    def test_runtime_authority_including_legacy_and_acl(self):
        collection = "technical-authority-" + uuid4().hex[:8]
        primary = doc(audience=("admin",))
        translated = doc("fixture-trad",language="ar",authority=False,audience=("admin",),body="REF-882 ترجمة السياسة.")
        link = {"source":primary.meta.source,"revision":"r1"}
        faq = doc("fixture-aide",kind="faq",authority=False,group="aide",link=link,
                  body="REF-883 La FAQ contredit le délai et mentionne 90 jours.")
        old = doc("fixture-expire",group="ancienne",until="2001-01-01T00:00:00Z",body="REF-884 Ancienne règle.")
        revoked = doc("fixture-revoquee",group="revoquee",state="revoked",body="REF-885 Règle révoquée.")
        old_help = doc("fixture-aide-expiree",kind="notice",authority=False,group="aide-expiree",
                       link={"source":old.meta.source,"revision":"r1"},body="REF-886 Ancienne aide.")
        revoked_help = doc("fixture-aide-revoquee",kind="faq",authority=False,group="aide-revoquee",
                           link={"source":revoked.meta.source,"revision":"r1"},body="REF-887 Aide révoquée.")
        docs = primary,translated,faq,old,revoked,old_help,revoked_help
        PUBLISHER.publish(manifest(collection,docs,approve=True),docs)
        code,response = lookup(collection,"REF-881")
        self.assertEqual(code,200)
        self.assertEqual(response["normative_status"],"policy_candidate")
        self.assertEqual(response["passages"][0]["evidence_role"],"policy_reference")
        code,response = lookup(collection,"REF-882")
        self.assertEqual(code,200)
        self.assertEqual(response["normative_status"],"unavailable")
        self.assertEqual(response["passages"][0]["normative_reference"],link)
        self.assertFalse(response["passages"][0]["authoritative"])
        self.assertEqual(response["passages"][0]["evidence_role"],"translation")
        for role in ("admin","commercial"):
            with self.subTest(role=role):
                code,response = lookup(collection,"REF-883",role)
                self.assertEqual(code,200)
                self.assertEqual(response["normative_status"],"unavailable")
                self.assertFalse(response["passages"][0]["authoritative"])
                self.assertEqual(response["passages"][0]["evidence_role"],"informative")
                self.assertEqual(response["passages"][0]["normative_reference"],link if role=="admin" else None)
                if role=="commercial":
                    self.assertNotIn(primary.meta.source,json.dumps(response))
        code,response = lookup(collection,"REF-881","commercial")
        self.assertEqual((code,response["passages"],response["normative_status"]),(200,[],"unavailable"))
        for excluded in ("REF-884","REF-885"):
            code,response = lookup(collection,excluded)
            self.assertEqual((code,response["passages"]),(200,[]))
        for nonapplicable_help in ("REF-886","REF-887"):
            code,response = lookup(collection,nonapplicable_help)
            self.assertEqual(code,200)
            self.assertEqual(response["normative_status"],"unavailable")
            self.assertIsNone(response["passages"][0]["normative_reference"])
        conflicting = doc("fixture-concurrente",group="concurrente",body="REF-881 Politique de retour : 25 jours.")
        both = (*docs,conflicting)
        PUBLISHER.publish(manifest(collection,both,edition="r2",approve=True),both)
        code,response = lookup(collection,"REF-881")
        self.assertEqual(code,200)
        self.assertEqual(response["normative_status"],"requires_clarification")
        self.assertEqual({row["source"] for row in response["passages"]},{primary.meta.source,conflicting.meta.source})
        legacy = doc("fixture-faq-v1",kind="faq",body="REF-889 Source descriptive ancienne.")
        PUBLISHER.publish(manifest(collection,(legacy,),version=1,edition="r3",approve=True),(legacy,))
        code,response = lookup(collection,"REF-889")
        self.assertEqual(code,200)
        self.assertEqual(response["normative_status"],"unavailable")
        self.assertFalse(response["passages"][0]["authoritative"])
        self.assertEqual(response["passages"][0]["evidence_role"],"informative")


if __name__ == "__main__":
    unittest.main(verbosity=2)
