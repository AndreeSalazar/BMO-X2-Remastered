param(
    [ValidateSet('Escritorio','Doom','Comprobar')]
    [string]$Perfil = 'Escritorio'
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    switch ($Perfil) {
        'Escritorio' { python -B -m tools apps_bench --primary --show }
        'Doom' { python -B -m tools doom_usb_live --show --clock --hud --compositor --listen }
        'Comprobar' {
            python -B -m tools apps_bench --primary
            if ($LASTEXITCODE -ne 0) { throw 'Fallo Arranque_Principal' }
            python -B -m tools doom_usb_live --clock --audio
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "Fallo en $Perfil ($LASTEXITCODE)" }
} finally {
    Pop-Location
}
