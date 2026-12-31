# Windows PowerShell 5.1. Dependency changes require explicit installer opt-in.
[CmdletBinding()]
param([switch]$InstallMissing, [Parameter(Mandatory)][string]$OutputDir)
$ErrorActionPreference = 'Stop'
$programs = [Environment]::GetFolderPath('ProgramFilesX86')
$vswhere = Join-Path $programs 'Microsoft Visual Studio\Installer\vswhere.exe'

function Find-DnaTool($Name, $Candidates) {
    $commands = Get-Command "$Name.exe" -CommandType Application -All -ErrorAction SilentlyContinue
    $paths = @($commands | ForEach-Object { $_.Source }) + $Candidates
    foreach ($file in $paths) {
        if (!$file -or $file -match '\\Microsoft\\WindowsApps\\' -or !(Test-Path -LiteralPath $file -PathType Leaf)) { continue }
        if ($Name -eq 'python') {
            $info = & $file -I -B -c 'import sys; print(sys.version_info >= (3,10) and sys.maxsize > 2**32)'
            if ($LASTEXITCODE -eq 0 -and $info -eq 'True') { return $file }
        } else {
            $info = (& $file --version) -join ' '
            if ($LASTEXITCODE -eq 0 -and $info -match 'Target: x86_64-.*windows-msvc' -and
                $info -match 'clang version (\d+)' -and [int]$Matches[1] -ge 17) { return $file }
        }
    }
}

function Get-DnaTools {
    $registered = foreach ($key in Get-Item 'HKCU:\Software\Python\PythonCore\*\InstallPath','HKLM:\Software\Python\PythonCore\*\InstallPath' -ErrorAction SilentlyContinue) {
        $key.GetValue('ExecutablePath')
    }
    $python = Find-DnaTool python (@($registered) + @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe","$env:ProgramFiles\Python313\python.exe"))
    $clang = Find-DnaTool clang @("$env:ProgramFiles\LLVM\bin\clang.exe")
    $vc = $null
    if (Test-Path -LiteralPath $vswhere) {
        $vc = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    }
    $kits = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows Kits\Installed Roots' -ErrorAction SilentlyContinue).KitsRoot10
    $sdk = $null
    if ($kits) {
        foreach ($dir in Get-ChildItem -Directory -Path "$kits\Lib\10.*" -ErrorAction SilentlyContinue) {
            $v = $dir.Name
            if ((Test-Path "$kits\Include\$v\um\Windows.h") -and (Test-Path "$kits\Include\$v\ucrt\stdio.h") -and
                (Test-Path "$dir\um\x64\kernel32.lib") -and (Test-Path "$dir\ucrt\x64\ucrt.lib")) { $sdk = $v }
        }
    }
    return [ordered]@{Python=$python; LLVM=$clang; MSVC=$vc; SDK=$sdk}
}

function Install-DnaPackage($Id, $Options) {
    $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$winget) { throw 'Install or update App Installer (WinGet) from Microsoft Store, then retry.' }
    Write-Host "Installing $Id. Approve any Windows elevation prompt."
    & $winget.Source install --exact --id $Id --source winget --silent --disable-interactivity --accept-source-agreements --accept-package-agreements @Options
    if ($LASTEXITCODE -ne 0) { throw "WinGet failed for $Id (exit $LASTEXITCODE). Check the network, UAC and pending restarts." }
}

function Install-DnaTool($Name) {
    switch ($Name) {
        Python { Install-DnaPackage 'Python.Python.3.13' @('--scope','user') }
        LLVM { Install-DnaPackage 'LLVM.LLVM' @('--architecture','x64') }
        MSVC {
            $target = $null
            if (Test-Path $vswhere) {
                $target = & $vswhere -latest -products Microsoft.VisualStudio.Product.BuildTools -version '[17.0,18.0)' -property installationPath
            }
            $workload = '--add Microsoft.VisualStudio.Workload.VCTools --includeRecommended --norestart'
            if ($target) {
                $setup = Join-Path $programs 'Microsoft Visual Studio\Installer\setup.exe'
                $p = Start-Process -FilePath $setup -WindowStyle Hidden -Wait -PassThru -WorkingDirectory $OutputDir -ArgumentList "modify --installPath ""$target"" --passive $workload"
                if ($p.ExitCode -ne 0) { throw "Visual Studio Installer returned $($p.ExitCode). Restart if required, then retry." }
            } else {
                Install-DnaPackage 'Microsoft.VisualStudio.2022.BuildTools' @('--override',"--quiet --wait $workload")
            }
        }
        SDK { Install-DnaPackage 'Microsoft.WindowsSDK.10.0.26100' @() }
    }
}

function Initialize-DnaTools {
    $tools = Get-DnaTools
    foreach ($name in @('Python','LLVM','MSVC','SDK')) {
        if (!$tools[$name] -and $InstallMissing) {
            Install-DnaTool $name
            # The C++ workload may supply the SDK as well.
            $tools = Get-DnaTools
        }
        if (!$tools[$name]) { throw "$name missing or incompatible. Enable automatic installation or install it manually." }
        Write-Host "$name found: $($tools[$name])"
    }
    $probe = Join-Path $OutputDir 'probe.c'
    $exe = Join-Path $OutputDir 'probe.exe'
    Set-Content -LiteralPath $probe -Encoding ASCII -Value "#include <windows.h>","int main(void){return 0;}"
    & $tools.LLVM $probe -o $exe
    if ($LASTEXITCODE -ne 0) { throw 'Clang could not link an x64 program. Repair MSVC and the Windows SDK, then retry.' }
    $config = @('[DNA]', "Python=$(Split-Path $tools.Python)", "LLVM=$(Split-Path $tools.LLVM)")
    Set-Content -LiteralPath (Join-Path $OutputDir 'toolchain.ini') -Value $config -Encoding Unicode
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        Initialize-DnaTools
    } catch {
        $text = $_.Exception.Message + " See https://github.com/Tanvir-yzu/DNA_Programming_Language/blob/main/SETUP.md"
        Set-Content -LiteralPath (Join-Path $OutputDir 'failure.txt') -Value $text -Encoding UTF8
        Write-Host $text
        exit 1
    }
}
