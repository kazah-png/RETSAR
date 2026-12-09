param([switch]$Test,[switch]$Lab,[switch]$RdsLab,[switch]$RdsTests,[switch]$ChildSessionLab,[switch]$Desktop,[switch]$PhysicalSeatLab)
$ErrorActionPreference='Stop'
if($RdsTests -and !$RdsLab){throw '-RdsTests requires -RdsLab.'}
$base=$PSScriptRoot
if($Desktop){$ChildSessionLab=$true}
# Keep binaries and sources beside the checkout. Only the core's small path-
# policy fixtures need C:, including when the repository itself lives on D:.
$testOutputDirectory=Join-Path $base 'build'
if($Test -and [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($testOutputDirectory)) -ine 'C:\'){
 $testTemp=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Temp'
 $testTemp=[IO.Path]::GetFullPath($testTemp)
 if([IO.Path]::GetPathRoot($testTemp) -ine 'C:\'){throw 'The core tests require a small temporary fixture directory on C:.'}
 $testOutputDirectory=Join-Path $testTemp ('RETSAR-tests-'+[guid]::NewGuid().ToString('N'))
 New-Item -ItemType Directory -Path $testOutputDirectory | Out-Null
 Write-Output "Core test fixtures: $testOutputDirectory. Build products remain in $base."
}
$vswhere='C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
if(!(Test-Path -LiteralPath $vswhere)){throw 'Visual Studio Build Tools with C++ and the Windows SDK are required.'}
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){throw 'C++ build tools were not found.'}
$vcInstall=Get-ChildItem -LiteralPath "$vs\VC\Tools\MSVC" -Directory |
 Where-Object {$_.Name -match '^\d+(\.\d+)+$' -and
  (Test-Path -LiteralPath (Join-Path $_.FullName 'bin\Hostx64\x64\cl.exe')) -and
  (Test-Path -LiteralPath (Join-Path $_.FullName 'include\vcruntime.h')) -and
  (Test-Path -LiteralPath (Join-Path $_.FullName 'lib\x64\libcmt.lib'))} |
 Sort-Object {[version]$_.Name} -Descending | Select-Object -First 1
if(!$vcInstall){throw 'A complete x64 C++ compiler installation was not found.'}
$vc=$vcInstall.FullName
$sdk='C:\Program Files (x86)\Windows Kits\10'
# An Include directory may belong to a partial SDK installation. Select a
# version only when its compiler headers, x64 libraries and manifest tool exist.
$sdkInstall=Get-ChildItem -LiteralPath "$sdk\Include" -Directory |
 Where-Object {
  $candidateVersion=$_.Name
  if($candidateVersion -notmatch '^\d+(\.\d+){3}$'){return $false}
  $required=@("Include\$candidateVersion\ucrt\crtdbg.h","Include\$candidateVersion\um\Windows.h",
   "Include\$candidateVersion\shared\sdkddkver.h","Lib\$candidateVersion\ucrt\x64\ucrt.lib",
   "Lib\$candidateVersion\um\x64\kernel32.lib","bin\$candidateVersion\x64\mt.exe","bin\$candidateVersion\x64\rc.exe")
  @($required | Where-Object {!(Test-Path -LiteralPath (Join-Path $sdk $_) -PathType Leaf)}).Count -eq 0
 } | Sort-Object {[version]$_.Name} -Descending | Select-Object -First 1
if(!$sdkInstall){throw 'A complete Windows SDK with UCRT headers, x64 libraries, mt.exe and rc.exe is required.'}
$ver=$sdkInstall.Name
Write-Output "Toolchain: MSVC $($vcInstall.Name); Windows SDK $ver; x64."
$inc=@("$vc\include","$sdk\Include\$ver\ucrt","$sdk\Include\$ver\um","$sdk\Include\$ver\shared") | ForEach-Object { '/I'+$_ }
$libs=@("$vc\lib\x64","$sdk\Lib\$ver\ucrt\x64","$sdk\Lib\$ver\um\x64") | ForEach-Object { '/LIBPATH:'+$_ }
New-Item -ItemType Directory -Force -Path "$base\build","$base\dist","$base\reports" | Out-Null
$compilerPathBefore=$env:PATH
$env:PATH="$vc\bin\Hostx64\x64;$sdk\bin\$ver\x64;$env:PATH"
Push-Location -LiteralPath "$base\build"
try {
 & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\src\main.cpp" "$base\src\windows_inventory.cpp" "$base\src\lifecycle.cpp" "$base\src\journal.cpp" "/Fe:$base\dist\RETSAR.exe" /link /SUBSYSTEM:CONSOLE /MANIFEST:EMBED "/MANIFESTINPUT:$base\src\app.manifest" @libs user32.lib wtsapi32.lib bcrypt.lib
 if($LASTEXITCODE -ne 0){throw 'RETSAR compilation failed.'}
 if($Desktop -or $ChildSessionLab){
  & "$sdk\bin\$ver\x64\rc.exe" /nologo @inc "/I$base\assets" "/fo$base\build\RETSAR-brand.res" "$base\src\desktop\resources.rc"
  if($LASTEXITCODE -ne 0){throw 'RETSAR application icon resource compilation failed.'}
 }
 if($Desktop){
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\src\desktop\main.cpp" "$base\build\RETSAR-brand.res" "/Fe:$base\dist\RETSAR-Desktop.exe" /link /SUBSYSTEM:WINDOWS /MANIFEST:EMBED "/MANIFESTINPUT:$base\src\desktop\desktop.manifest" @libs user32.lib gdi32.lib wtsapi32.lib shell32.lib ole32.lib advapi32.lib dwmapi.lib setupapi.lib cfgmgr32.lib
  if($LASTEXITCODE -ne 0){throw 'Desktop console compilation failed.'}
  # Inert help only; the build never opens the GUI or creates a desktop.
  & "$base\dist\RETSAR-Desktop.exe" --help | Out-Host
  if($LASTEXITCODE -ne 0){throw 'Desktop console help check failed.'}
 }
 if($Test -or $Desktop){
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\desktop_model_tests.cpp" "/Fe:$base\build\RETSAR-desktop-model-tests.exe" /link /SUBSYSTEM:CONSOLE @libs wtsapi32.lib
  if($LASTEXITCODE -ne 0){throw 'Desktop model test compilation failed.'}
  & "$base\build\RETSAR-desktop-model-tests.exe"
  if($LASTEXITCODE -ne 0){throw 'Desktop model tests failed.'}
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\desktop_launch_tests.cpp" "/Fe:$base\build\RETSAR-desktop-launch-tests.exe" /link /SUBSYSTEM:CONSOLE @libs wtsapi32.lib
  if($LASTEXITCODE -ne 0){throw 'Desktop launch test compilation failed.'}
  & "$base\build\RETSAR-desktop-launch-tests.exe"
  if($LASTEXITCODE -ne 0){throw 'Desktop launch tests failed.'}
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\desktop_action_intent_tests.cpp" "/Fe:$base\build\RETSAR-desktop-action-intent-tests.exe" /link /SUBSYSTEM:CONSOLE @libs wtsapi32.lib
  if($LASTEXITCODE -ne 0){throw 'Desktop action intent test compilation failed.'}
  & "$base\build\RETSAR-desktop-action-intent-tests.exe"
  if($LASTEXITCODE -ne 0){throw 'Desktop action intent tests failed.'}
 }
 if($PhysicalSeatLab){
  $cppwinrt=Join-Path $sdk "Include\$ver\cppwinrt"
  if(!(Test-Path -LiteralPath (Join-Path $cppwinrt 'winrt\Windows.Devices.Display.Core.h'))){throw 'Physical display diagnostics require the Windows SDK C++/WinRT headers.'}
  New-Item -ItemType Directory -Force -Path "$base\dist\lab" | Out-Null
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "/I$cppwinrt" "$base\src\lab\physical_display_probe.cpp" "/Fe:$base\dist\lab\RETSAR-physical-display-probe.exe" /link /SUBSYSTEM:CONSOLE /MANIFEST:EMBED "/MANIFESTINPUT:$base\src\app.manifest" @libs windowsapp.lib
  if($LASTEXITCODE -ne 0){throw 'Physical display diagnostic compilation failed.'}
  & "$base\dist\lab\RETSAR-physical-display-probe.exe" --help
  if($LASTEXITCODE -ne 0){throw 'Physical display inert help failed.'}
 }
 if($Test -or $Desktop -or $PhysicalSeatLab){
  foreach($contract in @('physical_display','physical_input_inventory','physical_input_router','seat_input_allocator','seat_assignment_integration','windows_input_decode')){
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\${contract}_tests.cpp" "/Fe:$base\build\RETSAR-${contract}-tests.exe" /link /SUBSYSTEM:CONSOLE @libs user32.lib setupapi.lib cfgmgr32.lib
   if($LASTEXITCODE -ne 0){throw "Physical resource test compilation failed: $contract"}
   & "$base\build\RETSAR-${contract}-tests.exe"
   if($LASTEXITCODE -ne 0){throw "Physical resource tests failed: $contract"}
  }
  $displayFixture=& "$base\build\RETSAR-physical_display-tests.exe" --json-fixture | ConvertFrom-Json
  if($displayFixture.schema -ne 'retsar.physical-display-status.v1' -or $displayFixture.physicalSeatVerified -ne $false){throw 'Display fixture JSON contract failed.'}
  Write-Output 'PASS JSON physical display fixture; no display queries or assignments.'
 }
 if($Lab){
  New-Item -ItemType Directory -Force -Path "$base\dist\lab" | Out-Null
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\src\lab\seat_probe.cpp" "/Fe:$base\dist\lab\RETSAR-seat-probe.exe" /link /SUBSYSTEM:CONSOLE /MANIFEST:EMBED "/MANIFESTINPUT:$base\src\app.manifest" @libs user32.lib gdi32.lib advapi32.lib
  if($LASTEXITCODE -ne 0){throw 'Laboratory probe compilation failed.'}
  # Help is intentionally the only probe mode executed by the build.
  & "$base\dist\lab\RETSAR-seat-probe.exe" --help
  if($LASTEXITCODE -ne 0){throw 'The inert laboratory probe help check failed.'}
 }
 if($ChildSessionLab){
  New-Item -ItemType Directory -Force -Path "$base\dist\lab" | Out-Null
  foreach($probe in @(@{source='child_session_probe';name='child-session-probe'},@{source='child_session_toggle_probe';name='child-session-toggle'},@{source='child_session_client';name='child-session-client'},@{source='child_session_input_probe';name='child-session-input-probe'},@{source='child_session_task_probe';name='child-session-task-probe'},@{source='child_session_continuity_probe';name='child-session-continuity-probe'})){
   $probeResource=@();if($probe.source -eq 'child_session_client'){$probeResource=@("$base\build\RETSAR-brand.res")}
   $probeSubsystem=if($probe.source -eq 'child_session_continuity_probe'){'WINDOWS'}else{'CONSOLE'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\src\lab\$($probe.source).cpp" @probeResource "/Fe:$base\dist\lab\RETSAR-$($probe.name).exe" /link "/SUBSYSTEM:$probeSubsystem" /MANIFEST:EMBED "/MANIFESTINPUT:$base\src\app.manifest" @libs wtsapi32.lib ole32.lib oleaut32.lib uuid.lib user32.lib gdi32.lib advapi32.lib taskschd.lib bcrypt.lib shell32.lib
   if($LASTEXITCODE -ne 0){throw 'Child-session laboratory diagnostic compilation failed.'}
   # Help only: never query or change session state as part of a build.
   & "$base\dist\lab\RETSAR-$($probe.name).exe" --help | Out-Host
   if($LASTEXITCODE -ne 0){throw 'Inert child-session help check failed.'}
  }
 }
 if($Test -or $ChildSessionLab){
  foreach($contract in @('child_session_status','child_session_toggle','child_session_client_gate','child_session_input_contract','child_session_client_mode','child_session_client_diagnostics','child_session_viewer','child_session_navigation','child_session_viewport','child_session_resolution','child_session_presentation','child_session_continuity')){
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\${contract}_tests.cpp" "/Fe:$base\build\RETSAR-${contract}-tests.exe" /link /SUBSYSTEM:CONSOLE /MANIFEST:EMBED "/MANIFESTINPUT:$base\src\app.manifest" @libs wtsapi32.lib ole32.lib oleaut32.lib uuid.lib user32.lib gdi32.lib advapi32.lib taskschd.lib bcrypt.lib shell32.lib
   if($LASTEXITCODE -ne 0){throw "Child-session pure test compilation failed: $contract"}
   & "$base\build\RETSAR-${contract}-tests.exe"
   if($LASTEXITCODE -ne 0){throw "Child-session pure tests failed: $contract"}
  }
 }
 if($RdsLab){
  New-Item -ItemType Directory -Force -Path "$base\dist\lab" | Out-Null
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT /LD @inc "$base\src\rds\native_rds_bridge.cpp" "$base\src\rds\lab_control_channel.cpp" "$base\src\rds\lab_control_worker.cpp" "/Fe:$base\dist\lab\RETSAR-RdsBridge.dll" /link "/DEF:$base\src\rds\native_rds_bridge.def" @libs ole32.lib advapi32.lib
  if($LASTEXITCODE -ne 0){throw 'The optional RDS laboratory bridge compilation failed.'}
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\src\rds\lab_control_client.cpp" "$base\src\rds\lab_control_channel.cpp" "/Fe:$base\dist\lab\RETSAR-rds-control.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib advapi32.lib
  if($LASTEXITCODE -ne 0){throw 'The owned-guest RDS controller compilation failed.'}
  & "$base\dist\lab\RETSAR-rds-control.exe" --help
  if($LASTEXITCODE -ne 0){throw 'Inert controller help check failed.'}
  if($Test -or $RdsTests){
   foreach($contract in @('license_transport','remote_display_contract','lab_control_channel')){
    & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\${contract}_tests.cpp" "$base\src\rds\${contract}.cpp" "/Fe:$base\build\RETSAR-${contract}-tests.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib advapi32.lib
    if($LASTEXITCODE -ne 0){throw "Contract test compilation failed: $contract"}
    & "$base\build\RETSAR-${contract}-tests.exe"
    if($LASTEXITCODE -ne 0){throw "Inert contract tests failed: $contract"}
   }
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /DRETSAR_WORKER_TEST_DLL /O2 /MT /LD @inc "$base\tests\lab_control_worker_tests.cpp" "$base\src\rds\lab_control_worker.cpp" "/Fe:$base\build\RETSAR-worker-fixture.dll" /link @libs ole32.lib
   if($LASTEXITCODE -ne 0){throw 'The MOCK worker fixture compilation failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\lab_control_worker_tests.cpp" "/Fe:$base\build\RETSAR-worker-tests.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib
   if($LASTEXITCODE -ne 0){throw 'The MOCK worker harness compilation failed.'}
   & "$base\build\RETSAR-worker-tests.exe" "$base\build\RETSAR-worker-fixture.dll"
   if($LASTEXITCODE -ne 0){throw 'The MOCK worker tests failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\rds_bridge_tests.cpp" "/Fe:$base\build\RETSAR-rds-bridge-tests.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib
   if($LASTEXITCODE -ne 0){throw 'The in-process MOCK RDS harness compilation failed.'}
   & "$base\build\RETSAR-rds-bridge-tests.exe" "$base\dist\lab\RETSAR-RdsBridge.dll"
   if($LASTEXITCODE -ne 0){throw 'The in-process MOCK RDS contract tests failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\src\lab\rds_bridge_harness.cpp" "$base\src\lifecycle.cpp" "$base\src\journal.cpp" "/Fe:$base\build\RETSAR-rds-bridge-harness.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib user32.lib bcrypt.lib advapi32.lib
   if($LASTEXITCODE -ne 0){throw 'RDS bridge harness compilation failed.'}
   & "$base\build\RETSAR-rds-bridge-harness.exe" "$base\dist\lab\RETSAR-RdsBridge.dll"
   if($LASTEXITCODE -ne 0){throw 'RDS bridge harness (real bridge binary) checks failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\bridge_ownership_tests.cpp" "/Fe:$base\build\RETSAR-bridge-ownership-tests.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib advapi32.lib
   if($LASTEXITCODE -ne 0){throw 'Bridge ownership mapping test compilation failed.'}
   & "$base\build\RETSAR-bridge-ownership-tests.exe"
   if($LASTEXITCODE -ne 0){throw 'Bridge ownership mapping tests failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\windows_bridge_executor_tests.cpp" "/Fe:$base\build\RETSAR-windows-bridge-executor-tests.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib advapi32.lib
   if($LASTEXITCODE -ne 0){throw 'Windows bridge executor test compilation failed.'}
   & "$base\build\RETSAR-windows-bridge-executor-tests.exe"
   if($LASTEXITCODE -ne 0){throw 'Windows bridge executor tests failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\lab_bridge_seat_port_tests.cpp" "/Fe:$base\build\RETSAR-lab-bridge-port-tests.exe" /link /SUBSYSTEM:CONSOLE @libs ole32.lib advapi32.lib
   if($LASTEXITCODE -ne 0){throw 'Lab bridge seat port test compilation failed.'}
   & "$base\build\RETSAR-lab-bridge-port-tests.exe"
   if($LASTEXITCODE -ne 0){throw 'Lab bridge seat port tests failed.'}
   & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\windows_bridge_lifecycle_tests.cpp" "$base\src\lifecycle.cpp" "$base\src\journal.cpp" "/Fe:$base\build\RETSAR-windows-bridge-lifecycle-tests.exe" /link /SUBSYSTEM:CONSOLE @libs user32.lib bcrypt.lib
   if($LASTEXITCODE -ne 0){throw 'Windows bridge lifecycle integration test compilation failed.'}
   & "$base\build\RETSAR-windows-bridge-lifecycle-tests.exe"
   if($LASTEXITCODE -ne 0){throw 'Windows bridge lifecycle integration tests failed.'}
  }
 }
 if($Test){
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\probe_args_tests.cpp" "/Fe:$base\build\RETSAR-probe-args-tests.exe" /link /SUBSYSTEM:CONSOLE @libs
  if($LASTEXITCODE -ne 0){throw 'Laboratory argument test compilation failed.'}
  & "$base\build\RETSAR-probe-args-tests.exe"
  if($LASTEXITCODE -ne 0){throw 'Laboratory argument tests failed.'}
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\main.cpp" "$base\src\windows_inventory.cpp" "/Fe:$base\build\RETSAR-tests.exe" /link /SUBSYSTEM:CONSOLE @libs user32.lib wtsapi32.lib
  if($LASTEXITCODE -ne 0){throw 'Model test compilation failed.'}
  & "$base\build\RETSAR-tests.exe"
  if($LASTEXITCODE -ne 0){throw 'Model tests failed.'}
  $fixtureJson=& "$base\build\RETSAR-tests.exe" --json-fixture
  if($LASTEXITCODE -ne 0){throw 'The JSON test fixture could not be generated.'}
  $fixture=$fixtureJson | ConvertFrom-Json
  if($fixture.schema -ne 'retsar.test-fixture.v1' -or !$fixture.testOnly -or $fixture.capabilities.independentInput -ne 'NOT_IMPLEMENTED'){throw 'Independent JSON validation failed.'}
  [System.IO.File]::WriteAllText("$base\build\json-fixture.json",$fixtureJson,[System.Text.UTF8Encoding]::new($false))
  Write-Output 'PASS JSON parsed independently by PowerShell ConvertFrom-Json (test fixture; no inventory).'
  & "$vc\bin\Hostx64\x64\cl.exe" /nologo /std:c++17 /EHsc /W4 /WX /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /O2 /MT @inc "$base\tests\lifecycle_tests.cpp" "$base\src\lifecycle.cpp" "$base\src\journal.cpp" "/Fe:$base\build\RETSAR-lifecycle-tests.exe" /link /SUBSYSTEM:CONSOLE @libs user32.lib bcrypt.lib
  if($LASTEXITCODE -ne 0){throw 'Lifecycle test compilation failed.'}
  & "$base\build\RETSAR-lifecycle-tests.exe" $testOutputDirectory
  if($LASTEXITCODE -ne 0){throw 'Lifecycle tests failed.'}
  & "$base\tests\cli_tests.ps1" -TestOutputDirectory $testOutputDirectory
 }
} finally {Pop-Location;$env:PATH=$compilerPathBefore}
