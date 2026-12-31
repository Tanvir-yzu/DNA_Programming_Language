# Exercise dependency selection without modifying the machine or downloading tools.
$ErrorActionPreference = 'Stop'
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("DNA-check-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $scratch | Out-Null
. "$PSScriptRoot\dependencies.ps1" -OutputDir $scratch
$real = Get-DnaTools
Initialize-DnaTools
$vswhere = Join-Path $scratch 'absent.exe'
$installs = [Collections.Generic.List[string]]::new()
function Get-DnaTools { return $script:detected }
function Install-DnaPackage($Id, $Options) {
    $installs.Add($Id)
    switch ($Id) {
        'Python.Python.3.13' { $detected.Python = $real.Python }
        'LLVM.LLVM' { $detected.LLVM = $real.LLVM }
        'Microsoft.VisualStudio.2022.BuildTools' {
            if ($Options[1] -notmatch 'Workload.VCTools') { throw 'Missing VC workload' }
            $detected.MSVC = $real.MSVC
            $detected.SDK = $real.SDK
        }
        'Microsoft.WindowsSDK.10.0.26100' { $detected.SDK = $real.SDK }
        default { throw "Unexpected dependency $Id" }
    }
}
$detected = @{Python=$null;LLVM=$null;MSVC=$null;SDK=$null}
$blocked = $false
try { Initialize-DnaTools } catch { $blocked = $_.Exception.Message -like 'Python missing*' }
if (!$blocked -or $installs.Count) { throw 'Check-only mode did not block missing tools' }
$InstallMissing = $true
Initialize-DnaTools
if (($installs -join ',') -ne 'Python.Python.3.13,LLVM.LLVM,Microsoft.VisualStudio.2022.BuildTools') {
    throw 'Incorrect install order or redundant SDK installation'
}
$installs.Clear()
$detected.SDK = $null
Initialize-DnaTools
Initialize-DnaTools
if (($installs -join ',') -ne 'Microsoft.WindowsSDK.10.0.26100') { throw 'Expected just the SDK' }
Write-Host 'Dependency selection checks passed'
