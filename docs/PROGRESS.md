# Verified progress

Progress is organized by capability and evidence. A compiled component, simulated transaction or existing session ID is not recorded as an operational native seat.

## Desktop-preview package consistency

The developer-preview workflow now checks the exact staged file inventory
and every SHA-256 entry before uploading the artifact. The verifier is also
available for an extracted package from a trusted source checkout.

Eleven portable fixture tests passed on Python 3.12 using inert payloads:
valid Windows and portable checksum formats, missing and extra files,
modified content, missing and duplicate entries, malformed and noncanonical
paths, nonregular files and an oversized manifest. Workflow YAML and step
ordering were also checked. The existing Windows-only laboratory suite
requires the Windows runner; these local fixture results neither establish
a successful Windows build nor add evidence of a working physical seat.

## Downloaded preview ZIP verification

The same verifier now accepts `--zip path/to/preview.zip` to check a
downloaded archive in place. It checks the unnormalized member names
against the exact preview inventory before reading members, accepts
either an explicit empty `lab/` directory entry or implicit directory
paths, and rejects duplicate, nonregular, encrypted or unsupported
compression entries. Stored/deflated archives and their declared total
unpacked size are bounded to 128 MiB; the manifest remains limited to
8 KiB. Member lengths are checked independently of ZIP CRCs, then the
same manifest parser and streaming SHA-256 comparison used for the
extracted directory are applied.

**22 portable tests** passed on Python 3.12: the 11 existing directory
fixtures and 11 new ZIP fixtures. The latter cover both compression
modes, optional directory metadata, archive and unpacked limits,
malformed or duplicate entries, NUL-containing names, altered content
with a valid ZIP CRC, CRC failure and incorrect declared lengths.
Checks use inert data and confirm that the archive is unchanged and no
files are extracted. The existing Windows CI runs these tests before
staging the preview. No executable, session, driver or display code was
modified or run; the downloaded artifact itself was not tested locally.

## Extracted preview size and length bounds

Directory verification now applies the same 128 MiB combined unpacked
size limit as ZIP verification, with the 8 KiB manifest cap checked
before opening any payload. File sizes come from the existing nonregular
file checks. The manifest and streaming SHA-256 reader check actual
length against that inventory; reads stop after at most one byte
beyond the expected size rather than continuing through a growing file.

**27 portable tests** passed on Python 3.12.16: the previous 22 plus
five regressions for the exact combined-size boundary, pre-open manifest
limit, files or manifest changing length after inventory, and bounded
reading of a synthetic oversized stream. No session or executable code
was changed or run. The checks are local package consistency checks,
not atomic filesystem snapshots or publisher authentication.

## Observable file changes during preview verification

The directory inventory now retains the original file metadata rather than
just lengths. Both directory and ZIP verification open a checked read-only
file descriptor, compare the regular-file type, length, available file
identity and modification/change timestamps against the inventory, and
repeat the checks after reading. The ZIP size bound comes from that same
initial file observation. Directory verification repeats the exact
inventory before declaring success, detecting a change to an earlier file
while a later one is hashed. Existing length, CRC and digest checks remain.

**32 portable tests** passed on Python 3.12.16; five new regressions failed
against the old verifier and now pass. They cover same-size replacements
before and at open, a change to an already hashed file, an added inventory
entry and replacement of a ZIP after its initial metadata check. All
fixtures are inert, with no executable, session, display or driver code
changed or run. This detects observable changes; it is not an atomic
filesystem snapshot or publisher authentication. Filesystem metadata may
not uniquely identify every replacement.

## Portable path and descriptor timestamps

The Windows [CI run at 1675d17](https://github.com/kazah-png/RETSAR/actions/runs/51676834531)
passed its earlier steps but failed package verification: unchanged
files could report different ctime values through the path and the open
descriptor. CPython 3.12's [path stat implementation](https://github.com/python/cpython/blob/v3.12.10/Modules/posixmodule.c#L2008-L2018)
retains creation time in that field, while its
[descriptor metadata conversion](https://github.com/python/cpython/blob/v3.12.10/Python/fileutils.c#L1026-L1046)
can report the actual change time. The verifier now compares length,
regular-file type, available identity, modification time and explicit
birthtime across those sources; ctime is compared within each source
before and after reading. Other platforms and runtimes without explicit
Windows birthtime retain the original ctime comparison. No checksum,
size, archive inventory or file-type checks are removed.

**34 portable tests** passed on Python 3.12.16; two new tests exercise
the differing timestamp representations on inert directory and ZIP
fixtures, mismatched comparable fields and a change to the descriptor
ctime during a read. The valid-package fixture reproduces the failure
against the previous verifier. The Windows runner is the separate
platform confirmation; local tests did not execute a Windows program or
change session, display or driver code.

## Observable directory changes during preview verification

The extracted-preview inventory now retains the original by-name metadata
of both the package root and the `lab/` directory. After hashing the
six files, the verifier compares those directory identities (where
available), modification/change times and Windows birthtime against
the repeated inventory, and checks them again after the final enumeration.
An entry added and removed during verification can otherwise leave
precisely the original file inventory. Directory size and access time
are deliberately ignored; neither is a payload length or comparable
change timestamp. The existing per-file and ZIP checks remain unchanged.

**36 portable tests** passed on Python 3.12.16; two new tests exercise
transient entry changes in each directory and independently vary by-name
identity, modification/change/birth timestamps, size and access time.
Twelve previously accepted inconsistent observations are now rejected;
size and access-time-only changes remain accepted. All fixtures are
inert. This is observable metadata consistency, not an atomic filesystem
snapshot or authentication. No Windows executable, session, display or
driver code was changed or run locally.

## Exact checksum manifest record framing

Directory and ZIP verification share one strict framing rule: UTF-8
with optional leading BOM, LF or CRLF between records, and an optional
final line ending. A bare CR is not silently stripped from a final
record, and Unicode/control characters that Python's generic
`splitlines` recognizes do not become checksum delimiters. Empty
records and extra bytes still fail the original digest/path checks.

**38 portable tests** passed on Python 3.12.16. Two regressions exercise
192 valid combinations of line endings, BOM and final termination,
and 59 malformed manifests, both in extracted directories and ZIPs
containing inert data. The old parser accepted all 54 combinations
of nine invalid separators at six record positions in both formats
(108 failures); the corrected parser rejects them while preserving
every valid combination. The archive and manifest bytes remain
unchanged. No executable, session, driver or display code was changed
or run; this is package consistency validation, not authentication.

## Connection-end evidence and close results

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44808528642/job/136538754966) at [`5d5b196`](https://github.com/kazah-png/RETSAR/commit/5d5b19657879eb58cf4c4992988c14a1ef7a9864) passed **2,522 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. It produced the `RETSAR-desktop-preview-windows-x64` artifact, including the updated closure guide and checksums. The run performed no live session or viewer operation.

The viewer previously could finish its five-second close wait and show a normal disconnection solely because the Windows setting was restored or preserved. Failures from the disconnect request and object close were recorded but could disappear from the final presentation. Connection-end evidence is now independent of setting verification and operation errors.

A valid [OnDisconnected](https://learn.microsoft.com/en-us/windows/win32/termserv/imstscaxevents-ondisconnected) callback from the subscribed control, or an exact successful integer [Connected = 0](https://learn.microsoft.com/en-us/windows/win32/termserv/imstscax-connected) observation before releasing that control, can confirm the connection ended. A successful `Disconnect` or `Close` call alone, an expired wait, a failed connection attempt and the release of COM references cannot. Callbacks delivered during a property read supersede the sampled value. A viewer stopped before attempting a connection reports that distinct outcome instead of inventing a disconnection event.

Missing end evidence and failed disconnect/close operations remain visible after cleanup, including enabled-baseline resumption. The initial close request is consumed when attention is needed so deferred window messages cannot immediately hide the result. A second explicit X closes the already-stopped viewer without repeating cleanup. Normal confirmed closure keeps its one-click behavior. These changes do not log off the child, reconnect it, change the setting-restore policy or establish ownership of an existing child session.

The separately staged desktop/physical build passed **2,026 focused checks**, including **135 viewer checks** (52 new closure checks). All 141 source/build/asset files matched the reviewed checkout. Compilation treated warnings as errors, and inert help and focused tests completed without failures. The new cases cover malformed events, failed and noncanonical property results, callbacks superseding sampled values, closure errors, deadlines and message priority for both baseline policies. These are fake-interface and supplied-state checks; no connection failure was induced in the user's running desktop. Live keyboard and closure validation remain pending.

## Desktop actions and keyboard navigation

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44794756363/job/136491271458) at [`5f49333`](https://github.com/kazah-png/RETSAR/commit/5f49333c5634545eeea4360b542ce88018eeadc2) passed **2,470 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. The run produced the `RETSAR-desktop-preview-windows-x64` artifact with its usage guide and checksums. It performed no live desktop, focus or session operation.

The console previously disabled its Open/Resume/Show button as soon as a return-to-window refresh started, so the activating click could be lost. It now retains the previously eligible button during that activation refresh and records a single explicit action request. A new session observation started after the click must still identify the same action and target before it can proceed. Refreshing alone never creates a request. Deactivation, shutdown, changed or incomplete session evidence and a ten-second deadline cancel it. Showing a viewer also requires its exact window/process incarnation. The request is consumed before execution, and the viewer retains its own admission checks before any session operation.

The viewer adds a local keyboard route through the Windows control's `OnFocusReleased` callback into the toolbar, then Tab/Shift+Tab navigation, Enter activation and Escape back to the control. Navigation is scoped to the toolbar; normal desktop keys retain their existing route. Focus changes are deferred outside active COM calls, limited to verified owned windows on the active viewer thread, and checked afterward. The consumed Escape pair does not leave a stray key release in the desktop. No global hook, input injection, foreground-stealing operation or shortcut-redirection change is added.

Active-object replacement now protects the complete COM reference lifetime against reentrancy, preserves a newer nested replacement and marks activation synchronization pending for the newly supplied object. These changes address concrete container-lifecycle defects. They do not establish that the earlier F8 problem is resolved for every application.

The separately staged desktop/physical build passed **1,974 focused checks**, including **67 action-intent checks, 215 navigation checks and 83 viewer checks** (23 new viewer-lifecycle checks). The final sources matched the staged build across 140 source/build/asset files. Compilation used warnings as errors; inert help and all focused tests passed without opening a desktop or changing session settings. These checks use supplied observations and fake COM/window boundaries. The running adaptive-desktop preview was left untouched during development; the new controls still require a supervised live trial before broader reliability claims.

## Optional desktop resolution requests

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44785093399/job/136457716214) at [`20b9b0c`](https://github.com/kazah-png/RETSAR/commit/20b9b0c00f65b03658589afb5a4479a15299ca8e) passed **2,165 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. It produced the `RETSAR-desktop-preview-windows-x64` artifact. The workflow executes only inert help and tests, without opening or resizing a desktop.

The viewer now provides an explicit **Match screen** action separate from image scaling and borderless presentation. It requests the current image viewport at 100% scaling, with an even width, bounded dimensions and a 16-million-pixel preview limit. It neither reconnects the child nor changes the host monitor. Entering presentation, returning to a window and DPI notifications never request a resolution automatically.

A request is guarded against reentrant COM callbacks and duplicate submission. The control must report a successful method result and a subsequent matching remote-size event; initial DesktopWidth/Height properties are diagnostic observations only. Unsupported methods, errors and expired confirmation waits are shown without claiming a successful change. The observation timeout cannot cancel a blocked COM method. A real child-mode resolution change can reposition application windows and increase rendering cost.

The passive continuity worker additionally reads current display-mode dimensions at the start and end, after rechecking its exact process/token session admission. Failed queries or missing dimension flags remain unknown. These read-only measurements can corroborate a supervised child-size change; neither the measurements nor local paint counts prove delivered frames or physical isolation.

The separately staged local desktop/physical build passed **1,669 focused checks**, including **107 resolution checks** and **81 continuity checks** (13 more than the preceding continuity contract). The final viewer also rebuilt successfully with warnings treated as errors and passed inert help. These tests use fake COM interfaces and supplied values; they do not open or resize a desktop. Public CI and supervised results are recorded separately. The supervised trial below verifies resolution changes and short visible continuity on this host. Resource cost, prolonged use and broader application behavior remain unmeasured.

### Supervised desktop resolution trial

The new viewer resumed the same related child desktop and retained the existing Notepad window. Its receipt records a single connection, completed sign-in and the same observed child, with no intervening disconnect or reconnect. The initial size event reported 1024×768. Explicit requests then changed it to **1104×695** in the ordinary viewer and **1920×1028** in second-monitor presentation. Each call returned `S_OK`, followed by a matching size event and a separately recorded property readback. The second request leaves 52 pixels of the 1920×1080 host monitor for RETSAR's toolbar; it does not change that physical monitor's mode.

Native readback verified the borderless viewer at **(1920, 0)–(3840, 1080)**. A bounded passive worker in the exact active child independently read `EnumDisplaySettingsEx(CURRENT_SETTINGS)` before and after its run. Both measurements reported **1920×1028**, with successful session guards and both dimension flags present. This corroborates an actual child-desktop mode change, rather than only an enlarged client image.

The first worker completed **60,109 ms, 239 timer ticks and 239 paints**, with maximum observed tick/paint gaps of 266 ms and error zero. However, the user never saw its counter. The capture helper's images were also unsuitable for establishing visible continuity during that run. The cause of the missing visual observation was not established; this first run proves mode measurements and local work only.

A single repeat used the same worker after bringing the viewer forward. Two direct observations showed the counter advancing from **12 to 41 seconds** without another activation between those captures. The user confirmed that it kept advancing while the principal desktop remained usable for pointer and keyboard interaction. The repeated worker completed **60,062 ms, 239 timer ticks and 239 paints**, again with maximum observed gaps of 266 ms, error zero and 1920×1028 at both endpoints. The resized desktop retained Notepad and was left connected on the secondary monitor.

Both fixed, hash-checked launchers completed successfully. Their worker-receipt hashes matched; their own temporary tasks were removed, and separate task lookups confirmed absence. Neither worker injected input or captured the screen. Parent sampling recorded ordinary activity and remained **inconclusive** for input isolation. The workers' machine-readable `clientDisplayContinuityVerified` and `physicalIsolationVerified` fields therefore stay false; the rendered observations and user report are separate evidence. This minute-long trial is not an endurance, frame-rate or resource-use benchmark and does not establish exclusive physical display or input ownership.

## Standard-monitor presentation and visible continuity

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44782710859/job/136449325109) at [`1dea764`](https://github.com/kazah-png/RETSAR/commit/1dea764f682055b43d4578ce875f43a8dd04a822) passed **2,045 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. It generated the `RETSAR-desktop-preview-windows-x64` artifact successfully. The run compiles the continuity worker and invokes only inert help/tests; it does not open a desktop or perform the supervised trial recorded below.

The viewer now offers **Use second monitor** and **Back to window**. It requires one uniquely observed secondary monitor and a normal viewer window; incomplete, duplicate or ambiguous observations are rejected. In that presentation trial, the host window became borderless with a compact return toolbar, while the RDP control stayed windowed and the child remained at 1024×768. No output was acquired, display configuration changed or child connection restarted. This is [host-composited presentation](STANDARD-MONITOR.md), not physical assignment.

Position and style changes require readback. Failed entry attempts roll back or preserve an explicit recovery state. Topology and DPI notifications are deferred outside native/COM transitions. Teardown is also deferred during a native window transition. The local Ctrl+Alt+F12 return shortcut keeps its own down/up pair balanced; its live keyboard behavior remains untested. The existing return button stays available after connection or restoration errors.

A separately staged local desktop build passed **1,549 focused checks**: the preceding 1,418 plus 63 presentation and 68 continuity checks. The new continuity worker was also verified as a Windows GUI executable, avoiding a separate console, and its help/default/invalid-argument paths were checked without opening its window. The complete public CI count above is separate from this focused local result; repeated checks must not be added together.

### Supervised standard-monitor trial

The staged viewer resumed the existing child 7 of parent 6 through the preserve-enabled mode. Its receipt recorded connected/logon events and `existing-child-resumed` at 9.953 seconds; the retained Notepad window was visible. The user activated presentation. Native readback verified the viewer at **(1920, 0)–(3840, 1080)** with its borderless style, and the rendered view showed the compact return toolbar on that secondary monitor.

A fixed, hash-checked private launcher ran the passive continuity worker in the exact active child. Its final receipt reported **60,000 ms, 238 timer ticks, 238 paints, maximum observed tick/paint gap 734 ms and error zero**. Two separately observed viewer images showed its counter advancing from 22 to 57 seconds. The user confirmed that the animation continued while typing and using the mouse normally on the principal desktop. These are short supervised observations, not a frame-rate, latency or endurance benchmark.

The worker generated no input or screen capture. Its own paint counts cannot certify client-side image delivery, so its machine-readable `clientDisplayContinuityVerified` remains false; the rendered observations and user report supply separate visual evidence. Parent sampling detected ordinary cursor/focus changes during use and correctly remained **inconclusive**, rather than claiming unchanged parent state or physical input isolation. The launcher reported result zero and removed its owned temporary task; a separate lookup confirmed that exact task was absent.

The user exercised return and re-entry. Receipts corroborated successful style/rectangle readback for the saved **(1936, 24)–(3056, 884)** ordinary window and subsequent secondary-monitor presentation. The same receipt contains one resumed connection and no intervening disconnect or new connection; the user confirmed the retained Notepad desktop. The final observed presentation state was `presented`, and the desktop was left open.

Real monitor removal/rearrangement, DPI changes, unusual failure recovery, the local shortcut and prolonged operation remain untested. This route preserves a useful separate logical desktop on an ordinary screen; it does not provide exclusive physical monitor ownership, a second physical cursor, or per-device keyboard/mouse routing.

## Physical-resource investigation and input foundation

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44777989415/job/136432833582) at [`f7fa2b7`](https://github.com/kazah-png/RETSAR/commit/f7fa2b795c9dc5b0f5480229572ac523a3fb3195) passed **1,914 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. It generated the `RETSAR-desktop-preview-windows-x64` artifact containing the desktop console, core CLI, viewer and read-only display diagnostic, plus the guide, license and checksums. The kernel adapter is excluded; CI does not build, install or execute it. Automated coverage, the separate local kernel build and real hardware observations are distinct evidence.

The console now includes **Devices**, a read-only keyboard/mouse inventory grouped by PnP container and function. USB ancestry must remain inside the same container; unknown identities, unsupported bus evidence and changing lists stay incomplete. The sample-data mode calls no hardware APIs. Group counts neither identify spare peripherals nor establish assignment. [Physical-seat design and limits](PHYSICAL-SEAT.md).

The separate display diagnostic was executed on the host through `Windows.Devices.Display.Core`. It completed with exit zero, a successful read-only state result, no stale observations and **20 targets: two connected standard monitors and 18 disconnected targets**. Both connected targets were classified `standard-monitor-ineligible` for the specialized-compositor route. No target was acquired and no configuration or session changed. The build SDK lacks the optional indirect-adapter projection; that field remains unavailable, not inferred. A normal-monitor rejection does not depend on that optional classification. This rules out the tested specialized-output route for the observed targets; it does not prove every possible display backend impossible.

A new inert multi-seat device allocator (28 checks in the physical-input build ramal) tracks exclusive device→seat assignment (grown to 41 checks including three simultaneous pairs and in-place seat growth): one device at most one seat, a child seat is admission-eligible only once it owns a keyboard and a mouse, and a consistency sweep rejects double-assignment. It is bookkeeping only and establishes no input intercept, session assignment or physical exclusivity.

A pure wire decoder (`windows_input_decode.hpp, 21 checks`) maps PS/2 scan-code make/break and 3-byte relative mouse packets into the router Event model, with a stateful mouse decoder that emits explicit button-up so held owners release. It is byte-transform only, with no Windows input API, hook, driver or session involvement.

The allocation-free per-device input policy has expiring leases, exact incarnation/epoch checks, bounded queues, paired-input ownership, reset barriers and removed-device rejection. Synthetic tests exercise expiry, broker loss, overflow and held keys/buttons. The original KMDF adapter compiled and linked as an **unsigned x64 pass-through driver**, and a negative compilation check rejected enabling routing. Source hashes matched the retained private build receipt. Its existing-output guard refused reuse without changing the prior report. No driver was installed or loaded, and there is no activation endpoint, authenticated broker/child transport or tested physical routing.

The staged desktop/physical build passed **1,418 focused checks**: the existing 1,212 desktop/child checks plus 57 display-model, 59 input-inventory and 90 input-router checks. JSON fixture parsing passed separately. The kernel build and routing-gate rejection are separate build evidence; its repeated 90 policy checks are not added again. The new Overview layout was observed, but visual validation of the Devices page is still pending. The complete public CI result above supersedes the focused count for automated coverage; the totals must not be added together.

The host initially exposed two 1920×1080 desktop monitors and one keyboard/mouse Raw Input collection each. A separately compiled read-only native inventory probe subsequently completed with one verified keyboard container, one verified mouse container, no unknown or software collections, no list change, no additional pair and error zero. It emitted only anonymous counts and status. The user confirmed having no second physical keyboard/mouse pair. This limits simultaneous physical-use acceptance; no current peripheral was reassigned. Physical display ownership, live input delivery and production recovery remain unfinished.

## Desktop fit and recovery presentation

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44774556188/job/136420774182) at [`7840e89`](https://github.com/kazah-png/RETSAR/commit/7840e89f4c50fab5b266dd5ff11e3534d9295011) passed **1,708 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. It generated the downloadable `RETSAR-desktop-preview-windows-x64` artifact. These automated checks validate the tested contracts; supervised connection evidence is recorded separately below.

The staged viewer requests client-side **Fit to window** on startup and offers **Actual size / Fit desktop** in its header. It verifies the Boolean mode returned by the control; a failed or ambiguous readback is not shown as successful fitting. Display-setting errors are nonfatal to the connection. The child desktop remains configured at 1024×768, and changing presentation does not reconnect the desktop or reposition its application windows. The display-setting helper retains its COM references inside the outbound-call guard, including reentrant reference and dispatch callbacks.

The console now refreshes its read-only observations when the user returns to it. Repeated activation events are coalesced, work is deferred while another refresh or launch is busy, and no idle polling loop or automatic reconnect is introduced. An eligible disconnected child is presented as **Ready to resume**, distinct from a new desktop that is ready to open.

A separate staged desktop build passed **1,212 focused checks**: 91 desktop-model, 24 launch-observation, 100 child diagnostic, 608 toggle, 45 client-gate, 76 input-contract, 124 client-mode, 59 diagnostic-event, 60 viewer and 25 viewport checks. These are supplied-value and fake-interface checks; they neither connect a desktop nor demonstrate real display scaling. This focused total is separate from the earlier complete C++/CLI and public CI baselines below and must not be added to their totals. Live presentation and resumption observations are recorded separately below.

During preparation for a supervised update, the user closed the previous viewer. Subsequent observation found its child disconnected while the child-session setting remained enabled. The inspected cleanup receipt ended at `restore-intent`, without a restore result or completed final receipt. The reason for that interruption is unknown. Neither disappearance of the viewer nor a recorded restoration intent proves that the setting was restored. This is an unresolved lifecycle observation, not successful cleanup or reconnect evidence.

### Supervised fitting and enabled-baseline resumption

The staged viewer resumed the exact existing child through the enabled-baseline mode. The inspected receipt recorded `Connect` returning `S_OK`, `OnConnected` at 8.109 seconds, `OnLoginComplete` at 9.875 seconds and `existing-child-resumed` at 9.937 seconds. The target remained child 7 of parent 6, rather than a newly created desktop. The rendered viewer showed **DESKTOP CONNECTED**, **Display: Fit to window**, and the retained Notepad window. This verifies startup fitting and resumption in this supervised environment; it does not establish support across hosts or display configurations.

In a subsequent manual check, the user confirmed that **Actual size** and **Fit desktop** worked, and that closing then resuming the viewer returned to the same Notepad window. That close/resume cycle and button behavior are user-reported evidence, separate from the inspected connection receipt and rendered startup state. The first inspection contained only the initial resumption. A subsequent inspection of the same receipt found a user-close event, successful final enabled readback and a completed final receipt: baseline preserved, no setting mutation owned, no restore attempted, no journal failure and failure HRESULT zero. This corroborates that viewer close preserving its enabled baseline; it does not claim restoration of a disabled setting. No sizing-toggle or second-resumption event was present, so those additional manual actions remain user-reported. These results do not resolve the earlier interrupted restoration or establish prolonged stability, automatic reconnect, all-application compatibility or exclusive physical devices.

## Desktop connection reliability

[Public Windows CI](https://github.com/kazah-png/RETSAR/actions/runs/44749707526/job/136334089075) at [`b972712`](https://github.com/kazah-png/RETSAR/commit/b972712342dba4ffc63ab6c194db96f81922530b) passed **1,593 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. The downloadable `RETSAR-desktop-preview-windows-x64` artifact was generated successfully. This result validates the code contracts, not live session creation or keyboard independence.

The console and experimental viewer now share listener classification. `WTSListen` rows remain visible metadata and are not queried for a signed-in user. Other query failures remain blocking; duplicate IDs and listeners masquerading as the parent or requested child are rejected. Injected-API tests cover failure cleanup without querying or changing Windows sessions.

After an explicit viewer launch the console retains the exact launched process handle and samples startup through asynchronous read-only refreshes. Observation stops after a matching active child/viewer is seen, process exit, an observation error, or 90 seconds. Timeout preserves uncertainty and prevents duplicate launch while the process remains unresolved. It never reconnects or terminates a process automatically.

The viewer now distinguishes Windows confirmation, transport connection, sign-in and verified child-desktop observation. Restoration after a connection failure is shown as a stopped connection, not a successful desktop. Keyboard accelerator forwarding guards the entire COM reference lifetime; pending activation notifications survive nested COM dispatch. These corrections do not yet prove application hotkey reliability or physical input exclusivity.

Validation: the complete local C++/CLI suite passed **1,589 checks** with no failures or skipped adversarial branches. A subsequent desktop-only rebuild included four additional launch-observation guard cases: **24 launch checks**, **48 desktop-model checks**, **60 viewer checks**, and all existing child contracts passed. The resulting distinct C++/CLI coverage is **1,593 checks**, not the sum of repeated runs. The separate Python supervisor suite passed **46 tests**. Builds do not open child desktops. The normal console was opened and visually checked against current host observations. Its Open action was exercised and the user completed Windows identity confirmation. The subsequent live new-child result is recorded below; reconnect and application-keyboard success are not claimed for this revision.

### Supervised connection of the reliability preview

The user completed the Windows confirmation and reported seeing the child desktop. The viewer visibly showed **DESKTOP CONNECTED**, with a distinct parent and child. Its new-child receipt recorded `Connect` returning `S_OK` at 1.969 seconds, authentication prompt display/dismissal at 2.203/12.391 seconds, `OnConnected` at 13.016 seconds, `OnLoginComplete` at 14.719 seconds and an active child observation at 14.750 seconds. A separate read-only API query confirmed enabled child-session support and the same parent/child relation. The baseline inventory was valid; its child-ID query had returned 1168, so `childAbsenceProven=false` remains correct.

An `OnLogonError(-2)` event preceded successful logon and the correlated active-child observation; the isolated event is not treated as a terminal failure. The inspected receipt contained no disconnect, fatal-error, deadline or cleanup event. Frame activation/deactivation notifications returned `S_OK` through the observed interval. The connection was left running.

Automated window clicks and a system-menu shortcut did not visibly change the elevated viewer. That control limitation does not establish failure of the user's input inside it. In the subsequent manual check, the user confirmed typing in Notepad, successful F5 date/time insertion inside RETSAR, and normal typing on the principal desktop afterward. This is a user-reported functional check, separate from automated keyboard injection. It verifies ordinary text and one application function key in this supervised session; it does not resolve the earlier Zzen F8 issue or establish all-shortcut compatibility, reconnect, sustained stability or exclusive physical devices.

## General-purpose desktop console and product identity

The [desktop preview CI run](https://github.com/kazah-png/RETSAR/actions/runs/43312642066/job/131512414242) at [`da9491c`](https://github.com/kazah-png/RETSAR/commit/da9491ccc636bcef6d184ba043c0ffd9d08991b6) passed **1,508 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. It successfully packaged and uploaded `RETSAR-desktop-preview-windows-x64`: the console, core CLI, child-session viewer, guide, license and SHA-256 manifest. The artifact is a developer snapshot, not a production installer.

RETSAR now presents itself as a general-purpose Windows desktop project. The native **RETSAR Desktop** console separates Overview, Displays and Activity, reads current session/display state asynchronously, and offers guarded open/resume actions through the existing child-session client. A clearly labeled `--preview` mode uses sample data without collecting session or device inventory or changing Windows sessions. The earlier gaming/automation pilot remains one application example, not a product dependency.

The project has an original two-desktop logo, scalable artwork, executable icons, a documented visual system, contributor guidance and structured issue templates. Public documentation distinguishes the working child-desktop preview from the unfinished physical multiseat and production lifecycle work. [Desktop guide](DESKTOP.md) · [Product scope](PRODUCT.md) · [Design system](DESIGN.md).

The management console refreshes only on explicit request and does not run an idle polling timer. The viewer cancels its 250 ms observation timer once a child connection is observed, eliminating 14,400 scheduled timer callbacks per connected hour; the previous connected-state callback already skipped COM/WTS queries. This is a control-flow reduction, not a measured CPU or memory saving. The new viewer also limits status invalidation to its header and filters accelerator forwarding to keyboard messages. Focus activation has new guarded forwarding, but F8 reliability remains unverified in a live session.

The complete local build passed **1,508 C++/CLI checks**, including 27 desktop decision checks and 30 inert viewer checks. Independent JSON parsing also passed. The final interface rebuild retained the same passing focused contracts. The three native sample-data views were inspected visually. Separate render fixtures checked the same layout at 100%, 125% and 150% scaling, including a short 430-DIP case; these fixtures do not establish physical monitor DPI behavior. The normal console observed the already-active child desktop and disabled duplicate opening. Manual refresh was checked without reconnecting it. Session admission and asynchronous shutdown paths were also reviewed independently. These checks do not create or reconnect a child desktop.

The active supervised pilot was preserved while the new interface and viewer were built separately. A new interface build does not retrofit the executable already running in that pilot. Automated tests, visual checks and CI packaging are recorded separately from live session evidence.

## First supervised Roblox and Zzen pilot

One Roblox account and an isolated Zzen copy ran in the native child desktop. After the user prepared the game and started Zzen with its own button, the bot detected **Play Again**, sent two bounded click attempts and recorded **one confirmed replay transition**. The next match was observed. The user confirmed normal mouse and keyboard use in the parent desktop while farming continued. [Trial details and limitations](CHILD-SESSION-INPUT.md#first-supervised-farming-cycle).

F8 did not activate Zzen in the observed viewer attempts; the button worked, and the hotkey cause remains unresolved. This is a supervised one-account pilot, not evidence of eight-hour stability, four-account capacity, exclusive physical devices or a complete ASTER replacement. The active pilot was left running.

## Child resumption and input diagnosis

The [resumption and input CI run](https://github.com/kazah-png/RETSAR/actions/runs/43303118692/job/131479239551) at [`d1c8719`](https://github.com/kazah-png/RETSAR/commit/d1c87195d66ad5b364232f09527dc35ca00078a6) passed **1,451 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. The real session/input observations below are separate supervised experiments.

The native child desktop was disconnected and later resumed as the same Windows session after the user completed Windows identity confirmation. The parent remained active. This establishes creation and interactive resumption on the observed host, while unattended authentication, owned-session logoff, physical device assignment and a production lifecycle remain open. [Observed client results](CHILD-SESSIONS.md).

A fixed, nonce-correlated Task Scheduler action reached the active child and rendered its own test window. A diagnostic mouse movement reached that window, while its 64-bit input marker arrived with only the low 32 bits. The strict probe rejected that mismatch and sent no F24 pair; its own cursor was restored and its temporary task was removed. A repeat observation recorded no cursor or foreground change in 493 parent samples. The corrected positive 31-bit tag then passed exact mouse and F24 down/up receipt, with cursor restoration, a zero task result, task removal and 39 unchanged parent samples. This is bounded synthetic session-input evidence, not physical keyboard/mouse exclusivity. [Input experiment and limitations](CHILD-SESSION-INPUT.md).

The combined local checks for this increment passed **1,451 C++/CLI checks**: the optional build covered the child and bridge contracts; the lifecycle and CLI suites were completed separately using a small C: test fixture because their existing file policy rejects a D: fixture. No adversarial branch was skipped. Build products and private reports stayed on D:. These local results are separate from the previously verified public CI run below.

An isolated existing Zzen preview copy was subsequently observed running in the child session, with its application window visible and initialization logged. Its default is paused; no farming was activated. The temporary launch task was independently confirmed absent while the same application process remained. The validly signed official Roblox application subsequently started in the same child and displayed its home screen; its temporary launch task was also removed. The supervised one-account replay described above subsequently verified a first farming cycle; prolonged use remains unverified.

## Native child desktop and remote-display preparation

The [child-client CI run](https://github.com/kazah-png/RETSAR/actions/runs/43295046562/job/131450985228) at [`95f4ad1`](https://github.com/kazah-png/RETSAR/commit/95f4ad16eeefadd229c902b7b47decdfaf6b645b) passed **1,242 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. Live child-desktop observations below are separate from these inert checks.

The [preparation CI run](https://github.com/kazah-png/RETSAR/actions/runs/43291934940/job/131440125569) at [`1ef0a47`](https://github.com/kazah-png/RETSAR/commit/1ef0a475eaf803436373c6bd868faac465753347) passed **1,204 C++/CLI checks, 46 Python tests and 220 inert PowerShell checks**, with no failures or skipped adversarial branches. The remote driver was separately compiled and validated locally; this workflow does not install or execute it.

The [child-session diagnostics](CHILD-SESSIONS.md) distinguish unsupported conclusions from actual API errors. On the observed Core-edition host, enabling failed without elevation, then succeeded after the user accepted Windows elevation; disabled state was restored and verified. That toggle did not connect a client. A subsequent original ActiveX client successfully configured explicit child mode, but its first real `Connect` returned `DISP_E_EXCEPTION` with underlying `E_INVALIDARG`. Disabled state was restored and the parent remained active. After explicitly enabling and reading back per-connection CredSSP support, a second experiment completed connection and logon, observed a new active child ID and rendered its desktop while the parent stayed active. This establishes a native child desktop on the tested Core host, not physical device isolation or a production lifecycle. The focused local suite added 100 status and 608 toggle checks using injected APIs only. The new client gate also passes 38 fake-interface checks; these do not establish a real connection.

A separate [remote IDD source package](../lab/idd-remote-reference/README.md) now compiles with the reviewed MSVC/WDK toolchain and passes universal INF validation. It uses a distinct remote hardware ID and the OS remote-session device contract, with an explicit 1280x720 path. Source/manifest/patch/build-artifact checks passed separately. It is unsigned, unstaged and unexecuted; the console IDD runtime evidence does not transfer to it. No remote display or physical input success is claimed.

## Authenticated service-control increment

The verified [service-control CI run](https://github.com/kazah-png/RETSAR/actions/runs/43289887808/job/131433002658) at [`2a063f4`](https://github.com/kazah-png/RETSAR/commit/2a063f4a89b409d67f29614c4a2bb27f16a75e88) passed **496 C++/CLI checks, 46 Python tests and 220 separate inert PowerShell checks**, with no failures or skipped adversarial branches. This run predates the child-session and remote-IDD-source increment.

The new [local control channel](SERVICE-CONTROL.md) reached the listener created by actual TermService in the disposable Server guest. A real explicit Start returned `E_INVALIDARG` (`0x80070057`) from `OnConnected`. No new user session or device isolation was observed. The service-restart capture initially missed delayed provider loading; a cold-start capture then recorded 34 provider events with zero reported loss. Exact owned registration, tracing and DLL cleanup was verified afterward.

The local focused C++ suite passed **378 checks**: 125 existing bridge mocks, 31 control-protocol checks, 54 worker checks, 129 licensing-framing checks and 39 remote-display-contract checks. These are inert tests; the live guest observation is separate. PowerShell 5.1 passed **97 activation** and **87 boot-trace** pure checks for explicit control opt-in and exact cleanup, including compatibility with previous receipts. These new focused results do not replace the historical complete core/CLI baseline below.

Review fixed stop-time callback retention and loss accounting. The worker tests exercise an actual fixture DLL remaining loaded while a fake callback is blocked, then unloading after stop and return. They do not claim that a stuck Windows callback can be forcibly canceled. The [licensing adapter](LICENSE-TRANSPORT.md) validates only transport framing; the genuine licensing engine, remote display driver and physical input backend are still missing.

## SDK bridge and laboratory supervision checkpoint

The last complete local C++/CLI baseline passed **242 checks**, including **125 mock RDS checks**. The supervisor suite now has **46 separate inert Python tests**, and local guest-helper checks total **175**: 27 observer, nine reference-marker, 73 activation and 66 boot-trace checks. These helpers exercise pure logic and synthetic buffers; they do not run guest operations.

The earlier complete [Windows CI baseline](https://github.com/kazah-png/RETSAR/actions/runs/43277022578/job/131388022533) passed at commit [`8b5f425`](https://github.com/kazah-png/RETSAR/commit/8b5f425439ef328964cbf51c9508c33b3626ffa6): **243 C++/CLI checks, 46 separate Python tests and 175 separate inert PowerShell checks**, with no failed or skipped checks. Its PowerShell scope was 27 observer, nine reference-marker, 73 activation and 66 boot-trace checks; it also parsed five guest scripts without executing them. The table below keeps local and CI scopes separate.

The bridge tests load the explicit DLL and fake callback objects; they do not register COM classes or call an RDS service. The Python suite uses fake Windows API calls and inert configuration/template checks. Separate local native checks verified termination and kill-on-job-close with two newly created sleeping Python helpers. Those native process checks were not part of CI and did not create a VM or Windows session.

Review corrected the required readiness notification order, serialized outgoing cancellation, preserved original cancellation failures, and retained early QEMU startup errors in the laboratory log.

The narrow settings fix accepts a null optional `IWRdsProtocolSettings` interface and still rejects a null required `WRDS_SETTINGS` structure. Sixteen added mock checks cover reference retention, replacement, rejection and release. The structure's service policy is still not interpreted; successful reference management is not complete RDS initialization. The [integration-gaps review](RDS-INTEGRATION-GAPS.md) records the remaining contracts.

An earlier guest installation reached Windows Setup but failed during `oobeSystem`. Read-only inspection of the guest logs identified `FirstLogonCommands/SynchronousCommand/CommandLine` as invalid with error `0x80220005`. Its generated command contained 1,318 characters, exceeding the documented limit of 1,024. The fixed template now contains a 309-character launcher and no encoded-command placeholder; a regression test checks the constraint. [Microsoft CommandLine documentation](https://learn.microsoft.com/en-us/windows-hardware/customize/desktop/unattend/microsoft-windows-shell-setup-firstlogoncommands-synchronouscommand-commandline).

The qcow2 structural check passed, but that did not establish successful Windows setup or repair the invalid answer file. Laboratory asset relocation was verified before starting a fresh corrected installation from a private root on D:, under the same 4 GiB RAM and two-vCPU budget. That corrected installation reached its first Administrator desktop. A guest screenshot showed the desktop and the bootstrap collecting role data; the serial report recorded `retsar.guest-bootstrap.v1`, `phase=environment-verified`, `computer=RETSARLAB`, Windows Server 2022 Standard Evaluation and `createdSeat=false`.

The TCG guest was then shut down cleanly: QMP reported `guest-shutdown` and the process exited with code zero. A stopped-guest checkpoint of the disk and writable firmware was verified with SHA-256. A separate read-only host capability query returned `S_OK`, four bytes and `HypervisorPresent=TRUE`; no Windows feature or service was changed. The explicit WHPX launch reached the guest desktop under the same resource budget. QEMU emitted `Ignoring request for interrupt vector 0`; that warning did not prevent the observed desktop and bootstrap result, but its wider impact has not been established.

Rerunning the bootstrap inside that guest emitted `environment-verified` and then `rdsh-configured`, with `installed=true`, `serviceStatus=Running`, `providerRegistered=false` and `createdSeat=false`. This verified the role and running service. The subsequent guest-local RDP reference has now produced a distinct active user logon and a running probe inside it, as detailed below; it is not an operational RETSAR provider. The native executor stays blocked and physical-seat P0 remains open. These guest observations are separate from the automated test totals and do not grant approval for another deployment.

The laboratory supervisor now permits a private root on C: or D: while monitoring free space on both C: and the selected laboratory volume. Other volumes are rejected before filesystem access. This change applies only to the disposable laboratory; the core's C-only journal and CLI output policy remains unchanged.

## Current evidence · 0.2.0-engine-preview

| Check | Latest local result | Verified public CI result (`8b5f425`) |
| --- | --- | --- |
| Model, validation and capabilities | 25 passed | 25 passed |
| Lifecycle, journal and recovery | 57 passed | 58 passed |
| CLI contracts and file output | 6 passed | 6 passed |
| Laboratory probe argument/session-gate tests | 29 passed | 29 passed |
| RDS bridge mock callback contracts | 125 passed | 125 passed |
| **C++/CLI total** | **242 passed, 0 failed** | **243 passed, 0 failed, 0 skipped** |
| Python supervisor and answer-template tests; no guest execution | 46 passed, separate from C++/CLI total | 46 passed, 0 failed, 0 skipped; separate from C++/CLI total |
| Pure observer PowerShell checks; no WTS calls | 27 passed, separate from C++/CLI and Python totals | 27 passed, 0 failed; separate from other totals |
| Pure reference-marker PowerShell checks; no account operations | 9 passed, separate from other totals | 9 passed, 0 failed; separate from other totals |
| Inert activation PowerShell checks | 73 passed | 73 passed, 0 failed |
| Inert boot-trace PowerShell checks | 66 passed | 66 passed, 0 failed |
| **PowerShell helper total** | **175 passed, separate from other totals** | **175 passed, 0 failed, 0 skipped; separate from other totals** |
| Native supervisor checks with owned helper processes | 2 passed, separate from test-suite totals | Not run |
| Guest PowerShell script syntax; no script execution | All 5 guest scripts parsed separately | 5 scripts parsed; separate from test-suite totals |
| Independent JSON parsing by PowerShell | Passed, additional to the total | Passed, additional to the total |
| Adversarial junction branch | **1 not exercised** | Exercised and included among lifecycle passes |
| x64 C++17 build with `/W4 /WX` | Passed | Passed |
| Probe interactive mode | Executed inside the Server guest's RDP candidate; exported JSON and account SID comparison verified | **Not run** |

The local adversarial test tried to convert its own temporary directory on C: into a junction targeting another temporary directory on C:. Windows rejected the mutation with error **5 — access denied**, so the redirected-child branch was not exercised locally and is not counted as passed. CI allowed and verified that branch, accounting for the one-check difference between the C++/CLI totals.

Historical baselines: [`b4eb74e`](https://github.com/kazah-png/RETSAR/actions/runs/42802709727/job/129784014483) passed 227 C++/CLI checks and 16 Python tests in CI; the earlier core/probe-only [`27893ec`](https://github.com/kazah-png/RETSAR/actions/runs/42795998244) passed 117 checks locally and 118 in CI. Those checks are included in the current suite, not additional passes to add to its totals. Each linked run validates only its tested revision.

## Milestone: transactional foundation

**Status: implemented and tested with an explicit simulated provider.**

Evidence covers:

- Exclusive journal writers, including a separate-process test.
- Rejection of corruption, partial records, invalid sequences and accidental initialization of a missing journal.
- Reservations, configuration bounds, altered or expired tokens and external inventory changes.
- Simulated startup and reverse compensation, with bindings tied to the exact session owned by the run.
- Uncertain outcomes, write failures, lost receipts, engine restarts and reused resource IDs.
- Read-only reconciliation and conservative presentation of historical states.
- Writing the RETSAR schema and reading the former identifier without rewriting the journal.
- Blocked native Windows capabilities and creation-only CLI output.

The public executable is linked with the transactional core. The simulated provider is compiled only into tests. This suite does not inventory host devices or create or modify Windows seats.

## Milestone: laboratory observation instrument

**Status: instrument compiled and executed in the Server RDP candidate; exported report and account SID comparison verified.**

`RETSAR-seat-probe` is separate from the main executable. Its 29 pure checks cover arguments and the gate comparing the declared candidate and reference sessions. The build still invokes only its help. In a separate live guest experiment, interactive mode ran inside the newly observed candidate with the original console declared as reference.

The instrument declares `createdSession=false` and `independenceNotProven=true`. It requires manual window activation and counts messages without treating their presence as proof of origin. Its design and limits are documented in [NATIVE-BACKEND.md](NATIVE-BACKEND.md#c-laboratory-instrument).

The exported probe JSON confirmed `WinSta0` / `Default` and complete own-process SID, authentication LUID, PID and creation-time fields, with zero identity-query errors. Its user SID matched the separately retained reference-account receipt, and its session matched the candidate in the connected WTS snapshot. The observed adapter was Microsoft Basic Render Driver with `hardwareAdapterObserved=false`. Input counters showed three mouse movements, one button event and one key-down event delivered through the synthetic QMP/VNC/RDP path. The probe terminated when its own window closed. This validates the report and observed delivery to the probe, not physical routing, exclusive input, provider ownership or GPU presentation.

## Milestone: Server reference experiment

**Status: concurrent reference-account and console logons verified; an exported probe report passed inspection, and a separate manual same-boot sign-out/cleanup cycle passed independent checks. The connection helper still reaches its observation timeout.**

The latest [guest-local RDP reference](../lab/RDP-REFERENCE.md) repeat produced complete baseline, connected and cleaned WTS snapshots from one boot. They show the fresh reference account absent, active and absent respectively, with a new account SID. The original console was active at all three observations with unchanged logon time. Sign-out was requested inside the candidate desktop. Guarded cleanup reported `owned-account-and-reference-files-removed`; separate checks confirmed account, credential and reference-directory absence. The probe was not rerun in this cycle: its independently inspected report belongs to the earlier experiment described above. The laboratory then shut down normally, with QMP `guest-shutdown` and supervisor exit code zero.

Both connection-helper runs reported `Observation window expired`, with no normal `client-exited-observation-required` phase. The manually observed lifecycle and receipt-based cleanup succeeded independently of that timeout. They do not establish normal helper completion, continuous input isolation between snapshots or an operational RETSAR provider. The connection preserved Windows authentication and licensing decisions, and its public certificate fingerprint was compared with the guest listener's reference.

Live execution exposed two diagnostic errors. The observer queried two `WTSListen` rows for logon identity; it now preserves them as listeners and retains every applicable-session error, covered by 27 inert checks. Account creation initially failed because its description was 53 characters rather than at most 48; both creation and cleanup now derive the same 43-character marker with the full GUID, covered by nine AST/string checks.

The earlier experiment lost its controller before final WTS enumeration and cleanup. QEMU was no longer running; its stopped disk passed a read-only qcow2 structural check, which does not prove a clean shutdown or filesystem integrity. Receipt-based recovery after a guest restart verified account, credential, directory and candidate-session absence. That recovery is evidence from another boot, distinct from the later same-boot repeat.

Neither display names, session IDs nor a standalone token report prove ownership by the RETSAR provider. This reference uses Microsoft's existing Server RDP stack and does not satisfy the native provider or physical multiseat milestone.

## Milestone: real provider activation

**Status: TermService loaded the provider, initialized the manager and started its listener in the disposable Server guest. No client connection, licensing exchange or RETSAR-created user session has been demonstrated.**

The first two [activation trace experiments](ACTIVATION-TRACE.md) produced four service captures: minimal registration with a service restart and a cold boot, followed by an owned listener with `fEnableWinStation=1` under the same two startup routes. Each retained two system metadata records, zero RETSAR events and `EventsLost=0`. The first service restart also produced LocalSessionManager event 17, `0x800706BA`, despite TermService reporting Running. Successful AutoLogger startup statuses were not treated as provider readiness.

A separate explicit COM control constructed the manager and emitted 31 decoded RETSAR events, all from the control process rather than TermService. Those first two experiments completed verified cleanup: owned traces were stopped, AutoLogger and provider keys and DLLs were removed, and the standard RDP listener remained unchanged. Receipts and captured evidence were retained for targeted diagnosis. The listener flag is an inference from Microsoft's RDP-Tcp troubleshooting guidance; its presence alone did not produce observed custom-provider activation.

The third attempt corrected the staged DLL's observed DACL, adding explicit NetworkService read/execute while retaining SYSTEM/Administrators full control. Its trace contained **21 decoded RETSAR events, all from the independently identified TermService process**, and the collector observed the loaded module. Manager initialization, listener creation and `StartListen` returned `S_OK`; WTS showed a new listener without an added interactive user. `GetSettings` returned `E_NOTIMPL` and the service continued to `StartListen`; a later `NotifyServiceStateChange` also returned `E_NOTIMPL`. The third attempt completed verified removal of its owned provider registration and DLL, with the standard RDP listener unchanged and captured evidence retained. No boot trace was armed. This is service/listener activation evidence, not a connection or seat.

A guest restart under WHPX reached virtual-processor exit 4 and QMP `guest-panic`, with process exit code zero. That exit code was not a clean-shutdown result. The stopped disk passed a read-only qcow2 structural check, which does not establish filesystem integrity. Clean guest power-off and a fresh supervised launch subsequently worked; reset reliability remains unresolved.

Current development, builds and heavy laboratory assets are on D:. Host multiseat software, host display/input assignments and unrelated volumes remain untouched. These observations do not advance physical-seat P0 to complete.

## Milestone: console indirect-display reference

**Status: a bounded guest device lifecycle and acquired-buffer evidence were observed; cleanup was independently verified after a cold boot.**

The separate [console IDD experiment](../lab/idd-reference/RESULTS.md) installed its guest-only signed package and ran the device holder for 120 seconds. The helper exited with code zero and verified creation, started/present state, handle closure and disappearance. Its trace contained 22 provider events from one PID, with device/adapter initialization, monitor arrival, mode handling and successful D3D initialization. `FramesAcquired` reported `Count=1`; `DriverUnload` later reported a total of three acquired buffers and two assigned swapchains. ETW reported zero lost events and buffers.

The first `SwapchainSetDevice` returned `DXGI_ERROR_ACCESS_LOST` (`0x887A0026`) at trace offset +0.247 seconds; a second assignment succeeded at +0.250 seconds. `AcquireStopped` returned the same error at +119.691 seconds, followed by unload about 11 milliseconds later. This timing is compatible with teardown, but the holder's close action has no corresponding timestamped event, so causality is not established. No moving-pixel output, sustained rendering or hardware acceleration was demonstrated.

Receipt-based cleanup reported removal of the owned package, device and certificate and restoration of the guest boot setting, with no recorded cleanup failure. A separate cold boot confirmed the new boot, absence of owned certificates, package, software devices and provider registration, and a stopped trace. The test-signing setting was absent both in the original baseline and in the verified current configuration. This console virtual display is separate from the RDS provider/listener experiment: it establishes neither remote-session display binding nor a new user session, independent input or a physical second seat. Source licenses and compilation constraints remain recorded in the [reference directory](../lab/idd-reference/README.md).

## Milestone: native session research

**Status: candidate interfaces identified; no operational provider demonstrated.**

Static analysis identified coordination of existing sessions, communication with a driver and process launch within a specified session. The investigated indirect call resolved to an update of the active-console identifier. That path did not provide a verified contract for creating a new independent interactive session. It also does not establish that such creation is impossible through other mechanisms.

Those investigated operations were not executed and system sessions were not modified. This behavioral summary includes no proprietary binaries, decompilations or private protocols. It adds no test passes and establishes no native Windows capability.

The [native backend investigation](NATIVE-BACKEND.md) identifies a public RDS protocol-provider candidate and separates its laboratory acceptance gates from the physical-seat requirement. The [integration-gaps review](RDS-INTEGRATION-GAPS.md) explains why the partial bridge cannot yet create a supported first session. The remaining step is to validate a mechanism that creates a new interactive session, proves ownership, preserves the reference seat and removes only the created instance.

## Milestone: reproducible public build

**Status: public Windows CI passed at the linked revision.**

[Windows CI](../.github/workflows/windows.yml) copies the required sources, tests, laboratory files and build script to a verified temporary directory on C: to preserve the engine's file policy. It compiles the engine, laboratory instrument and optional SDK bridge, then runs pure tests, mock callback checks, CLI checks, the Python fake-API suite and inert PowerShell helper checks. The PowerShell checks parse source, compile extracted native declarations and inspect pure values or synthetic buffers without executing guest scripts or invoking WTS, ETW control, account, registry or service operations. CI invokes only the probe's help and does not launch a VM or run the native helper-process smoke test.

The SDK selection checks for the required UCRT headers, x64 libraries and manifest tool before choosing an installed version. A previous CI build exposed an incomplete SDK directory; the passing run validates the corrected selection in that environment.

The workflow badge refers to CI for its specific revision. It is not a native-seat readiness indicator.

## Reproducing the checks

From an ordinary directory on C:, with the [build prerequisites](../README.md#build-and-explore):

```powershell
.\build.ps1 -Test -Lab -RdsLab
python -B -m unittest discover -s lab -p test_supervise_qemu.py -v
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\guest_session_observer_tests.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\guest_rdp_reference_tests.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\guest_provider_activation_tests.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\guest_provider_boot_trace_tests.ps1
```

The suite prints individual outcomes and identifies unexercised branches. Temporary artifacts are written under `build/` and CLI reports under `reports/`; those directories are not published source. The CLI validation report includes the hash of the checked local executable.

## Bridge RDS -> lifecycle ownership mapping (inert, header-only)

[`b677616`](https://github.com/kazah-png/RETSAR/commit/b677616) adds a **pure**, header-only
translation (`src/rds/bridge_ownership.hpp`) that maps a laboratory RDS bridge outcome
(`ExperimentOutcome` + connection fields) to the `SeatLifecycleEngine` contract states
(`AcquireState`, `Ownership`, `QueryState`, `ReleaseState`). It is deliberately
**conservative**: it never manufactures `Owned` ownership from the lab bridge (which,
per its own contract comment, cannot prove physical ownership), never infers an
`Absent` resource without a terminal event, and returns `Unknown`/`Uncertain` for
anything not positively established. Absence of proof is not treated as proof of
absence.

`tests/bridge_ownership_tests.cpp` runs **24 inert checks** (compiled with warnings as
errors, wired into `build.ps1 -RdsTests`) covering accepted connections, logon errors,
pre-connect cancellation, terminal close/broken connection, missing connection-id, and
`decodeOutcome` round-tripping. This is mapping *logic* only: no COM objects, no RDS
service, and no Windows session or device API is touched. This translation is the
foundation a future `WindowsSeatExecutor` would use when the bridge provides real
connection events; it does **not** by itself establish a native seat.

[`1183433`](https://github.com/kazah-png/RETSAR/commit/1183433) then adds
`src/rds/windows_bridge_executor.hpp`, a `SeatExecutor` that consumes the mapping via a
`SeatBridge` seam (a thin adapter over `IRetsarRdsLabControl`) and drives
acquire/release/ownership/query through the same conservative translation. It advertises
no physical capability: `sessionLifecycle`, `assignOutputs`, `independentInput`,
`seatLifecycle`, and `systemBackend` all stay unsupported/unimplemented, and it never
claims to have created or owned a real Windows seat.

`tests/windows_bridge_executor_tests.cpp` runs **16 inert checks** (warnings as errors,
wired into `build.ps1 -RdsTests`) with a fake `SeatBridge` covering accepted connections
(→ `Created` receipt but `Ownership::Unknown`), missing connection-id (→ `Uncertain`),
logon errors (→ FINAL `NoEffect`), terminal close on release (→ `Released`), and
no-signal attempts (→ `Uncertain`/`Unknown`). This is adapter *logic* only, driven by a
fake bridge: no COM objects, no RDS service, and no Windows session/device API is
touched. The real `IRetsarRdsLabControl` adapter and the supervised live run remain the
operator's verification step.

[`98e1b1d`](https://github.com/kazah-png/RETSAR/commit/98e1b1d) completes the in-process
glue by adding the **real adapter** `LabBridgeSeatPort`
(`src/rds/lab_bridge_seat_port.hpp`) that forwards `StartExperiment`/`Continue`/`Cancel`
to `IRetsarRdsLabControl`, then decodes the bridge outcome and drains terminal events
into the same conservative `BridgeOwnershipView`. `tests/lab_bridge_seat_port_tests.cpp`
runs **5 inert null-safe wiring checks** (warnings as errors, wired into
`build.ps1 -RdsTests`). The three layers are now connected: bridge → adapter
(`LabBridgeSeatPort`) → conservative mapping → `SeatExecutor` (`WindowsBridgeSeatExecutor`)
→ `SeatLifecycleEngine`. Connecting this stack to a **live** `IRetsarRdsLabControl` run -
the actual listener in an RDS lab - remains the operator's supervised verification step
and is not performed here.

[`3cc8785`](https://github.com/kazah-png/RETSAR/commit/3cc8785) wires the layered stack to
the **real bridge binary** through `src/lab/rds_bridge_harness.cpp`. The harness loads
`dist/lab/RETSAR-RdsBridge.dll`, binds the adapter and runs **6 inert checks** directly
against that binary: a WINDOWS stack domain, a real bridge control bound with a provider
epoch, no exposed physical capability, engine `Prepare` closed at the capability gate,
nothing persisted and no provider/control call issued before the gate, and a status that
never claims an operational multiseat. It is compiled and executed by `build.ps1 -RdsTests`
(warnings as errors) inside the RDS laboratory ramal. This validates layer wiring against the
real DLL rather than a source fake. It performs no `TermService` work, session creation,
`StartListen`, or device mutation: proving and owning a live seat remains the operator's
supervised step.

[`run-rds-evidence.ps1`](../lab/run-rds-evidence.ps1) is a small reproducible wrapper for the
controlled service experiment. Without `-Dispatch` it validates the bridge artifacts, reports
the running `TermService` and writes a timestamped evidence report without firing anything
(safe on any host). With `-Dispatch -RunId <receipt run id>` it fires the single `--start`
attempt against the registered listener and records the result verbatim. It requires the
registration receipt's run id and refuses to dispatch without it. It validates syntax under
`/W4`-style parsing and the three local paths (no id / malformed id / valid id without
dispatch) behave as documented. It never claims a created session; the current bridge still
returns its licensing/connection error until the P0 contracts are implemented.

## Unverified capabilities

The available evidence does not establish:

- Creation of a second real Windows seat.
- Independent physical displays or input routing between users.
- Support for specific applications, simultaneous accounts or prolonged operation.
- Recovery from every combination of power loss, hardware failure or malicious journal changes.

The next acceptance milestone is [P0](ROADMAP.md): an independent laboratory demonstrates a real second seat with verifiable ownership, safe teardown and preservation of the existing seat. Native capabilities remain `NOT_IMPLEMENTED` until the necessary evidence exists.

Open tracking: [create an owned session](https://github.com/kazah-png/RETSAR/issues/1) and [demonstrate independent display/input](https://github.com/kazah-png/RETSAR/issues/2).
