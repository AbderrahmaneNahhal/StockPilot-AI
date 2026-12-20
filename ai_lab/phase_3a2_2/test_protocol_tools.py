"""Technical tests for metric denominators and isolation of the final partition."""

from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from annotation import Annotation, Span, checked_rows
from compare import development, measure, select, validation
from final_seal import checksum, open_for_final_qualification, seal


class ProtocolTests(unittest.TestCase):
    def test_matrix_limits(self):
        self.assertEqual(len(development()),8)
        self.assertEqual(len(validation(("structural","sliding"))),18)
        with self.assertRaises(ValueError):
            select([], "test")
        with self.assertRaises(ValueError):
            list(checked_rows(Path("absent"),"test",None,()))

    def test_absent_evidence_stays_in_denominator(self):
        clause = Span(source="fiction",revision="r1",section="clause",start=1,end=5)
        exception = Span(source="fiction",revision="r1",section="exception",start=10,end=15)
        row = Annotation(id="fiction-one",group="fiction",family="fiction",language="fr",role="admin",
                         channel="all",question="Fixture",origin="template_generated",outcome="resolved",
                         evidence_units=((clause,),(exception,)),clause_exception_pairs=((0,1),))
        result = {"passages":[clause.model_dump(),exception.model_dump()],"ranked":[clause.model_dump(),exception.model_dump()]}
        stats = measure(((row,result),(row,None),(row,{"passages":result["passages"],"fallback":"e5_unavailable"})))
        self.assertEqual(stats["completeness"],Fraction(1,3))
        self.assertEqual(stats["coretrieval"],Fraction(1,3))
        self.assertEqual(stats["recall@5"],Fraction(1,3))

    def test_seal_requires_exact_signed_configuration(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"technical.sealed"
            key = bytes(range(32))  # Only this ephemeral test artifact.
            digest = seal("G",b"synthetic test of the encryption format",key,path)
            signer = Ed25519PrivateKey.generate()
            public = signer.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
            raw = path.read_bytes()
            config = b"synthetic config"
            receipt = json.dumps({"purpose":"joint-final-qualification-3a23","configuration_sha256":checksum(config),
                                  "sealed_sha256":{"G":digest}}).encode()
            signature = signer.sign(receipt)
            with self.assertRaises(ValueError):
                open_for_final_qualification("G",raw,key,public,receipt,signature,b"changed")
            self.assertEqual(open_for_final_qualification("G",raw,key,public,receipt,signature,config),
                             b"synthetic test of the encryption format")


if __name__ == "__main__":
    unittest.main()
