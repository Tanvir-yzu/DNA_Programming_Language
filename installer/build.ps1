param([string]$Compiler)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
if (!$Compiler) {
    $Compiler = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (!$Compiler -and $env:GITHUB_ACTIONS -eq 'true') {
    $ProgressPreference = 'SilentlyContinue'
    $bootstrap = Join-Path $env:RUNNER_TEMP 'innosetup-6.7.1.exe'
    Invoke-WebRequest -UseBasicParsing 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_1/innosetup-6.7.1.exe' -OutFile $bootstrap
    if ((Get-FileHash $bootstrap).Hash -ne '4d11e8050b6185e0d49bd9e8cc661a7a59f44959a621d31d11033124c4e8a7b0') {
        throw 'Inno Setup compiler checksum mismatch'
    }
    $folder = Join-Path $env:RUNNER_TEMP 'Inno6'
    $process = Start-Process $bootstrap -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /DIR=""$folder""" -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode) { throw "Inno Setup installation failed: $($process.ExitCode)" }
    $Compiler = Join-Path $folder 'ISCC.exe'
}
if (!$Compiler) { throw 'Install Inno Setup 6 or supply -Compiler with the ISCC.exe location.' }
$version = (& "$root\bin\dna.exe" --version).Split(' ')[1]
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid DNA version' }
Push-Location "$root\vscode-dna"
try {
    & npx.cmd --yes @vscode/vsce@3.6.2 package --no-dependencies --allow-missing-repository --skip-license --out ..\bin\dna-language.vsix
    if ($LASTEXITCODE) { throw 'Could not package the VS Code extension' }
} finally { Pop-Location }
& $Compiler "/DDnaVersion=$version" "$PSScriptRoot\dna.iss"
if ($LASTEXITCODE) { throw 'Inno Setup failed' }
$files = foreach ($name in "DNA-$version-windows-x64.zip","DNA-Setup-$version-windows-x64.exe") {
    $hash = (Get-FileHash -LiteralPath "$root\dist\$name" -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $name"
}
[IO.File]::WriteAllText("$root\dist\SHA256SUMS.txt", ($files -join "`n") + "`n", [Text.Encoding]::ASCII)
