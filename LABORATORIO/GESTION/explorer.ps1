# Vista Explorer de BMO: carpetas reales y accesos .lnk, no enlaces de sistema.
[CmdletBinding()]
param([switch]$PlanOnly)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$gestion = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$out = Join-Path $gestion 'EXPLORER'
$profilePath = Join-Path $gestion 'perfiles\vista-bmo.json'
$p = Get-Content -LiteralPath $profilePath -Raw | ConvertFrom-Json
if ($p.grupos.Count -lt 1 -or $p.grupos.Count -gt 32) { throw 'Perfil fuera de alcance' }

function Assert-Local([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    if ($full -ne $root -and -not $full.StartsWith($root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) {
        throw "Ruta fuera de BMO: $full"
    }
    # Ningun punto de reanalisis, incluso en ancestros existentes.
    $cursor = $root
    $rel = $full.Substring($root.Length).TrimStart('\')
    if ($rel) {
        foreach ($seg in $rel.Split('\')) {
            $cursor = Join-Path $cursor $seg
            if (Test-Path -LiteralPath $cursor) {
                $item = Get-Item -LiteralPath $cursor -Force
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Enlace no admitido: $cursor" }
                if ($cursor -ne $full -and -not $item.PSIsContainer) { throw "Ancestro no es carpeta: $cursor" }
            }
        }
    }
    return $full
}
function Safe-Name([string]$Name) {
    $s = ($Name -replace '\s*/\s*',' - ').Trim()
    if (-not $s -or $s.Length -gt 85 -or $s -match '[<>:"/\\|?*\x00-\x1F]' -or $s.EndsWith('.') -or $s -in @('.','..')) {
        throw "Nombre invalido: $Name"
    }
    return $s
}

$null = Assert-Local $out
$groups = [ordered]@{}
$paths = @{}
foreach($g in $p.grupos) {
    if ($g.nombre -notmatch '^(?<id>\d{2}(?:\.\d{2})*) (?<label>.+)$') { throw "Numero de jerarquia invalido: $($g.nombre)" }
    $id = $Matches.id
    $label = Safe-Name $Matches.label
    $pref = [string]$g.prefijo
    if ($pref -match '(^|/)\.\.(/|$)|[:\\]' -or $pref.StartsWith('/')) { throw "Prefijo invalido: $pref" }
    $target = Assert-Local (Join-Path $root $pref.Replace('/','\'))
    if (-not (Test-Path -LiteralPath $target -PathType Container)) { throw "Carpeta ausente: $pref" }
    if ($groups.Contains($id)) {
        if ($groups[$id].label -ne $label) { throw "ID duplicado con nombres diferentes: $id" }
        $groups[$id].targets.Add($target)
    } else {
        $list = [Collections.Generic.List[string]]::new()
        $list.Add($target)
        $groups[$id] = [pscustomobject]@{label=$label; targets=$list}
    }
}

$plan = [Collections.Generic.List[object]]::new()
$seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
function Add-Link([string]$Link,[string]$Target) {
    $link=Assert-Local $Link
    $target=Assert-Local $Target
    if (-not (Test-Path -LiteralPath $target)) { throw "Destino inexistente: $target" }
    if (-not $seen.Add($link)) { throw "Colision de acceso: $link" }
    $plan.Add([pscustomobject]@{link=$link;target=$target})
}
foreach ($id in ($groups.Keys | Sort-Object)) {
    $parts = $id.Split('.')
    $parent = if ($parts.Length -gt 1) { $parts[0..($parts.Length-2)] -join '.' } else { '' }
    $base = if ($parent) {
        if (-not $paths.ContainsKey($parent)) { throw "Falta padre jerarquico: $parent" }
        $paths[$parent]
    } else { $out }
    $folder = Assert-Local (Join-Path $base (Safe-Name ($parts[-1]+' '+$groups[$id].label)))
    $paths[$id]=$folder
    foreach($target in $groups[$id].targets) {
        $leaf=Safe-Name (Split-Path -Leaf $target)
        Add-Link (Join-Path $folder ('Abrir '+$leaf+'.lnk')) $target
    }
}
# Entradas explicitas que el indice de fuentes puede omitir por estar ignoradas.
Add-Link (Join-Path $out '00 README BMO.lnk') (Join-Path $root 'README.md')
Add-Link (Join-Path $paths['01'] 'ARRANQUE PRINCIPAL - pendiente METAL.lnk') (Join-Path $root 'OFICIAL\ARRANQUE_PRINCIPAL.md')
Add-Link (Join-Path $paths['02.00'] 'Candidatos - documentos.lnk') (Join-Path $root 'LABORATORIO\QEMU\CANDIDATOS')
Add-Link (Join-Path $paths['02.00'] 'Recursos externos - third_party.lnk') (Join-Path $root 'LABORATORIO\QEMU\third_party')
foreach($extra in @(
    @{folder='01';name='Fuentes METAL - archivo ZIP.lnk';target='OFICIAL\FUENTES-METAL.zip'},
    @{folder='02.00';name='Build - generado, no fuentes.lnk';target='LABORATORIO\QEMU\build'},
    @{folder='02.00';name='Fuentes del taller - archivo ZIP.lnk';target='LABORATORIO\QEMU\FUENTES-TALLER.zip'}
)) {
    $target=Assert-Local (Join-Path $root $extra.target)
    if(Test-Path -LiteralPath $target){ Add-Link (Join-Path $paths[$extra.folder] $extra.name) $target }
}
# La entrada raiz apunta al arbol, sin crear una copia de las fuentes.
$entry=Assert-Local (Join-Path $root 'BMO - EXPLORER.lnk')
if(-not $seen.Add($entry)){throw "Colision de entrada raiz"}
$plan.Add([pscustomobject]@{link=$entry;target=$out})
if ($PlanOnly) {
    $plan | ConvertTo-Json -Depth 3
    exit 0
}
if (-not $IsWindows -and $PSVersionTable.PSEdition -eq 'Core') { throw 'Windows requerido para .lnk' }

# A previously generated shortcut can be reconnected only if its exact
# old destination still matches the owned inventory and no args were added.
$oldLinks=@{}
$manifest=Assert-Local (Join-Path $out 'inventario.json')
if(Test-Path -LiteralPath $manifest){
    $old=Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
    if($old.schema -ne 1 -or $old.mode -ne 'shortcuts' -or $old.source_files_moved -ne 0){throw 'Inventario no reconocido'}
    foreach($row in $old.links){
        $link=Assert-Local (Join-Path $root $row.link.Replace('/','\'))
        $target=Assert-Local (Join-Path $root $row.target.Replace('/','\'))
        if($link -ne $entry -and -not $link.StartsWith($out+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Acceso fuera de gestion'}
        if($oldLinks.ContainsKey($link)){throw 'Inventario duplicado'}
        $oldLinks[$link]=$target
    }
}
$rebind=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
$shell=New-Object -ComObject WScript.Shell
function Assert-Shortcut($row) {
    if (Test-Path -LiteralPath $row.link) {
        if (-not (Test-Path -LiteralPath $row.link -PathType Leaf)) { throw "Colision de carpeta: $($row.link)" }
        $null=Assert-Local $row.link
        $shortcut=$shell.CreateShortcut($row.link)
        if($shortcut.Arguments){throw "Acceso modificado; conservado: $($row.link)"}
        if($shortcut.TargetPath -eq $row.target){return $true}
        if($oldLinks.ContainsKey($row.link) -and $shortcut.TargetPath -eq $oldLinks[$row.link]){
            $null=$rebind.Add($row.link)
            return $false
        }
        throw "Acceso existente distinto; conservado: $($row.link)"
    }
    return $false
}
foreach ($row in $plan) { $null=Assert-Shortcut $row }
$created=0; $same=0; $reconnected=0
foreach ($row in $plan) {
    if (Assert-Shortcut $row) { $same++; continue }
    $parent=Assert-Local (Split-Path -Parent $row.link)
    [IO.Directory]::CreateDirectory($parent) | Out-Null
    $null=Assert-Local $parent
    if ((Test-Path -LiteralPath $row.link) -and -not $rebind.Contains($row.link)) { throw "Colision al generar: $($row.link)" }
    $shortcut=$shell.CreateShortcut($row.link)
    $shortcut.TargetPath=$row.target
    $shortcut.Arguments=''
    $shortcut.WorkingDirectory=if(Test-Path -LiteralPath $row.target -PathType Container){$row.target}else{Split-Path -Parent $row.target}
    $shortcut.Description='BMO - vista Explorer; el archivo real conserva su ruta.'
    $shortcut.Save()
    if(-not (Assert-Shortcut $row)){throw "No se pudo verificar $($row.link)"}
    if($rebind.Contains($row.link)){$reconnected++}else{$created++}
}
$manifest=Assert-Local (Join-Path $out 'inventario.json')
$relative=@($plan | ForEach-Object {
    [ordered]@{link=$_.link.Substring($root.Length+1).Replace('\','/');target=$_.target.Substring($root.Length+1).Replace('\','/')}
})
$record=[ordered]@{schema=1;mode='shortcuts';source_files_moved=0;groups=$groups.Count;links=$relative}
$text=($record | ConvertTo-Json -Depth 5)+"`n"
if (-not (Test-Path -LiteralPath $manifest)) {
    [IO.File]::WriteAllText($manifest,$text,[Text.UTF8Encoding]::new($false))
} else {
    $old=Get-Content -LiteralPath $manifest -Raw
    if ((($old | ConvertFrom-Json) | ConvertTo-Json -Depth 5 -Compress) -ne ($record | ConvertTo-Json -Depth 5 -Compress)) {
        $stale=@($oldLinks.Keys|Where-Object {-not $seen.Contains($_)})
        $preserved=0
        foreach($link in $stale) {
            $null=Assert-Local $link
            if(-not $link.StartsWith($out+'\',[StringComparison]::OrdinalIgnoreCase) -or
               [IO.Path]::GetExtension($link) -ne '.lnk'){throw 'Acceso obsoleto fuera de vista'}
            if(-not (Test-Path -LiteralPath $link)){continue}
            if(-not (Test-Path -LiteralPath $link -PathType Leaf)){$preserved++;continue}
            $shortcut=$shell.CreateShortcut($link)
            if($shortcut.Arguments -or $shortcut.TargetPath -ne $oldLinks[$link] -or
               $shortcut.Description -ne 'BMO - vista Explorer; el archivo real conserva su ruta.'){$preserved++;continue}
            # Only the exact previous generated shortcut, never its target.
            Remove-Item -LiteralPath $link
            $parent=Split-Path -Parent $link
            while($parent.StartsWith($out+'\',[StringComparison]::OrdinalIgnoreCase)) {
                $null=Assert-Local $parent
                if(@(Get-ChildItem -LiteralPath $parent -Force).Count){break}
                [IO.Directory]::Delete($parent,$false)
                $parent=Split-Path -Parent $parent
            }
        }
        if($preserved){Write-Warning 'Accesos personales conservados; revisar inventario anterior.'}
        else{[IO.File]::WriteAllText($manifest,$text,[Text.UTF8Encoding]::new($false))}
    }
}
[pscustomobject]@{mode='shortcuts';groups=$groups.Count;created=$created;reconnected=$reconnected;unchanged=$same;verified=$plan.Count;source_files_moved=0;folder=$out} | ConvertTo-Json
exit 0
