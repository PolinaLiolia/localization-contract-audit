"""Regression tests for the pinned trust boundary and non-destructive verification."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from proof import EVIDENCE, PIN, ROOT, trusted_release, verify_rule
from report import validate_output, write_report


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.evidence = self.home / "evidence"
        shutil.copytree(EVIDENCE, self.evidence)

    def test_release_accepted(self):
        trusted_release(self.evidence)

    def test_alternate_image_and_matching_digest_rejected(self):
        (self.evidence / "skills.v5").write_bytes(b"not the submitted image")
        from proof import digest
        (self.evidence / "pins.json").write_text(json.dumps({**PIN, "sha256": digest(self.evidence / "skills.v5")}))
        with self.assertRaisesRegex(ValueError, "manifest"):
            trusted_release(self.evidence)

    def test_tampered_image_rejected(self):
        (self.evidence / "skills.v5").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "image"):
            trusted_release(self.evidence)

    def test_alternate_policy_rejected(self):
        (self.evidence / "policy.json").write_text('{"default":"allow"}')
        with self.assertRaisesRegex(ValueError, "policy"):
            trusted_release(self.evidence)

    def test_valid_but_wrong_rule_receipt_rejected(self):
        with self.assertRaisesRegex(ValueError, "wrong rule"):
            verify_rule("missing-key", self.evidence / "extra-key.receipt.json", self.home, self.evidence)

    def test_exact_rule_verifies(self):
        result = verify_rule("missing-key", self.evidence / "missing-key.receipt.json", self.home, self.evidence)
        self.assertEqual(result["citation"]["pack"], {"byteSha256": PIN["sha256"], "stateRoot": PIN["stateRoot"]})

    def test_project_source_output_rejected(self):
        with self.assertRaisesRegex(ValueError, "inside the project"):
            validate_output(ROOT / "README.md", self.home / "source", self.home / "target")

    def test_existing_output_not_overwritten_without_permission(self):
        output = self.home / "out.json"
        output.write_text("keep")
        with self.assertRaises(FileExistsError):
            write_report(output, {"new": True})
        self.assertEqual(output.read_text(), "keep")

    def test_atomic_replace_keeps_hardlinked_original(self):
        original = self.evidence / "pins.json"
        output = self.home / "report.json"
        os.link(original, output)
        write_report(output, {"new": True}, overwrite=True)
        self.assertEqual(json.loads(original.read_text()), PIN)
        self.assertEqual(json.loads(output.read_text()), {"new": True})

    def test_symlink_output_rejected(self):
        output = self.home / "report.json"
        output.symlink_to(self.evidence / "pins.json")
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            validate_output(output, self.home / "source", self.home / "target")


if __name__ == "__main__":
    unittest.main()
