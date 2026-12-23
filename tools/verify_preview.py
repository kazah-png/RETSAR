"""Verify the RETSAR desktop-preview directory or ZIP and SHA-256 manifest.

This checks local package consistency, not publisher authenticity. It never
launches the included executables or calls any Windows session APIs.
"""

import argparse
import hashlib
from pathlib import Path
import re
import stat
import zipfile
import zlib


MANIFEST = "SHA256SUMS.txt"
MAX_MANIFEST_BYTES = 8192
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_UNPACKED_BYTES = 128 * 1024 * 1024
FILES = frozenset({
    "RETSAR-Desktop.exe", "RETSAR.exe", "LICENSE", "README.md",
    "lab/RETSAR-child-session-client.exe",
    "lab/RETSAR-physical-display-probe.exe",
})
LINE = re.compile(r"([0-9a-fA-F]{64})  (.+)")


def _require_type(path: Path, expected) -> None:
    info = path.lstat()
    # Do not follow symlinks or Windows reparse points (including junctions).
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not expected(info.st_mode)):
        raise ValueError(f"Unexpected file type: {path.name}")


def _inventory(root: Path) -> None:
    _require_type(root, stat.S_ISDIR)
    expected_root = {name for name in FILES if "/" not in name} | {"lab", MANIFEST}
    actual_root = {entry.name for entry in root.iterdir()}
    if actual_root != expected_root:
        raise ValueError(f"Unexpected root inventory: missing {sorted(expected_root - actual_root)}, "
                         f"extra {sorted(actual_root - expected_root)}")
    _require_type(root / "lab", stat.S_ISDIR)
    expected_lab = {name.split("/")[1] for name in FILES if name.startswith("lab/")}
    actual_lab = {entry.name for entry in (root / "lab").iterdir()}
    if actual_lab != expected_lab:
        raise ValueError(f"Unexpected lab inventory: missing {sorted(expected_lab - actual_lab)}, "
                         f"extra {sorted(actual_lab - expected_lab)}")
    for name in FILES | {MANIFEST}:
        _require_type(root / name, stat.S_ISREG)


def _manifest_entries(data: bytes) -> dict[str, str]:
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError("Checksum manifest is too large")
    entries = {}
    for number, line in enumerate(data.decode("utf-8-sig").splitlines(), 1):
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"Malformed checksum at line {number}")
        digest, name = match.groups()
        if name not in FILES:
            raise ValueError(f"Unexpected checksum path at line {number}: {name!r}")
        if name in entries:
            raise ValueError(f"Duplicate checksum for {name}")
        entries[name] = digest.lower()
    if entries.keys() != FILES:
        raise ValueError(f"Missing checksums: {sorted(FILES - entries.keys())}")
    return entries


def _check_digest(stream, name: str, expected: str,
                  expected_length: int | None = None) -> None:
    hasher = hashlib.sha256()
    length = 0
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        length += len(chunk)
        hasher.update(chunk)
    if expected_length is not None and length != expected_length:
        raise ValueError(f"Archive entry length mismatch: {name}")
    if hasher.hexdigest() != expected:
        raise ValueError(f"Checksum mismatch: {name}")


def verify_preview(root: Path) -> int:
    """Check all six expected payload files; return their count on success."""
    _inventory(root)
    with (root / MANIFEST).open("rb") as stream:
        entries = _manifest_entries(stream.read(MAX_MANIFEST_BYTES + 1))
    for name in sorted(FILES):
        with (root / name).open("rb") as stream:
            _check_digest(stream, name, entries[name])
    return len(entries)


def _archive_members(archive: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    required = FILES | {MANIFEST}
    members = {}
    unpacked = 0
    for info in archive.infolist():
        name = info.orig_filename  # Do not accept names normalized by ZipInfo.
        if name != info.filename or name not in required | {"lab/"}:
            raise ValueError(f"Unexpected archive path: {name!r}")
        if name in members:
            raise ValueError(f"Duplicate archive entry: {name}")
        # Some Windows/Unix writers supply permissions only, with no Unix
        # type bits. Accept that or the matching regular/directory type.
        kind = stat.S_IFMT(info.external_attr >> 16)
        dos = info.external_attr & 0xFFFF
        directory = name == "lab/"
        if (kind not in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                or dos & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (not directory and dos & stat.FILE_ATTRIBUTE_DIRECTORY)
                or info.is_dir() != directory):
            raise ValueError(f"Unexpected archive file type: {name}")
        if info.flag_bits & 0x41:
            raise ValueError(f"Encrypted archive entry: {name}")
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError(f"Unsupported archive compression: {name}")
        if directory and info.file_size:
            raise ValueError("Archive lab directory must be empty")
        if name == MANIFEST and info.file_size > MAX_MANIFEST_BYTES:
            raise ValueError("Checksum manifest is too large")
        unpacked += info.file_size
        if unpacked > MAX_UNPACKED_BYTES:
            raise ValueError("Unpacked preview is too large")
        members[name] = info
    if not required <= members.keys():
        raise ValueError(f"Missing archive entries: {sorted(required - members.keys())}")
    return members


def verify_archive(path: Path) -> int:
    """Check a downloaded flat preview ZIP in place, without extracting it."""
    _require_type(path, stat.S_ISREG)
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Preview archive is too large")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            members = _archive_members(archive)
            if "lab/" in members:
                with archive.open(members["lab/"]) as stream:
                    if stream.read(1):
                        raise ValueError("Archive lab directory must be empty")
            with archive.open(members[MANIFEST]) as stream:
                data = stream.read(MAX_MANIFEST_BYTES + 1)
                if len(data) != members[MANIFEST].file_size:
                    raise ValueError("Archive entry length mismatch: " + MANIFEST)
                entries = _manifest_entries(data)
            for name in sorted(FILES):
                with archive.open(members[name]) as stream:
                    _check_digest(stream, name, entries[name], members[name].file_size)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError,
            EOFError, zlib.error, UnicodeError) as error:
        raise ValueError(f"Invalid preview archive: {error}") from error
    return len(entries)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", action="store_true", help="Verify a downloaded ZIP without extracting")
    parser.add_argument("path", type=Path, help="Extracted preview directory, or ZIP with --zip")
    args = parser.parse_args(argv)
    try:
        count = verify_archive(args.path) if args.zip else verify_preview(args.path)
    except (OSError, ValueError) as error:
        print(f"Preview verification failed: {error}")
        return 1
    print(f"Preview verification passed: {count} files match SHA256SUMS.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
