import hashlib
import io
import json
import os
import stat
import struct
import warnings
import zipfile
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

    def test_exact_total_size_boundary_and_reject_before_open(self):
        from unittest.mock import patch
        total = sum(len(data) for data in PAYLOADS.values()) + self.manifest.stat().st_size
        with patch("verify_preview.MAX_UNPACKED_BYTES", total):
            self.assertEqual(verify_preview(self.root), 6)
        with patch("verify_preview.MAX_UNPACKED_BYTES", total - 1):
            with patch("verify_preview.os.open", side_effect=AssertionError("opened oversized preview")):
                with self.assertRaisesRegex(ValueError, "too large"):
                    verify_preview(self.root)

    def test_oversized_manifest_rejected_before_open(self):
        from unittest.mock import patch
        self.manifest.write_bytes(b"x" * 8193)
        with patch("verify_preview.os.open", side_effect=AssertionError("opened oversized manifest")):
            with self.assertRaisesRegex(ValueError, "manifest is too large"):
                verify_preview(self.root)

    def test_size_changes_after_inventory_rejected_even_with_matching_hash(self):
        from unittest.mock import patch
        from verify_preview import _manifest_entries
        target = self.root / "LICENSE"
        for initial in (b"l", b"licenselonger"):
            with self.subTest(initial=initial):
                target.write_bytes(initial)

                def restore_payload(data):
                    target.write_bytes(PAYLOADS["LICENSE"])
                    return _manifest_entries(data)

                with patch("verify_preview._manifest_entries", side_effect=restore_payload):
                    with self.assertRaisesRegex(ValueError, "length mismatch.*LICENSE"):
                        verify_preview(self.root)
                self.assertEqual(verify_preview(self.root), 6)

    def test_manifest_length_change_is_rejected(self):
        from unittest.mock import patch
        valid = self.manifest.read_bytes()
        original_open = os.open
        for initial in (b"x", valid + b"extra"):
            with self.subTest(initial_size=len(initial)):
                self.manifest.write_bytes(initial)

                def replace_before_open(path, *args, **kwargs):
                    if path == self.manifest:
                        path.write_bytes(valid)
                    return original_open(path, *args, **kwargs)

                with patch("verify_preview.os.open", replace_before_open):
                    with self.assertRaisesRegex(ValueError, "length mismatch.*SHA256SUMS"):
                        verify_preview(self.root)
                self.assertEqual(verify_preview(self.root), 6)

    def test_same_size_replacement_after_inventory_is_detected(self):
        from unittest.mock import patch
        from verify_preview import _manifest_entries
        target = self.root / "LICENSE"

        def replace_same_bytes(data):
            previous = target.stat()
            replacement = self.root / "replacement"
            replacement.write_bytes(PAYLOADS["LICENSE"])
            # Keep bytes and length unchanged, but make the change visible
            # even on a filesystem that cannot report stable file IDs.
            os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns - 4_000_000_000))
            replacement.replace(target)
            return _manifest_entries(data)

        with patch("verify_preview._manifest_entries", side_effect=replace_same_bytes):
            with self.assertRaisesRegex(ValueError, "changed during verification.*LICENSE"):
                verify_preview(self.root)
        self.assertEqual(verify_preview(self.root), 6)

    def test_descriptor_metadata_is_checked_at_open(self):
        from unittest.mock import patch
        target = self.root / "LICENSE"
        original_open = os.open
        changed = False

        def replace_at_open(path, flags, *args, **kwargs):
            nonlocal changed
            if path == target and not changed:
                changed = True
                previous = target.stat()
                replacement = self.root / "replacement"
                replacement.write_bytes(PAYLOADS["LICENSE"])
                os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns - 4_000_000_000))
                replacement.replace(target)
            return original_open(path, flags, *args, **kwargs)

        with patch("verify_preview.os.open", side_effect=replace_at_open):
            with self.assertRaisesRegex(ValueError, "changed during verification.*LICENSE"):
                verify_preview(self.root)
        self.assertTrue(changed)
        self.assertEqual(verify_preview(self.root), 6)

    def test_already_verified_file_change_detected_at_final_inventory(self):
        from unittest.mock import patch
        from verify_preview import _check_digest
        target = self.root / "LICENSE"

        def mutate_after_first_hash(stream, name, digest, length=None):
            _check_digest(stream, name, digest, length)
            if name == "README.md":
                previous = target.stat()
                target.write_bytes(PAYLOADS["LICENSE"])
                os.utime(target, ns=(previous.st_atime_ns, previous.st_mtime_ns - 4_000_000_000))

        with patch("verify_preview._check_digest", side_effect=mutate_after_first_hash):
            with self.assertRaisesRegex(ValueError, "changed during verification.*LICENSE"):
                verify_preview(self.root)
        self.assertEqual(verify_preview(self.root), 6)

    def test_inventory_change_after_hashing_is_detected(self):
        from unittest.mock import patch
        from verify_preview import _check_digest
        extra = self.root / "extra.txt"

        def add_after_hash(stream, name, digest, length=None):
            _check_digest(stream, name, digest, length)
            if name == sorted(PAYLOADS)[-1]:
                extra.write_bytes(b"not part of preview")

        with patch("verify_preview._check_digest", side_effect=add_after_hash):
            with self.assertRaisesRegex(ValueError, "Unexpected root inventory"):
                verify_preview(self.root)

    def test_transient_directory_changes_with_restored_inventory_are_detected(self):
        from unittest.mock import patch
        from verify_preview import _check_digest

        for directory, label in ((self.root, "."), (self.root / "lab", "lab")):
            with self.subTest(directory=label):
                previous = directory.lstat()

                def transient_entry(stream, name, digest, length=None):
                    _check_digest(stream, name, digest, length)
                    if name == "README.md":
                        temporary = directory / "temporary.txt"
                        temporary.write_bytes(b"temporary")
                        temporary.unlink()
                        # Make the observed directory change explicit even on
                        # filesystems with coarse timestamp resolution.
                        os.utime(directory, ns=(previous.st_atime_ns,
                                                previous.st_mtime_ns - 4_000_000_000))

                with patch("verify_preview._check_digest", side_effect=transient_entry):
                    with self.assertRaisesRegex(ValueError, "Directory changed during verification"):
                        verify_preview(self.root)
                self.assertEqual(verify_preview(self.root), 6)

    def test_directory_metadata_must_match_by_name_not_size_or_atime(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from verify_preview import _require_type

        for directory in (self.root, self.root / "lab"):
            # Give the directory a stable synthetic identity and explicit
            # birthtime; compare two path observations, never a descriptor.
            original = directory.lstat()
            fields = dict(st_mode=original.st_mode, st_size=original.st_size,
                          st_ino=123, st_dev=456, st_mtime_ns=original.st_mtime_ns,
                          st_ctime_ns=original.st_ctime_ns, st_atime_ns=original.st_atime_ns,
                          st_birthtime_ns=777, st_file_attributes=0)
            for key in ("st_ino", "st_dev", "st_mtime_ns", "st_ctime_ns", "st_birthtime_ns",
                        "st_size", "st_atime_ns"):
                with self.subTest(directory=directory.name, field=key):
                    count = 0

                    def by_path(path, expected):
                        nonlocal count
                        if path != directory:
                            return _require_type(path, expected)
                        count += 1
                        info = fields.copy()
                        if count > 1:
                            info[key] += 1
                        return SimpleNamespace(**info)

                    with patch("verify_preview._require_type", side_effect=by_path), \
                            patch("verify_preview._WINDOWS", True):
                        if key in ("st_size", "st_atime_ns"):
                            self.assertEqual(verify_preview(self.root), 6)
                        else:
                            with self.assertRaisesRegex(ValueError, "Directory changed during verification"):
                                verify_preview(self.root)

    def test_windows_path_and_descriptor_have_different_ctime(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import verify_preview as verifier

        original_require = verifier._require_type
        original_fstat = os.fstat

        def windows_metadata(info, descriptor):
            # CPython 3.12's path stat preserves creation in ctime,
            # while descriptor stat can return metadata change time.
            birth = getattr(info, "st_birthtime_ns", info.st_ctime_ns)
            return SimpleNamespace(st_mode=info.st_mode, st_size=info.st_size,
                                   st_dev=info.st_dev, st_ino=info.st_ino,
                                   st_mtime_ns=info.st_mtime_ns,
                                   st_ctime_ns=birth + (4_000_000_000 if descriptor else 0),
                                   st_birthtime_ns=birth,
                                   st_file_attributes=getattr(info, "st_file_attributes", 0))

        def by_path(path, expected):
            return windows_metadata(original_require(path, expected), False)

        def by_descriptor(fd):
            return windows_metadata(original_fstat(fd), True)

        with tempfile.TemporaryDirectory() as external:
            path = Path(external) / "preview.zip"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for name, payload in PAYLOADS.items():
                    archive.writestr(name, payload)
                archive.writestr("SHA256SUMS.txt", self.manifest.read_bytes())
            with patch("verify_preview._require_type", side_effect=by_path), \
                    patch("verify_preview.os.fstat", side_effect=by_descriptor), \
                    patch("verify_preview._WINDOWS", True):
                self.assertEqual(verify_preview(self.root), 6)
                self.assertEqual(verifier.verify_archive(path), 6)

    def test_windows_descriptor_comparison_retains_all_comparable_metadata(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from verify_preview import _open_checked

        target = self.root / "LICENSE"
        actual = target.lstat()
        birth = getattr(actual, "st_birthtime_ns", actual.st_ctime_ns)
        fields = dict(st_mode=actual.st_mode, st_size=actual.st_size,
                      st_dev=actual.st_dev, st_ino=actual.st_ino,
                      st_mtime_ns=actual.st_mtime_ns, st_ctime_ns=birth,
                      st_birthtime_ns=birth,
                      st_file_attributes=getattr(actual, "st_file_attributes", 0))
        original = SimpleNamespace(**fields)
        same_file = {**fields, "st_ctime_ns": birth + 4_000_000_000}

        for key in ("st_size", "st_ino", "st_dev", "st_mtime_ns", "st_birthtime_ns"):
            with self.subTest(field=key):
                # Ensure a present inode remains present on platforms where
                # inode metadata is not exposed by the filesystem.
                baseline = {**same_file, "st_ino": 123, "st_dev": 456}
                path_info = SimpleNamespace(**{**fields, "st_ino": 123, "st_dev": 456})
                changed = SimpleNamespace(**{**baseline, key: baseline[key]+1})
                with patch("verify_preview._WINDOWS", True), \
                        patch("verify_preview._require_type", return_value=path_info), \
                        patch("verify_preview.os.fstat", return_value=changed):
                    with self.assertRaisesRegex(ValueError, "length mismatch|changed during verification"):
                        with _open_checked(target, path_info, target.name):
                            self.fail("mismatched descriptor was accepted")

        # A change in the descriptor's ctime *during* a read is still
        # rejected even if the by-name creation time has not changed.
        after = SimpleNamespace(**{**same_file, "st_ctime_ns": birth+8_000_000_000})
        entered = False
        with patch("verify_preview._WINDOWS", True), \
                patch("verify_preview._require_type", return_value=original), \
                patch("verify_preview.os.fstat", side_effect=[SimpleNamespace(**same_file), after]):
            with self.assertRaisesRegex(ValueError, "changed during verification"):
                with _open_checked(target, original, target.name) as stream:
                    entered = True
                    self.assertEqual(stream.read(), PAYLOADS["LICENSE"])
        self.assertTrue(entered)

    def test_digest_stops_on_first_oversized_chunk(self):
        from verify_preview import _check_digest

        class TwoReads:
            def __init__(self):
                self.reads = 0

            def read(self, size):
                self.reads += 1
                if self.reads > 1:
                    raise AssertionError("read continued after length exceeded")
                return b"too long"

        stream = TwoReads()
        with self.assertRaisesRegex(ValueError, "length mismatch"):
            _check_digest(stream, "LICENSE", hashlib.sha256(b"too long").hexdigest(), 1)
        self.assertEqual(stream.reads, 1)

    def run_cli(self):
        return subprocess.run([sys.executable, "-B", str(Path(__file__).with_name(
            "verify_preview.py")), str(self.root)], text=True, capture_output=True)


class ManifestFramingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "preview"
        (self.root / "lab").mkdir(parents=True)
        for name, payload in PAYLOADS.items():
            (self.root / name).write_bytes(payload)
        self.archive = Path(self.temp.name) / "preview.zip"
        self.manifest = self.root / "SHA256SUMS.txt"
        self.lines = [f"{hashlib.sha256(payload).hexdigest()}  {name}"
                      for name, payload in PAYLOADS.items()]

    def write(self, data):
        self.manifest.write_bytes(data)
        with zipfile.ZipFile(self.archive, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, payload in PAYLOADS.items():
                archive.writestr(name, payload)
            archive.writestr(self.manifest.name, data)

    def verify_both(self, data, valid):
        from verify_preview import verify_archive
        self.write(data)
        before = self.archive.read_bytes()
        for label, verify, path in (("directory", verify_preview, self.root),
                                    ("ZIP", verify_archive, self.archive)):
            with self.subTest(format=label, valid=valid, manifest=data):
                if valid:
                    self.assertEqual(verify(path), 6)
                else:
                    with self.assertRaises(ValueError):
                        verify(path)
        self.assertEqual(self.manifest.read_bytes(), data)
        self.assertEqual(self.archive.read_bytes(), before)

    def json_cli(self, path, archive=False):
        args = ["--zip"] if archive else []
        return subprocess.run([sys.executable, "-B", str(Path(__file__).with_name(
            "verify_preview.py")), *args, "--json", str(path)],
            text=True, capture_output=True)

    def test_verified_json_inventory_matches_both_formats(self):
        manifest = ("\r\n".join(line[:64].upper() + line[64:]
                                for line in reversed(self.lines)) + "\r\n").encode("utf-8-sig")
        self.write(manifest)
        from verify_preview import inspect_archive, inspect_preview
        expected = {
            "schema_version": 1,
            "format": "directory",
            "file_count": 6,
            "payload_bytes": sum(map(len, PAYLOADS.values())),
            "manifest_bytes": len(manifest),
            "archive_bytes": None,
            "files": [{"name": name, "bytes": len(data),
                       "sha256": hashlib.sha256(data).hexdigest()}
                      for name, data in sorted(PAYLOADS.items())],
        }
        directory = self.json_cli(self.root)
        self.assertEqual((directory.returncode, directory.stderr), (0, ""))
        self.assertEqual(json.loads(directory.stdout), expected)
        self.assertEqual(inspect_preview(self.root), expected)
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for lab in (False, True):
                with self.subTest(compression=compression, lab=lab):
                    with zipfile.ZipFile(self.archive, "w", compression=compression) as output:
                        if lab:
                            output.writestr("lab/", b"")
                        output.writestr("SHA256SUMS.txt", manifest)
                        for name, data in reversed(list(PAYLOADS.items())):
                            output.writestr(name, data)
                    before = self.archive.read_bytes()
                    result = self.json_cli(self.archive, True)
                    self.assertEqual((result.returncode, result.stderr), (0, ""))
                    zipped = dict(expected, format="zip", archive_bytes=len(before))
                    self.assertEqual(json.loads(result.stdout), zipped)
                    self.assertEqual(inspect_archive(self.archive), zipped)
                    self.assertEqual(self.archive.read_bytes(), before)
        self.assertEqual(self.manifest.read_bytes(), manifest)

    def test_json_failure_has_no_partial_inventory(self):
        manifest = ("\n".join(self.lines) + "\n").encode()
        # The last sorted payload fails, after the others were verified.
        name = sorted(PAYLOADS)[-1]
        self.write(manifest)
        original = PAYLOADS[name]
        damaged = bytes([original[0] ^ 1]) + original[1:]
        (self.root / name).write_bytes(damaged)
        with zipfile.ZipFile(self.archive, "w") as archive:
            for path, data in PAYLOADS.items():
                archive.writestr(path, damaged if path == name else data)
            archive.writestr("SHA256SUMS.txt", manifest)
        for path, is_zip in ((self.root, False), (self.archive, True)):
            result = self.json_cli(path, is_zip)
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertIn("Checksum mismatch: " + name, result.stderr)

    def test_late_directory_change_never_emits_json(self):
        from contextlib import redirect_stdout, redirect_stderr
        from unittest.mock import patch
        from verify_preview import main, _check_digest
        self.write(("\n".join(self.lines) + "\n").encode())

        def change_after_last_hash(stream, name, digest, length):
            _check_digest(stream, name, digest, length)
            if name == sorted(PAYLOADS)[-1]:
                (self.root / sorted(PAYLOADS)[0]).write_bytes(b"changed after hash")

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("verify_preview._check_digest", side_effect=change_after_last_hash):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = main(["--json", str(self.root)])
        self.assertEqual((status, stdout.getvalue()), (1, ""))
        self.assertIn("Payload length mismatch", stderr.getvalue())

    def test_all_lf_crlf_boundaries_bom_and_optional_final_terminator(self):
        from itertools import product
        for separators in product(("\n", "\r\n"), repeat=5):
            text = "".join(line + sep for line, sep in zip(self.lines, separators)) + self.lines[-1]
            for ending in ("", "\n", "\r\n"):
                for encoding in ("utf-8", "utf-8-sig"):
                    self.verify_both((text + ending).encode(encoding), True)

    def test_non_line_endings_and_extra_records_not_normalized(self):
        # Python splitlines also separates these Unicode/control codepoints;
        # none is a valid line delimiter for this checksum file.
        for separator in ("\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
            for position in range(len(self.lines)):
                endings = ["\n"] * len(self.lines)
                endings[position] = separator
                malformed = "".join(line + end for line, end in zip(self.lines, endings))
                self.verify_both(malformed.encode("utf-8"), False)
        text = "\n".join(self.lines)
        for malformed in (text + "\n\n", text + "\r\r\n", "\n" + text,
                          text.replace("\n", "\n\ufeff", 1), text + "\x00"):
            self.verify_both(malformed.encode("utf-8"), False)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.archive = self.root / "preview.zip"
        manifest = "\r\n".join(f"{hashlib.sha256(data).hexdigest()}  {name}"
                               for name, data in PAYLOADS.items()) + "\r\n"
        self.entries = list(PAYLOADS.items()) + [
            ("SHA256SUMS.txt", manifest.encode("utf-8-sig"))]

    def write_zip(self, entries=None, compression=zipfile.ZIP_DEFLATED):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.archive, "w", compression=compression) as output:
                for name, data in self.entries if entries is None else entries:
                    output.writestr(name, data)

    def verify(self):
        from verify_preview import verify_archive
        return verify_archive(self.archive)

    def run_cli(self):
        return subprocess.run([sys.executable, "-B", str(Path(__file__).with_name(
            "verify_preview.py")), "--zip", str(self.archive)],
            text=True, capture_output=True)

    def test_valid_stored_deflated_with_optional_directory_without_extraction(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for directory in ([], [("lab/", b"")]):
                with self.subTest(compression=compression, directory=directory):
                    self.write_zip(list(reversed(self.entries)) + directory, compression)
                    before = self.archive.read_bytes()
                    self.assertEqual(self.verify(), 6)
                    result = self.run_cli()
                    self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                    self.assertIn("6 files match", result.stdout)
                    self.assertEqual(self.archive.read_bytes(), before)
                    self.assertEqual(list(self.root.iterdir()), [self.archive])

    def write_local_layout(self, compression, streaming, zip64, directory=True):
        class NonSeekable(io.BytesIO):
            def seek(self, *_args):
                raise io.UnsupportedOperation("streaming fixture")

        target = NonSeekable() if streaming else io.BytesIO()
        with zipfile.ZipFile(target, "w", compression=compression) as output:
            for name, payload in self.entries + ([("lab/", b"")] if directory else []):
                info = zipfile.ZipInfo(name)
                info.compress_type = compression
                with output.open(info, "w", force_zip64=zip64) as member:
                    member.write(payload)
        data = target.getvalue()
        self.archive.write_bytes(data)
        return data

    def test_local_header_metadata_must_match_every_member(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            original = self.write_local_layout(compression, False, False)
            with zipfile.ZipFile(self.archive) as source:
                offsets = {info.filename: info.header_offset for info in source.infolist()}
            for name, at in offsets.items():
                for offset, fmt, value, message in (
                        (6, "<H", 1, "flags or compression mismatch"),
                        (6, "<H", 8, "flags or compression mismatch"),
                        (6, "<H", 0x800, "flags or compression mismatch"),
                        (8, "<H", 8 if compression == 0 else 0, "flags or compression mismatch"),
                        (14, "<I", 0x12345678, "CRC mismatch"),
                        (18, "<I", 123456, "length mismatch"),
                        (22, "<I", 123456, "length mismatch")):
                    with self.subTest(compression=compression, name=name, offset=offset, value=value):
                        mutated = bytearray(original)
                        struct.pack_into(fmt, mutated, at + offset, value)
                        self.archive.write_bytes(mutated)
                        with self.assertRaisesRegex(ValueError, message):
                            self.verify()
                        self.assertEqual(self.archive.read_bytes(), mutated)
            self.archive.write_bytes(original)
            self.assertEqual(self.verify(), 6)

    def test_streaming_and_forced_zip64_local_size_layouts(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for streaming in (False, True):
                for zip64 in (False, True):
                    for directory in (False, True):
                        with self.subTest(compression=compression, streaming=streaming,
                                          zip64=zip64, directory=directory):
                            data = self.write_local_layout(compression, streaming, zip64, directory)
                            self.assertEqual(self.verify(), 6)
                            self.assertEqual(self.archive.read_bytes(), data)
                            self.assertEqual(list(self.root.iterdir()), [self.archive])

    def test_streaming_nonzero_local_metadata_cannot_contradict_directory(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            data = self.write_local_layout(compression, True, False)
            with zipfile.ZipFile(self.archive) as source:
                infos = source.infolist()
            for info in infos:
                at = info.header_offset
                # Known values are also accepted, so streaming writers need
                # not use placeholders if they know the entire record.
                filled = bytearray(data)
                struct.pack_into("<III", filled, at+14, info.CRC,
                                 info.compress_size, info.file_size)
                self.archive.write_bytes(filled)
                self.assertEqual(self.verify(), 6)
                for pos, value, message in ((14, info.CRC ^ 1, "CRC mismatch"),
                                            (18, info.compress_size+1, "length mismatch"),
                                            (22, info.file_size+1, "length mismatch")):
                    with self.subTest(compression=compression, member=info.filename, field=pos):
                        bad = bytearray(data)
                        struct.pack_into("<I", bad, at+pos, value)
                        self.archive.write_bytes(bad)
                        with self.assertRaisesRegex(ValueError, message):
                            self.verify()
                        self.assertEqual(self.archive.read_bytes(), bad)

    def test_zip64_local_size_pair_validation(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for streaming in (False, True):
                data = self.write_local_layout(compression, streaming, True)
                with zipfile.ZipFile(self.archive) as source:
                    infos = source.infolist()
                for info in infos:
                    at = info.header_offset
                    name_bytes, extra_bytes = struct.unpack_from("<HH", data, at+26)
                    extra = at + 30 + name_bytes
                    self.assertEqual(extra_bytes, 20)
                    for fmt, pos, value, message in (
                            ("<I", at+18, 0, "Incomplete local ZIP64"),
                            ("<H", extra, 2, "Missing local ZIP64"),
                            ("<H", extra+2, 15, "Malformed local ZIP64"),
                            ("<H", extra+2, 17, "Malformed local ZIP extra"),
                            ("<Q", extra+4, info.file_size+1, "length mismatch"),
                            ("<Q", extra+12, info.compress_size+1, "length mismatch")):
                        with self.subTest(compression=compression, streaming=streaming,
                                          member=info.filename, field=pos-at):
                            bad = bytearray(data)
                            struct.pack_into(fmt, bad, pos, value)
                            self.archive.write_bytes(bad)
                            with self.assertRaisesRegex(ValueError, message):
                                self.verify()
                            self.assertEqual(self.archive.read_bytes(), bad)
                self.archive.write_bytes(data)
                self.assertEqual(self.verify(), 6)

    def write_extra_layout(self, extra, compression, streaming, zip64=False):
        class NonSeekable(io.BytesIO):
            def seek(self, *_args):
                raise io.UnsupportedOperation("streaming fixture")
        target = NonSeekable() if streaming else io.BytesIO()
        with zipfile.ZipFile(target, "w", compression=compression) as output:
            for name, payload in self.entries + [("lab/", b"")]:
                info = zipfile.ZipInfo(name)
                info.compress_type = compression
                info.extra = extra
                with output.open(info, "w", force_zip64=zip64) as member:
                    member.write(payload)
        data = target.getvalue()
        self.archive.write_bytes(data)
        return data

    @staticmethod
    def extra_offsets(data):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            positions = {}
            central = archive.start_dir
            for info in archive.infolist():
                local = info.header_offset
                n, e = struct.unpack_from("<HH", data, local + 26)
                cn, ce, comment = struct.unpack_from("<HHH", data, central + 28)
                positions[info.filename] = (local + 30 + n, e, central + 46 + cn, ce)
                central += 46 + cn + ce + comment
            return positions

    def test_unknown_extra_tags_are_opaque_and_repeatable(self):
        # Unknown fields need not be interpreted by the preview checker;
        # repeatable tags and zero-length data remain valid.
        extra = (struct.pack("<HH", 0xfade, 0) +
                 struct.pack("<HH", 0xfade, 3) + bytes((0,255,122)) +
                 struct.pack("<HH", 0xbeef, 5) + b"PK\x03\x04!")
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for streaming in (False, True):
                for zip64 in (False,True):
                    data=self.write_extra_layout(extra,compression,streaming,zip64)
                    self.assertEqual(self.verify(),6)
                    self.assertEqual(self.archive.read_bytes(),data)

    def test_local_extra_framing_even_without_zip64(self):
        extra=struct.pack("<HH",0xfade,16)+bytes(16)
        for compression in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            for streaming in (False,True):
                data=self.write_extra_layout(extra,compression,streaming)
                for name,(at,length,_,_) in self.extra_offsets(data).items():
                    self.assertEqual(length,20)
                    # These modifications retain payload offsets and CRCs.
                    for size in (13,14,15,17,65535):
                        mutated=bytearray(data)
                        struct.pack_into("<H",mutated,at+2,size)
                        with self.subTest(name=name,size=size,streaming=streaming):
                            with zipfile.ZipFile(io.BytesIO(mutated)) as reference:
                                self.assertIsNone(reference.testzip())
                            self.archive.write_bytes(mutated)
                            with self.assertRaisesRegex(ValueError,"Malformed local ZIP extra"):
                                self.verify()
                            self.assertEqual(self.archive.read_bytes(),mutated)

    def test_central_extra_short_suffix_even_when_payload_is_valid(self):
        extra=struct.pack("<HH",0xfade,16)+bytes(16)
        for compression in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            for streaming in (False,True):
                data=self.write_extra_layout(extra,compression,streaming)
                for name,(_,_,at,length) in self.extra_offsets(data).items():
                    self.assertEqual(length,20)
                    for size in (13,14,15):
                        mutated=bytearray(data)
                        struct.pack_into("<H",mutated,at+2,size)
                        with self.subTest(name=name,size=size,streaming=streaming):
                            with zipfile.ZipFile(io.BytesIO(mutated)) as reference:
                                self.assertIsNone(reference.testzip())
                            self.archive.write_bytes(mutated)
                            with self.assertRaisesRegex(ValueError,"Malformed central ZIP extra"):
                                self.verify()
                            self.assertEqual(self.archive.read_bytes(),mutated)

    def test_local_zip64_pair_cannot_appear_without_sentinels(self):
        extra=struct.pack("<HH",0xfade,16)+bytes(16)
        for compression in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            for streaming in (False,True):
                data=self.write_extra_layout(extra,compression,streaming)
                for name,(at,length,_,_) in self.extra_offsets(data).items():
                    self.assertEqual(length,20)
                    mutated=bytearray(data)
                    with zipfile.ZipFile(io.BytesIO(data)) as reference:
                        info=reference.getinfo(name)
                    struct.pack_into("<HHQQ",mutated,at,1,16,info.file_size,info.compress_size)
                    with zipfile.ZipFile(io.BytesIO(mutated)) as reference:
                        self.assertIsNone(reference.testzip())
                    self.archive.write_bytes(mutated)
                    with self.assertRaisesRegex(ValueError,"Unexpected local ZIP64"):
                        self.verify()

    def test_duplicate_zip64_extra_fields_are_not_ambiguous(self):
        # The central directory can contain a duplicated empty ZIP64
        # tag that a permissive reader ignores when no sentinel is set.
        extra=struct.pack("<HH",0xfade,0)*2
        data=self.write_extra_layout(extra,zipfile.ZIP_STORED,False)
        for name,(_,_,at,length) in self.extra_offsets(data).items():
            self.assertEqual(length,8)
            bad=bytearray(data)
            struct.pack_into("<HHHH",bad,at,1,0,1,0)
            with zipfile.ZipFile(io.BytesIO(bad)) as reference:
                self.assertIsNone(reference.testzip())
            self.archive.write_bytes(bad)
            with self.assertRaisesRegex(ValueError,"Malformed central ZIP64"):
                self.verify()
        extra=struct.pack("<HH",0xfade,16)+bytes(16)
        data=self.write_extra_layout(extra,zipfile.ZIP_DEFLATED,True,True)
        for name,(at,length,_,_) in self.extra_offsets(data).items():
            self.assertEqual(length,40)
            bad=bytearray(data)
            # Original extra is followed by the actual local ZIP64 pair.
            # Copy the latter over the former, preserving exact sizes.
            bad[at:at+20]=bad[at+20:at+40]
            with zipfile.ZipFile(io.BytesIO(bad)) as reference:
                self.assertIsNone(reference.testzip())
            self.archive.write_bytes(bad)
            with self.assertRaisesRegex(ValueError,"Malformed local ZIP64"):
                self.verify()

    @staticmethod
    def descriptor(data, name, zip64):
        """Locate the descriptor in our small, independently written fixture."""
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo(name)
            n, extra = struct.unpack_from("<HH", data, info.header_offset + 26)
            start = info.header_offset + 30 + n + extra + info.compress_size
        record = struct.pack("<IIQQ" if zip64 else "<4I", 0x08074B50,
                             info.CRC, info.compress_size, info.file_size)
        if data[start:start + len(record)] != record:
            raise AssertionError("fixture descriptor layout")
        return start, record

    @staticmethod
    def replace_descriptor(data, name, zip64, replacement):
        """Rewrite only descriptor framing and fixture offsets, not payloads."""
        at, record = ArchiveTests.descriptor(data, name, zip64)
        return ArchiveTests.replace_local_range(data, at, at + len(record), replacement)

    @staticmethod
    def replace_local_range(data, at, end, replacement):
        """Adjust the fixture directory when local framing changes length."""
        delta = len(replacement) - (end - at)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            central = archive.start_dir
            count = len(archive.infolist())
        changed = bytearray(data[:at] + replacement + data[end:])
        central += delta
        pos = central
        for _ in range(count):
            if changed[pos:pos+4] != b"PK\x01\x02":
                raise AssertionError("fixture central header")
            offset, = struct.unpack_from("<I", changed, pos+42)
            if offset >= end:
                struct.pack_into("<I", changed, pos+42, offset+delta)
            n, extra, comment = struct.unpack_from("<HHH", changed, pos+28)
            pos += 46+n+extra+comment
        if changed[pos:pos+4] != b"PK\x05\x06":
            raise AssertionError("fixture end record")
        struct.pack_into("<I", changed, pos+16, central)
        return bytes(changed)

    def test_streaming_descriptors_with_optional_signature_and_both_widths(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for zip64 in (False, True):
                for directory in (False, True):
                    original = self.write_local_layout(compression, True, zip64, directory)
                    with zipfile.ZipFile(self.archive) as source:
                        names = source.namelist()
                    # Every member can omit its descriptor signature, with
                    # the subsequent local and central offsets adjusted.
                    data = original
                    for name in names:
                        _, record = self.descriptor(data, name, zip64)
                        data = self.replace_descriptor(data, name, zip64, record[4:])
                        self.archive.write_bytes(data)
                        self.assertEqual(self.verify(), 6)
                        self.assertEqual(self.archive.read_bytes(), data)
                    self.assertEqual(list(self.root.iterdir()), [self.archive])

    def test_streaming_descriptor_fields_must_match_every_member(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for zip64 in (False, True):
                original = self.write_local_layout(compression, True, zip64)
                with zipfile.ZipFile(self.archive) as source:
                    names = source.namelist()
                for name in names:
                    _, record = self.descriptor(original, name, zip64)
                    size_fmt = "<Q" if zip64 else "<I"
                    for off, fmt in ((4,"<I"), (8,size_fmt), (16 if zip64 else 12,size_fmt)):
                        for signed in (False,True):
                            with self.subTest(compression=compression, zip64=zip64, name=name,
                                              offset=off, signed=signed):
                                changed = bytearray(record)
                                value, = struct.unpack_from(fmt, changed, off)
                                struct.pack_into(fmt, changed, off, value^1)
                                data = self.replace_descriptor(original, name, zip64,
                                                               bytes(changed[0 if signed else 4:]))
                                self.archive.write_bytes(data)
                                with zipfile.ZipFile(self.archive) as source:
                                    self.assertIsNone(source.testzip())
                                with self.assertRaisesRegex(ValueError, "data descriptor"):
                                    self.verify()
                                self.assertEqual(self.archive.read_bytes(), data)

    def test_streaming_descriptor_cannot_end_in_next_header_or_central_directory(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for zip64 in (False, True):
                original = self.write_local_layout(compression, True, zip64)
                with zipfile.ZipFile(self.archive) as source:
                    names = source.namelist()
                for name in names:
                    _, record = self.descriptor(original, name, zip64)
                    for replacement in (b"", record[:-1], record[4:-1]):
                        with self.subTest(compression=compression, zip64=zip64, name=name,
                                          length=len(replacement)):
                            data = self.replace_descriptor(original, name, zip64, replacement)
                            self.archive.write_bytes(data)
                            # stdlib checks payload CRCs but ignores these bytes.
                            with zipfile.ZipFile(self.archive) as source:
                                self.assertIsNone(source.testzip())
                            with self.assertRaisesRegex(ValueError, "data descriptor"):
                                self.verify()
                            self.assertEqual(self.archive.read_bytes(), data)

    def test_flat_zip_cannot_have_a_prefix(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for streaming in (False, True):
                data = self.write_local_layout(compression, streaming, False)
                self.archive.write_bytes(b"preview metadata" + data)
                with self.assertRaisesRegex(ValueError, "before first ZIP member"):
                    self.verify()

    def test_non_streaming_members_must_end_at_the_next_record(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for zip64 in (False, True):
                data = self.write_local_layout(compression, False, zip64)
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    boundaries = [info.header_offset for info in archive.infolist()[1:]]
                    boundaries.append(archive.start_dir)
                for boundary in boundaries:
                    with self.subTest(compression=compression, zip64=zip64, boundary=boundary):
                        bad = self.replace_local_range(data, boundary, boundary, b"\0" * 7)
                        self.archive.write_bytes(bad)
                        with self.assertRaisesRegex(ValueError, "bytes after ZIP payload"):
                            self.verify()
                        self.assertEqual(self.archive.read_bytes(), bad)
                self.archive.write_bytes(data)
                self.assertEqual(self.verify(), 6)

    def test_streaming_descriptors_must_fill_their_record(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for zip64 in (False, True):
                data = self.write_local_layout(compression, True, zip64)
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    names = archive.namelist()
                for name in names:
                    _, record = self.descriptor(data, name, zip64)
                    for descriptor in (record, record[4:]):
                        for suffix in (b"\0", b"\0" * 25):
                            with self.subTest(compression=compression, zip64=zip64, name=name,
                                              signed=descriptor == record, suffix=len(suffix)):
                                bad = self.replace_descriptor(data, name, zip64, descriptor + suffix)
                                self.archive.write_bytes(bad)
                                with self.assertRaisesRegex(ValueError, "data descriptor"):
                                    self.verify()
                                self.assertEqual(self.archive.read_bytes(), bad)
                self.archive.write_bytes(data)
                self.assertEqual(self.verify(), 6)

    def test_descriptor_crc_can_equal_the_optional_signature(self):
        from verify_preview import _check_data_descriptor

        info = zipfile.ZipInfo("LICENSE")
        info.CRC = 0x08074B50
        info.compress_size = 27
        info.file_size = 43
        for zip64 in (False, True):
            raw = struct.pack("<IQQ" if zip64 else "<III",
                              info.CRC, info.compress_size, info.file_size)
            for record in (raw, b"PK\x07\x08" + raw):
                # The CRC is itself the optional signature's value. Both
                # forms must work, without consuming the next record.
                data = b"prefix" + record + b"following"
                stream = io.BytesIO(data)
                _check_data_descriptor(stream, info, zip64=zip64, start=6,
                                       limit=6+len(record))
                self.assertEqual(stream.tell(), 6+len(record))
                # Even if the bytes beyond the boundary happen to
                # complete a descriptor, they cannot be borrowed.
                with self.assertRaisesRegex(ValueError, "data descriptor"):
                    _check_data_descriptor(io.BytesIO(data), info, zip64=zip64,
                                           start=6, limit=6+len(record)-1)

    def test_streaming_descriptors_follow_local_order_not_central_order(self):
        for zip64 in (False,True):
            data = self.write_local_layout(zipfile.ZIP_DEFLATED, True, zip64)
            with zipfile.ZipFile(self.archive) as source:
                central = source.start_dir
                count = len(source.infolist())
                names = source.namelist()
            pos = central
            records = []
            for _ in range(count):
                n, extra, comment = struct.unpack_from("<HHH", data, pos+28)
                end = pos+46+n+extra+comment
                records.append(data[pos:end])
                pos = end
            reordered = data[:central] + b"".join(reversed(records)) + data[pos:]
            self.archive.write_bytes(reordered)
            with zipfile.ZipFile(self.archive) as source:
                self.assertEqual(source.namelist(), list(reversed(names)))
            self.assertEqual(self.verify(), 6)
            self.assertEqual(self.archive.read_bytes(), reordered)

    def test_missing_extra_duplicate_and_directory_payload(self):
        variants = [self.entries[1:], self.entries + [("extra", b"x")],
                    self.entries + [self.entries[0]],
                    self.entries + [("lab/", b""), ("lab/", b"")],
                    self.entries + [("lab/", b"not empty")],
                    [(name + "/" if name == "LICENSE" else name, data)
                     for name, data in self.entries]]
        for entries in variants:
            with self.subTest(entries=[name for name, _ in entries]):
                self.write_zip(entries)
                with self.assertRaises(ValueError):
                    self.verify()

    def test_noncanonical_names_rejected_without_extraction(self):
        for name in ("../outside", "/absolute", "C:/outside", "./LICENSE",
                     "lab/../LICENSE", "lab\\RETSAR-child-session-client.exe",
                     "license"):
            with self.subTest(name=name):
                self.write_zip(self.entries + [(name, b"extra")])
                with self.assertRaises(ValueError):
                    self.verify()
                self.assertEqual(list(self.root.iterdir()), [self.archive])

    def test_metadata_rejects_nonregular_entries(self):
        for mode, attr in ((stat.S_IFLNK, 0), (stat.S_IFIFO, 0),
                           (stat.S_IFREG, stat.FILE_ATTRIBUTE_REPARSE_POINT),
                           (stat.S_IFREG, 0x10)):
            with self.subTest(mode=mode, attr=attr):
                info = zipfile.ZipInfo("LICENSE")
                info.create_system = 3
                info.external_attr = (mode | 0o644) << 16 | attr
                self.write_zip([(info if name == "LICENSE" else name, data)
                                for name, data in self.entries])
                with self.assertRaisesRegex(ValueError, "file type"):
                    self.verify()

    def test_modified_bytes_rejected_even_with_valid_zip_crc(self):
        self.write_zip([(name, b"changed" if name == "LICENSE" else data)
                        for name, data in self.entries])
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            self.verify()
        self.assertEqual(self.run_cli().returncode, 1)

    def test_invalid_checksums_and_manifest_size_use_shared_rules(self):
        manifest = self.entries[-1][1]
        for data in (manifest + manifest[3:], manifest.replace(b"  LICENSE", b"  ../LICENSE"),
                     b"invalid", b"x"*8193, b"\xff"):
            with self.subTest(data=data[:30]):
                self.write_zip(self.entries[:-1] + [("SHA256SUMS.txt", data)])
                with self.assertRaises(ValueError):
                    self.verify()

    def test_size_bound_before_reading_members(self):
        from unittest.mock import patch
        self.write_zip()
        with patch("verify_preview.MAX_ARCHIVE_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "too large"):
                self.verify()
        with patch("verify_preview.MAX_UNPACKED_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "too large"):
                self.verify()

    def test_archive_replacement_after_initial_metadata_is_detected(self):
        from unittest.mock import patch
        from verify_preview import _require_type
        self.write_zip()
        original = self.archive.read_bytes()
        changed = False

        def replace_after_stat(path, expected):
            nonlocal changed
            info = _require_type(path, expected)
            if path == self.archive and not changed:
                changed = True
                replacement = self.root / "replacement.zip"
                replacement.write_bytes(original)
                os.utime(replacement, ns=(info.st_atime_ns, info.st_mtime_ns - 4_000_000_000))
                replacement.replace(path)
            return info

        with patch("verify_preview._require_type", side_effect=replace_after_stat):
            with self.assertRaisesRegex(ValueError, "changed during verification.*preview.zip"):
                self.verify()
        self.assertEqual(self.verify(), 6)
        self.assertEqual(self.archive.read_bytes(), original)

    def test_bad_zip_and_bad_crc_have_plain_cli_failure(self):
        self.archive.write_bytes(b"not an archive")
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Preview verification failed", result.stdout)
        self.write_zip(compression=zipfile.ZIP_STORED)
        data = self.archive.read_bytes()
        self.assertIn(b"license", data)
        self.archive.write_bytes(data.replace(b"license", b"LICENS!", 1))
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("CRC", result.stdout)

    def test_declared_unpacked_length_must_match_stream(self):
        self.write_zip(compression=zipfile.ZIP_STORED)
        data = bytearray(self.archive.read_bytes())
        pos = data.index(b"PK\x01\x02")  # First central-directory header.
        size = struct.unpack_from("<I", data, pos + 24)[0]
        struct.pack_into("<I", data, pos + 24, size + 1)
        self.archive.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "length"):
            self.verify()

    def test_nul_suffix_and_encrypted_metadata_rejected(self):
        self.write_zip()
        data = self.archive.read_bytes()
        # A name with a NUL and suffix can be normalized by ZIP readers.
        # Replace an extra, same-length name in both local and central headers.
        self.write_zip(self.entries + [("LICENSEmore", b"extra")])
        self.archive.write_bytes(self.archive.read_bytes().replace(
            b"LICENSEmore", b"LICENSE\x00ore"))
        with self.assertRaisesRegex(ValueError, "archive path"):
            self.verify()
        data = bytearray(data)
        pos = data.index(b"PK\x01\x02")
        flags = struct.unpack_from("<H", data, pos + 8)[0]
        struct.pack_into("<H", data, pos + 8, flags | 1)
        self.archive.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "Encrypted"):
            self.verify()

    def test_unsupported_compression_rejected(self):
        self.write_zip(compression=zipfile.ZIP_BZIP2)
        with self.assertRaisesRegex(ValueError, "compression"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
