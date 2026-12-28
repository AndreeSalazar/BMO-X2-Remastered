# Orquesta la vista virtual y la de Explorer. No autoriza mover fuentes.
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$script=Join-Path $PSScriptRoot 'gestionar.py'
$a=& python -B $script --json --personalizar | ConvertFrom-Json
if($LASTEXITCODE -ne 0 -or $a.estado -ne 'vista_virtual' -or $a.escritura_proyecto -ne $false) {
    throw 'SUPER GRAFO no ha acreditado la jerarquia; no se actualiza Explorer'
}
$p=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'perfiles\vista-bmo.json') -Raw | ConvertFrom-Json
$names=@($a.grupos | ForEach-Object {$_.grupo})
foreach($g in $p.grupos){
    if($g.nombre -notin $names){throw "Grupo no acreditado: $($g.nombre)"}
}
$r=& (Join-Path $PSScriptRoot 'explorer.ps1') | ConvertFrom-Json
if($LASTEXITCODE -ne 0 -or $r.source_files_moved -ne 0 -or $r.verified -lt $p.grupos.Count){
    throw 'No se verificaron los accesos'
}
$path=Join-Path $r.folder 'estado-grafo.json'
$real=(Resolve-Path -LiteralPath $r.folder).Path
$want=Join-Path $PSScriptRoot 'EXPLORER'
if($real -ne $want -or ((Get-Item -LiteralPath $real).Attributes -band [IO.FileAttributes]::ReparsePoint)){
    throw 'Destino de inventario no local'
}
$record=[ordered]@{schema=1;revision=$a.revision;perfil_sha256=$a.perfil_sha256;git_total=$a.git_total;indexados=$a.indexados;
    grupos=$a.grupos.Count;accesos=$r.verified;source_files_moved=0;personalizacion=$a.personalizacion}
$text=($record|ConvertTo-Json -Depth 3)+"`n"
if(Test-Path -LiteralPath $path){
    $info=Get-Item -LiteralPath $path
    if($info.PSIsContainer -or ($info.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Recibo no regular'}
    $previous=Get-Content -LiteralPath $path -Raw
    $old=$previous|ConvertFrom-Json
    if($old.schema -ne 1 -or $old.source_files_moved -ne 0){throw 'Recibo no reconocido; conservado'}
    if(($old | ConvertTo-Json -Depth 3 -Compress) -ne ($record | ConvertTo-Json -Depth 3 -Compress)){
        [IO.File]::WriteAllText($path,$text,[Text.UTF8Encoding]::new($false))
    }
}else{[IO.File]::WriteAllText($path,$text,[Text.UTF8Encoding]::new($false))}
[pscustomobject]@{estado='sincronizado';revision=$a.revision;git=$a.git_total;indexados=$a.indexados;grupos=$r.groups;accesos=$r.verified;creados=$r.created;reconectados=$r.reconnected;fuentes_movidas=0;personalizacion=$a.personalizacion}|ConvertTo-Json
exit 0
