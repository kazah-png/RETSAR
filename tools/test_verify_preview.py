import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from verify_preview import verify_preview


# Deliberately independent of the verifier's inventory constants. These are
# inert files containing fake data, not Windows executables.
PAYLOADS = {
    "RETSAR-Desktop.exe": b"desktop",
    "RETSAR.exe": b"engine",
    "LICENSE": b"license",
    "README.md": b"guide",
    "lab/RETSAR-child-session-client.exe": b"viewer",
    "lab/RETSAR-physical-display-probe.exe": b"probe",
}


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "lab").mkdir()
        for name, payload in PAYLOADS.items():
            (self.root / name).write_bytes(payload)
        self.lines = [f"{hashlib.sha256(payload).hexdigest().upper()}  {name}"
                      for name, payload in PAYLOADS.items()]
        self.manifest = self.root / "SHA256SUMS.txt"
        self.write_lines(self.lines)

    def write_lines(self, lines):
        self.manifest.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8-sig"))

    def test_correct_windows_manifest_and_cli(self):
        self.assertEqual(verify_preview(self.root), 6)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("6 files match", result.stdout)

    def test_lowercase_lf_manifest_without_bom(self):
        self.manifest.write_text("\n".join(line[:64].lower() + line[64:]
                                           for line in self.lines) + "\n",
                                 encoding="utf-8")
        self.assertEqual(verify_preview(self.root), 6)

    def test_modified_payload_fails_cli(self):
        (self.root / "lab/RETSAR-child-session-client.exe").write_bytes(b"modified")
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Checksum mismatch", result.stdout)

    def test_missing_payload_fails_even_when_manifest_also_omits_it(self):
        (self.root / "LICENSE").unlink()
        self.write_lines([line for line in self.lines if not line.endswith("  LICENSE")])
        with self.assertRaisesRegex(ValueError, "missing.*LICENSE"):
            verify_preview(self.root)

    def test_unlisted_extra_payload_is_rejected(self):
        (self.root / "lab/extra.exe").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "extra.*extra.exe"):
            verify_preview(self.root)

    def test_missing_checksum_is_rejected(self):
        self.write_lines(self.lines[:-1])
        with self.assertRaisesRegex(ValueError, "Missing checksums"):
            verify_preview(self.root)

    def test_duplicate_checksum_is_rejected(self):
        self.write_lines(self.lines + [self.lines[0]])
        with self.assertRaisesRegex(ValueError, "Duplicate checksum"):
            verify_preview(self.root)

    def test_malformed_digest_is_rejected(self):
        self.write_lines(["z" + self.lines[0][1:]] + self.lines[1:])
        with self.assertRaisesRegex(ValueError, "Malformed checksum"):
            verify_preview(self.root)

    def test_path_escape_or_noncanonical_path_is_rejected(self):
        digest = self.lines[0][:64]
        for name in ("../outside.exe", "/outside.exe", "C:/outside.exe",
                     "lab/../LICENSE", "lab\\RETSAR-child-session-client.exe"):
            with self.subTest(name=name):
                self.write_lines(self.lines + [f"{digest}  {name}"])
                with self.assertRaisesRegex(ValueError, "Unexpected checksum path"):
                    verify_preview(self.root)

    def test_reparse_or_symlink_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as external:
            outside = Path(external) / "replacement"
            outside.write_bytes(PAYLOADS["RETSAR.exe"])
            destination = self.root / "RETSAR.exe"
            destination.unlink()
            try:
                destination.symlink_to(outside)
            except OSError:
                # On hosts without symlink privileges, retain a file-type
                # check using a directory in place of a payload.
                destination.mkdir()
            with self.assertRaisesRegex(ValueError, "Unexpected file type"):
                verify_preview(self.root)

    def test_giant_manifest_rejected_before_hashing(self):
        self.manifest.write_bytes(b"x" * 8193)
        with self.assertRaisesRegex(ValueError, "too large"):
            verify_preview(self.root)

    def run_cli(self):
        return subprocess.run([sys.executable, "-B", str(Path(__file__).with_name(
            "verify_preview.py")), str(self.root)], text=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
