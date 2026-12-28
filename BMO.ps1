# Entrada unica a las herramientas HOST del laboratorio; no instala.
$ErrorActionPreference = 'Stop'
if ($args.Count -gt 0 -and $args[0] -eq 'gestion') {
    $rest = @($args | Select-Object -Skip 1)
    if ($rest.Count -gt 0 -and $rest[0] -eq '--qemu-ring0') {
        $options = @($rest | Select-Object -Skip 1)
        & python -B (Join-Path $PSScriptRoot 'LABORATORIO\GESTION\ring0_qemu.py') @options
        exit $LASTEXITCODE
    }
    if ($rest.Count -gt 0 -and $rest[0] -eq '--carriles') {
        $options = @($rest | Select-Object -Skip 1)
        & python -B (Join-Path $PSScriptRoot 'LABORATORIO\GESTION\carriles.py') @options
        exit $LASTEXITCODE
    }
    if ($rest.Count -gt 0 -and $rest[0] -eq '--explorer') {
        if ($rest.Count -ne 1) { throw 'gestion --explorer no admite otros argumentos' }
        & (Join-Path $PSScriptRoot 'LABORATORIO\GESTION\sincronizar-explorer.ps1')
        exit $LASTEXITCODE
    }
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
