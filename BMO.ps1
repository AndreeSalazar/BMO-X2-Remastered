# Entrada unica a las herramientas HOST del laboratorio; no instala.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot 'LABORATORIO\QEMU')
try {
    & python -B -m tools @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
