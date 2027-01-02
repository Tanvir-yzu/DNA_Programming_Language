$ErrorActionPreference="Stop"
$root=(Get-Location).Path
$stage=Join-Path $env:TEMP ("dna-vscode-"+[guid]::NewGuid())
$env:DNA_EDITOR_TEST=$stage
New-Item -Type Directory -Path "$stage\fixture","$stage\data\User","$stage\extensions" | Out-Null
foreach($folder in "native","bootstrap","dna"){Copy-Item $folder $stage -Recurse}
Copy-Item examples/lab/dna.bindings.json "$stage\fixture"
Copy-Item examples/modules "$stage\fixture\modules" -Recurse
Copy-Item examples/dense.dna "$stage\fixture\ok.dna"
[IO.File]::WriteAllText("$stage\fixture\main.dna","import python.arrays as np`n`ndef main() -> int:`n    print(np.neg(missing))`n    return 0`n")
& "$stage\native\build-native.cmd"
$tools=Get-ChildItem "$env:USERPROFILE\.vscode\extensions" -Directory -Filter 'ms-vscode.cpptools-?.*' | Select-Object -First 1
if($tools){Copy-Item $tools.FullName "$stage\extensions" -Recurse}
$settings=@{"dna.executable"="$stage\bin\dna.exe";"telemetry.telemetryLevel"="off";"update.mode"="none";"extensions.autoUpdate"=$false}
[IO.File]::WriteAllText("$stage\data\User\settings.json",($settings | ConvertTo-Json))
$code=Join-Path (Split-Path (Split-Path (Get-Command code.cmd).Source)) "Code.exe"
$arguments=@("--user-data-dir=`"$stage\data`"","--extensions-dir=`"$stage\extensions`"","--extensionDevelopmentPath=`"$root\vscode-dna`"","--extensionTestsPath=`"$root\tests\editor.cjs`"","--skip-welcome","--skip-release-notes")
$env:ELECTRON_RUN_AS_NODE=$null
$proc=Start-Process $code -WindowStyle Hidden -ArgumentList $arguments -PassThru
Write-Output $stage
if (!$proc.WaitForExit(90000)){throw "Editor test timeout in $stage"}
Get-Content "$stage\editor.log"
if($proc.ExitCode -ne 0){throw "VS Code tests failed"}
