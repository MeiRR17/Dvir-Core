import unittest
from evidence import validate_record

class EvidenceTests(unittest.TestCase):
    def record(self):
        return dict(run_id="run-1", step_id="step-1", evidence_id="ev-1",
                    observed_at_utc="2026-12-11T00:00:00Z", source="controller",
                    claim="test passed", status="verified", acceptance_criterion="exit zero")

    def test_valid(self):
        self.assertEqual(validate_record(self.record())["status"], "verified")

    def test_model_cannot_verify(self):
        for status in ("verified", "executed"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                validate_record(dict(self.record(), source="model", status=status))

    def test_invalid_metadata(self):
        for key, value in (("run_id", "../bad"), ("status", "done"), ("observed_at_utc", "bad"), ("commit_sha", "bad")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_record(dict(self.record(), **{key:value}))

    def test_explicit_plan_reference(self):
        plan_id = "12345678-1234-4321-abcd-123456789abc"
        record = dict(self.record(), project="Dvir-Core", plan_id=plan_id)
        self.assertEqual(validate_record(record), record)
        self.assertNotIn("plan_id", validate_record(self.record()))

    def test_invalid_plan_references_rejected(self):
        plan_id = "12345678-1234-4321-abcd-123456789abc"
        for changes in ({"project":"Dvir-Core"}, {"plan_id":plan_id},
                        {"project":"../secret","plan_id":plan_id},
                        {"project":"Dvir-Core","plan_id":"../bad"},
                        {"project":"Dvir-Core","plan_id":plan_id,
                         "source":"model","status":"model_reported"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_record(dict(self.record(), **changes))

    def test_artifact_paths(self):
        artifact = dict(path="run/image.png", byte_length=12, sha256="a"*64, media_type="image/png")
        validate_record(dict(self.record(), artifact=artifact))
        for path in ("../secret", "/absolute", "run/../secret", "run//image", "C:/file"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_record(dict(self.record(), artifact=dict(artifact, path=path)))

    def test_invalid_artifact_metadata(self):
        artifact = dict(path="run/image.png", byte_length=12, sha256="a"*64, media_type="image/png")
        for key, value in (("byte_length", -1), ("byte_length", True), ("sha256", "bad"), ("media_type", "bad")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_record(dict(self.record(), artifact=dict(artifact, **{key:value})))

if __name__ == "__main__":
    unittest.main()
