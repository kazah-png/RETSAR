"""Verify the RETSAR desktop-preview directory or ZIP and SHA-256 manifest.

This checks local package consistency, not publisher authenticity. It never
launches the included executables or calls any Windows session APIs.
"""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import zipfile
import zlib


_WINDOWS = os.name == "nt"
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


def _check_type(info: os.stat_result, name: str, expected) -> None:
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not expected(info.st_mode)):
        raise ValueError(f"Unexpected file type: {name}")


def _require_type(path: Path, expected) -> os.stat_result:
    # Do not follow symlinks or Windows reparse points (including junctions).
    info = path.lstat()
    _check_type(info, path.name, expected)
    return info


def _check_snapshot(info: os.stat_result, original: os.stat_result, name: str,
                    *, different_source: bool = False, directory: bool = False) -> None:
    _check_type(info, name, stat.S_ISDIR if directory else stat.S_ISREG)
    # A directory's reported size is filesystem-specific and is not a
    # payload length. Its identity and path timestamps are still comparable.
    if not directory and info.st_size != original.st_size:
        raise ValueError(f"Payload length mismatch: {name}")
    # File IDs may be unavailable on some filesystems. In that case the
    # timestamps and length still provide a consistency check, not a proof.
    # On Windows CPython 3.12+, by-name stat can preserve creation time
    # in st_ctime while fstat reports the actual metadata change time.
    # Compare creation time explicitly when both results expose it, and
    # compare ctime only like-for-like (or on platforms without this split).
    birth = getattr(info, "st_birthtime_ns", None)
    original_birth = getattr(original, "st_birthtime_ns", None)
    have_birth = _WINDOWS and birth is not None and original_birth is not None
    compare_ctime = not (different_source and have_birth)
    if ((info.st_ino and original.st_ino and not os.path.samestat(info, original))
            or info.st_mtime_ns != original.st_mtime_ns
            or (have_birth and birth != original_birth)
            or (compare_ctime and info.st_ctime_ns != original.st_ctime_ns)):
        kind = "Directory" if directory else "File"
        raise ValueError(f"{kind} changed during verification: {name}")


@contextmanager
def _open_checked(path: Path, original: os.stat_result, name: str):
    """Use one checked file descriptor, detecting observable changes around reads."""
    _check_snapshot(_require_type(path, stat.S_ISREG), original, name)
    flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
             | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        _check_snapshot(opened, original, name, different_source=True)
        _check_snapshot(_require_type(path, stat.S_ISREG), original, name)
        yield stream
        _check_snapshot(os.fstat(stream.fileno()), opened, name)
        _check_snapshot(_require_type(path, stat.S_ISREG), original, name)


def _inventory(root: Path) -> tuple[dict[str, os.stat_result], dict[str, os.stat_result]]:
    # Retain the by-name observations of both directories before reading
    # their entries as well as the exact file inventory.
    directories = {".": _require_type(root, stat.S_ISDIR)}
    expected_root = {name for name in FILES if "/" not in name} | {"lab", MANIFEST}
    actual_root = {entry.name for entry in root.iterdir()}
    if actual_root != expected_root:
        raise ValueError(f"Unexpected root inventory: missing {sorted(expected_root - actual_root)}, "
                         f"extra {sorted(actual_root - expected_root)}")
    directories["lab"] = _require_type(root / "lab", stat.S_ISDIR)
    expected_lab = {name.split("/")[1] for name in FILES if name.startswith("lab/")}
    actual_lab = {entry.name for entry in (root / "lab").iterdir()}
    if actual_lab != expected_lab:
        raise ValueError(f"Unexpected lab inventory: missing {sorted(expected_lab - actual_lab)}, "
                         f"extra {sorted(actual_lab - expected_lab)}")
    inventory = {name: _require_type(root / name, stat.S_ISREG)
                 for name in FILES | {MANIFEST}}
    if inventory[MANIFEST].st_size > MAX_MANIFEST_BYTES:
        raise ValueError("Checksum manifest is too large")
    if sum(info.st_size for info in inventory.values()) > MAX_UNPACKED_BYTES:
        raise ValueError("Unpacked preview is too large")
    return inventory, directories


def _manifest_entries(data: bytes) -> dict[str, str]:
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError("Checksum manifest is too large")
    entries = {}
    # Only LF and CRLF delimit checksum records. str.splitlines() also
    # treats several control characters and Unicode separators as lines,
    # including a bare CR. Strip CR only from LF-terminated records and
    # retain an optional final record without a newline.
    terminated = data.decode("utf-8-sig").split("\n")
    last = terminated.pop()
    lines = [line.removesuffix("\r") for line in terminated]
    if last:
        lines.append(last)
    for number, line in enumerate(lines, 1):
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
    while True:
        # Read at most one extra byte beyond the inventoried length. A
        # growing file cannot turn verification into an unbounded stream.
        limit = (1024 * 1024 if expected_length is None else
                 min(1024 * 1024, expected_length - length + 1))
        chunk = stream.read(limit)
        if not chunk:
            break
        length += len(chunk)
        if expected_length is not None and length > expected_length:
            raise ValueError(f"Payload length mismatch: {name}")
        hasher.update(chunk)
    if expected_length is not None and length != expected_length:
        raise ValueError(f"Payload length mismatch: {name}")
    if hasher.hexdigest() != expected:
        raise ValueError(f"Checksum mismatch: {name}")


def _report(kind: str, entries: dict[str, str], sizes: dict[str, int],
            archive_bytes: int | None = None) -> dict:
    # Only called after every payload and the final input observation pass.
    # The hashes are from the manifest, already compared with payload bytes.
    return {
        "schema_version": 1,
        "format": kind,
        "file_count": len(entries),
        "payload_bytes": sum(sizes[name] for name in entries),
        "manifest_bytes": sizes[MANIFEST],
        "archive_bytes": archive_bytes,
        "files": [
            {"name": name, "bytes": sizes[name], "sha256": entries[name]}
            for name in sorted(entries)
        ],
    }


def inspect_preview(root: Path) -> dict:
    """Verify the complete directory and return a portable inventory."""
    inventory, directories = _inventory(root)
    manifest_info = inventory[MANIFEST]
    with _open_checked(root / MANIFEST, manifest_info, MANIFEST) as stream:
        data = stream.read(manifest_info.st_size + 1)
    if len(data) != manifest_info.st_size:
        raise ValueError("Payload length mismatch: " + MANIFEST)
    entries = _manifest_entries(data)
    for name in sorted(FILES):
        info = inventory[name]
        with _open_checked(root / name, info, name) as stream:
            _check_digest(stream, name, entries[name], info.st_size)
    # An earlier file may change while a later file is being hashed.
    final, final_directories = _inventory(root)
    for name in sorted(inventory):
        _check_snapshot(final[name], inventory[name], name)
    # A transient entry change or a directory replacement can leave the
    # final file names unchanged. Compare directory observations too,
    # and repeat after the final enumeration, not just before it.
    for name, original in directories.items():
        _check_snapshot(final_directories[name], original, name, directory=True)
        _check_snapshot(_require_type(root / name, stat.S_ISDIR), original,
                        name, directory=True)
    return _report("directory", entries, {name: info.st_size
                                          for name, info in inventory.items()})


def verify_preview(root: Path) -> int:
    """Check all six expected payload files; return their count on success."""
    return inspect_preview(root)["file_count"]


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
        _zip64_extra(info.extra, name, local=False)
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


_LOCAL_HEADER = struct.Struct("<4s5H3I2H")
_ZIP64_SENTINEL = 0xFFFFFFFF


def _zip64_extra(extra: bytes, name: str, *, local: bool) -> bytes | None:
    """Check all extra-field framing, retaining only an unambiguous ZIP64 block."""
    result = None
    at = 0
    location = "local" if local else "central"
    while at < len(extra):
        if len(extra) - at < 4:
            raise ValueError(f"Malformed {location} ZIP extra field: {name}")
        tag, size = struct.unpack_from("<HH", extra, at)
        at += 4
        if at + size > len(extra):
            raise ValueError(f"Malformed {location} ZIP extra field: {name}")
        if tag == 1:
            if result is not None or (local and size != 16):
                raise ValueError(f"Malformed {location} ZIP64 size field: {name}")
            result = extra[at:at + size]
        at += size
    return result


def _check_data_descriptor(source, info: zipfile.ZipInfo, *, zip64: bool,
                           start: int, limit: int) -> None:
    """Check the duplicated streaming record without reading the next member."""
    # APPNOTE 4.3.9: little-endian CRC and two sizes, with an optional
    # signature. Compare both complete forms: a real CRC can itself
    # equal the signature, so the first four bytes alone are ambiguous.
    record = struct.pack("<IQQ" if zip64 else "<III",
                         info.CRC, info.compress_size, info.file_size)
    signed = b"PK\x07\x08" + record
    if not 0 <= start <= limit:
        raise ValueError(f"ZIP data descriptor exceeds member boundary: {info.filename}")
    source.seek(start)
    data = source.read(min(len(signed), limit - start))
    if len(data) != limit - start or data not in (record, signed):
        raise ValueError(f"Missing or mismatched ZIP data descriptor: {info.filename}")


def _check_local_header(source, info: zipfile.ZipInfo, limit: int) -> None:
    """Compare the local header's duplicated metadata before payload reads.

    ZIP readers commonly take CRC, length and compression from the central
    directory. An internally inconsistent preview is not a valid match.
    Streaming entries may leave zero placeholders when bit 3 is set; local
    ZIP64 size pairs are also legal even in a small archive.
    """
    name = info.filename
    if not 0 <= info.header_offset <= limit - _LOCAL_HEADER.size:
        raise ValueError(f"Local ZIP header exceeds member boundary: {name}")
    source.seek(info.header_offset)
    raw = source.read(_LOCAL_HEADER.size)
    if len(raw) != _LOCAL_HEADER.size:
        raise ValueError(f"Truncated local ZIP header: {name}")
    (signature, _, flags, method, _, _, crc, compressed, length,
     name_bytes, extra_bytes) = _LOCAL_HEADER.unpack(raw)
    if signature != b"PK\x03\x04":
        raise ValueError(f"Invalid local ZIP header: {name}")
    if flags != info.flag_bits or method != info.compress_type:
        raise ValueError(f"Local ZIP flags or compression mismatch: {name}")
    if source.tell() + name_bytes + extra_bytes > limit:
        raise ValueError(f"Local ZIP header exceeds member boundary: {name}")
    if source.read(name_bytes) != name.encode("ascii"):
        raise ValueError(f"Local ZIP path mismatch: {name}")
    extra = source.read(extra_bytes)
    if len(extra) != extra_bytes:
        raise ValueError(f"Truncated local ZIP extra field: {name}")
    zip64 = _ZIP64_SENTINEL in (length, compressed)
    extended = _zip64_extra(extra, name, local=True)
    if zip64:
        if length != _ZIP64_SENTINEL or compressed != _ZIP64_SENTINEL:
            raise ValueError(f"Incomplete local ZIP64 size pair: {name}")
        if extended is None:
            raise ValueError(f"Missing local ZIP64 size field: {name}")
        length, compressed = struct.unpack("<QQ", extended)
    elif extended is not None:
        # APPNOTE 4.5.3: the local size pair belongs to sentinel fields.
        raise ValueError(f"Unexpected local ZIP64 size field: {name}")
    streaming = bool(flags & 8)
    if crc != info.CRC and not (streaming and crc == 0):
        raise ValueError(f"Local ZIP CRC mismatch: {name}")
    if any(actual != expected and not (streaming and actual == 0)
           for actual, expected in ((length, info.file_size), (compressed, info.compress_size))):
        raise ValueError(f"Archive entry length mismatch: {name} (local ZIP header)")
    payload_end = source.tell() + info.compress_size
    if payload_end > limit:
        raise ValueError(f"ZIP payload exceeds member boundary: {name}")
    if streaming:
        _check_data_descriptor(source, info, zip64=zip64, start=payload_end,
                               limit=limit)
    elif payload_end != limit:
        raise ValueError(f"Unexpected bytes after ZIP payload: {name}")


def inspect_archive(path: Path) -> dict:
    """Verify a flat preview ZIP in place and return a portable inventory."""
    info = _require_type(path, stat.S_ISREG)
    if info.st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Preview archive is too large")
    try:
        with _open_checked(path, info, path.name) as source, zipfile.ZipFile(source, "r") as archive:
            members = _archive_members(archive)
            # Central-directory order is not necessarily local file order.
            # Bound each record by the next local header, or by the start
            # of the central directory for the final member.
            local_order = sorted(members.values(), key=lambda entry: entry.header_offset)
            if local_order[0].header_offset != 0:
                raise ValueError("Unexpected bytes before first ZIP member")
            limits = [entry.header_offset for entry in local_order[1:]] + [archive.start_dir]
            for member, limit in zip(local_order, limits):
                _check_local_header(source, member, limit)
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
    return _report("zip", entries, {name: member.file_size
                                   for name, member in members.items()},
                   info.st_size)


def verify_archive(path: Path) -> int:
    """Check a downloaded flat preview ZIP in place, without extracting it."""
    return inspect_archive(path)["file_count"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", action="store_true", help="Verify a downloaded ZIP without extracting")
    parser.add_argument("--json", action="store_true", help="Print verified inventory as JSON")
    parser.add_argument("path", type=Path, help="Extracted preview directory, or ZIP with --zip")
    args = parser.parse_args(argv)
    try:
        report = inspect_archive(args.path) if args.zip else inspect_preview(args.path)
    except (OSError, ValueError) as error:
        # Keep the existing human-readable CLI contract. JSON consumers
        # receive no inventory, including on a late verification failure.
        print(f"Preview verification failed: {error}",
              file=sys.stderr if args.json else sys.stdout)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=True))
    else:
        print(f"Preview verification passed: {report['file_count']} files match SHA256SUMS.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
