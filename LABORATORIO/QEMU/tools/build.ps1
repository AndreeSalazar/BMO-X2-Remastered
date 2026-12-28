# Ejecuta HOST con las herramientas del anfitrion.
param([string]$Python = $env:BMO_PYTHON)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$nasmCandidates = @(@(
    $env:NASM,
    (Get-Command nasm -ErrorAction SilentlyContinue).Source,
    (Join-Path $env:ProgramFiles 'NASM\nasm.exe')
) | Where-Object { $_ -and (Test-Path $_) })

if ($nasmCandidates.Count -eq 0) {
    throw 'NASM no encontrado. Instalar NASM 3.02 o definir NASM.'
}
$nasm = $nasmCandidates[0]
if (-not $Python) {
    $Python = (Get-Command python -ErrorAction Stop).Source
}

Push-Location $root
try {
    cargo run --locked --manifest-path tools/host/Cargo.toml -- $nasm $Python
    if ($LASTEXITCODE -ne 0) { throw 'Fallo HOST.' }
}
finally {
    Pop-Location
}
