# Entrada unica a las herramientas HOST del laboratorio; no instala.
$ErrorActionPreference = 'Stop'
if ($args.Count -gt 0 -and $args[0] -eq 'gestion') {
    $rest = @($args | Select-Object -Skip 1)
    & python -B (Join-Path $PSScriptRoot 'LABORATORIO\GESTION\gestionar.py') @rest
    exit $LASTEXITCODE
}
Push-Location -LiteralPath (Join-Path $PSScriptRoot 'LABORATORIO\QEMU')
try {
    & python -B -m tools @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
