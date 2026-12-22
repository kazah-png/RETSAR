"""Verify the exact RETSAR desktop-preview layout and its SHA-256 manifest.

This checks local package consistency, not publisher authenticity. It never
launches the included executables or calls any Windows session APIs.
"""

import argparse
import hashlib
from pathlib import Path
import re
import stat


MANIFEST = "SHA256SUMS.txt"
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


def verify_preview(root: Path) -> int:
    """Check all six expected payload files; return their count on success."""
    _inventory(root)
    manifest = root / MANIFEST
    # The six-entry SHA256SUMS file is small; fail before reading huge inputs.
    if manifest.stat().st_size > 8192:
        raise ValueError("Checksum manifest is too large")
    entries = {}
    for number, line in enumerate(manifest.read_text(encoding="utf-8-sig").splitlines(), 1):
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
    for name in sorted(FILES):
        hasher = hashlib.sha256()
        with (root / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != entries[name]:
            raise ValueError(f"Checksum mismatch: {name}")
    return len(entries)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Extracted developer preview directory")
    args = parser.parse_args(argv)
    try:
        count = verify_preview(args.directory)
    except (OSError, ValueError) as error:
        print(f"Preview verification failed: {error}")
        return 1
    print(f"Preview verification passed: {count} files match SHA256SUMS.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
