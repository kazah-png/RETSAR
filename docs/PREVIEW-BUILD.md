# RETSAR Desktop developer preview

An open-source project for general-purpose Windows desktop environments. This artifact is built from the source revision shown by its GitHub Actions run; it is a development snapshot, not a stable installer.

## Open the management console

Extract the complete archive, preserving the `lab` subdirectory, and open `RETSAR-Desktop.exe`. The normal console reads desktop/display state. It changes no session setting until an explicit Open/Resume action launches the viewer and Windows approves any required elevation.

`RETSAR.exe` is the separate read-only core CLI. `lab/RETSAR-child-session-client.exe` is the experimental native desktop viewer. `SHA256SUMS.txt` identifies the files supplied by this build.

Before opening the preview, the source checkout's verifier can check the
downloaded artifact ZIP directly, without extracting anything:

```powershell
python -B tools/verify_preview.py --zip C:\path\to\RETSAR-desktop-preview-windows-x64.zip
```

Alternatively, check the already extracted directory without launching any
executables:

```powershell
python -B tools/verify_preview.py C:\path\to\extracted-preview
```

For scripts and build-report tooling, add `--json` to either command.
The verifier emits a single schema-version-1 JSON object only after the
complete verification succeeds. It includes `format` (`directory` or
`zip`), `file_count`, `payload_bytes` (excluding the manifest),
`manifest_bytes`, `archive_bytes` (null in directory mode), and a
name-sorted `files` array of the six canonical relative names, byte
lengths and verified lowercase SHA-256 digests. It excludes the input
path, timestamps and file contents. Verification failures still exit 1;
in JSON mode diagnostics go to stderr and stdout is empty.
The default human-readable output and exit statuses are unchanged.

Run it from a trusted source checkout matching the build revision. It expects
the six documented payloads and checksum manifest, rejects missing, extra,
duplicate or malformed entries, and compares each payload's SHA-256 digest.
The manifest is UTF-8 with an optional leading BOM; record delimiters
must be LF or CRLF, and the final record may omit its line ending.
Bare CR, other control/Unicode separators, empty records and extra
BOMs are not normalized into valid checksum entries.
ZIP mode accepts the six payloads and manifest at the archive root (with
the `lab/` directory entry optional). It accepts stored or deflated
members, rejects encrypted, duplicate, noncanonical and nonregular
entries, verifies member lengths and CRCs as well as payload hashes, and
bounds ZIP size to 128 MiB. Before reading payloads it also compares
each local ZIP header with its central-directory entry: path, flags,
compression, CRC and sizes (including local ZIP64 size pairs).
Both local and central extra fields must have complete two-byte ID,
two-byte size and declared-data framing, even when no ZIP64 sentinel
is needed. Unknown extension payloads remain opaque, including
repeatable tags and zero-length data. A ZIP64 block cannot appear
twice in one extra field; a local ZIP64 size pair must accompany both
fixed size sentinels, not contradict or redundantly shadow ordinary
sizes. These structural checks follow
[APPNOTE sections 4.5.1 and 4.5.3](https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT)
and do not interpret unrelated extra-field data.
Streaming entries may contain zero CRC/size placeholders; known
nonzero values must agree. When the streaming bit is set, the descriptor
immediately after the compressed member must repeat the central CRC
and sizes. Both the ordinary and local-ZIP64 size widths, with or without
the optional signature, are checked against the
[ZIP format specification, section 4.3.9](https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT).
The CRC may itself equal the signature, so both complete forms are
considered. Header, compressed payload and descriptor reads stay within
the next local header or central-directory boundary (local order need
not match central order). A missing or truncated descriptor cannot
borrow bytes from the next record. The flat preview must begin with the
first local header at byte zero, and each local record must end exactly
at the next header or central directory. There is no allowance for an
executable prefix, alignment padding outside declared fields, or gaps
after a payload or streaming descriptor. ZIPs with those optional layouts
are outside this package format; well-framed in-header extra fields
remain supported. This checks local record framing and duplicated
metadata, not every optional ZIP extension or publisher authenticity.
Both modes also cap the combined payload and
manifest size at 128 MiB and the manifest at 8 KiB before reading content.
Directory verification compares the bytes read with the inventoried lengths;
a growing stream stops after at most one extra byte. Both modes use a
checked file descriptor for reads and compare regular-file type, byte
length, available file identity and modification timestamps before and
after reading. Path observations and descriptor observations also compare
change timestamps within their respective sources; Windows Python 3.12
can report creation time in path ctime and change time in descriptor
ctime, so cross-source checks compare explicit birthtime when present
instead. The descriptor and path remain checked independently.
Directory mode checks the complete inventory again before reporting
success, and compares by-name directory identity and timestamps for
both the preview root and `lab/` before and after the final enumeration.
Directory size and access time are not payload length or change evidence.
Observable replacements or changes therefore fail even when the new
content has the same length and checksum, or an interim entry is removed
before the final inventory.
Use an unchanged package during verification: metadata availability and
resolution vary by filesystem, and this is not an atomic filesystem
snapshot or a signature check. No files are extracted or executed.
CI tests both verifier paths with inert fixtures and checks the actual
staged directory before upload. This verifies
package consistency, not publisher identity or Windows compatibility.

## Before opening an independent desktop

Read the [Desktop guide](https://github.com/kazah-png/RETSAR/blob/main/docs/DESKTOP.md). The current viewer still requires the existing development receipt directory `D:\RETSAR-Lab\RETSAR\private`; it is not a general installer or an unattended service. Windows identity confirmation remains interactive.

The preview has demonstrated native child-desktop creation/resumption and a supervised application pilot on the tested host. Physical display/input exclusivity, crash recovery, broad application compatibility and prolonged stability remain in development. Closing the console leaves open desktops alone; closing the viewer requests disconnection of its own connection and never logs off the child.

For an eligible disconnected child, **Resume desktop** chooses the mode matching the observed original setting. Ordinary resumption attempts to restore a disabled baseline on close; enabled-baseline resumption preserves the enabled setting without changing it. A completed cleanup receipt and readback are required to verify either outcome. This is not a guarantee of crash recovery or completion of an earlier interrupted cleanup.

A normal, confirmed viewer close takes one click. If connection end is unconfirmed, disconnect or object close fails, or the final Windows setting cannot be verified, the stopped viewer stays visible with an explanation. Review the message and diagnostic receipt, then use the X again to close that window without repeating cleanup. Restored or preserved Windows settings alone do not prove that the connection ended. Stopping before a connection attempt is reported separately.

A supervised enabled-baseline trial resumed the existing Notepad desktop with Fit to window visibly active. The user confirmed the sizing buttons and an additional close/resume cycle retaining Notepad; a later receipt inspection corroborated the first resumed viewer closing while preserving its enabled baseline without a setting mutation or restore attempt. No sizing-toggle or second-resumption event was present; those manual actions remain user-reported. This does not establish prolonged stability or compatibility on other hosts.

## Keyboard controls

Use **Ctrl+Alt+Left Arrow** or **Ctrl+Alt+Right Arrow** to request the Windows control's focus release into the viewer toolbar. Once a toolbar button has focus, use **Tab / Shift+Tab** to choose a control, **Enter** to activate it, and **Escape** to return to the desktop. The viewer must be active. See the [keyboard guide and validation limits](https://github.com/kazah-png/RETSAR/blob/main/docs/DESKTOP.md#keyboard-access-to-the-viewer-toolbar).

The management console also retains an explicit Open/Resume/Show click made during its return-to-window refresh, then checks the same target again. Leaving the panel, a changed target or an expired request cancels that pending action.

## Present on a second monitor

Once the desktop is connected, use **Use second monitor** in the viewer. The viewer must be a normal window, with exactly one secondary monitor available. **Back to window** restores it; **Ctrl+Alt+F12** is a local return shortcut while that viewer has focus. This keeps the child connection and presents it through the main Windows compositor. It does not exclusively assign the monitor or physical controls. Keep the viewer visible when checking continuity; minimizing can suppress remote image updates. [Standard-monitor scope and validation](https://github.com/kazah-png/RETSAR/blob/main/docs/STANDARD-MONITOR.md).

Use **Match screen** to request that the child desktop use the current image area. This optional action can rearrange windows inside the child; it requests 100% scaling and never reconnects automatically. **Fit desktop** remains the separate image-scaling control. A missing size confirmation is reported, not assumed successful. Child-mode support and actual results are tracked in the [Desktop guide](https://github.com/kazah-png/RETSAR/blob/main/docs/DESKTOP.md#matching-the-desktop-to-the-viewing-area).

For a clearly labelled interface demonstration without session or device inventory, run `RETSAR-Desktop.exe --preview`.

[Source and verified progress](https://github.com/kazah-png/RETSAR) · [MIT license](https://github.com/kazah-png/RETSAR/blob/main/LICENSE)

## Physical-resource observations

The console includes a **Devices** page with anonymous keyboard/mouse group counts. It does not assign or intercept devices. The package also includes `lab/RETSAR-physical-display-probe.exe`; `--status` reads exclusive-output eligibility without acquiring a display. Normal monitors are ineligible for that specialized-display route. Kernel input-adapter binaries are deliberately excluded from this package: the source-only laboratory component is not installed or enabled by opening the preview. [Physical-seat scope](https://github.com/kazah-png/RETSAR/blob/main/docs/PHYSICAL-SEAT.md).
