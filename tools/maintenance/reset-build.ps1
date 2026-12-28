# Reset profundo de salidas regenerables; no borra fuentes ni evidencia.
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$build=(Resolve-Path (Join-Path $root 'build')).Path
$hostRoot=(Resolve-Path (Join-Path $build 'host')).Path
if($build -ne (Join-Path $root 'build') -or $hostRoot -ne (Join-Path $build 'host')){throw 'Unexpected workspace'}
$flag=[IO.FileAttributes]::ReparsePoint
foreach($p in @($root,$build,$hostRoot)){if((Get-Item -LiteralPath $p).Attributes -band $flag){throw 'Reparse root'}}
function Assert-Idle {
    if(Get-Process -Name 'qemu*','nasm','ld.lld','cargo','rustc','clang','clang-cl' -ErrorAction SilentlyContinue){throw 'Compilador o QEMU activo'}
}
function Assert-Path([string]$p){
    $absolute=(Resolve-Path -LiteralPath $p).Path
    if($absolute -ne $p -or !$absolute.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Ruta fuera del repo'}
    for($item=Get-Item -LiteralPath $absolute;$item.FullName -ne $root;){
        if($item.Attributes -band $flag){throw 'Reparse in path'}
        $item=if($item -is [IO.FileInfo]){$item.Directory}else{$item.Parent}
        if(!$item){throw 'Parent lost'}
    }
}
function Scan-Tree([string]$path){
    $files=[Collections.Generic.List[IO.FileInfo]]::new()
    $dirs=[Collections.Generic.List[IO.DirectoryInfo]]::new()
    $pending=[Collections.Generic.Stack[IO.DirectoryInfo]]::new()
    $pending.Push((Get-Item -LiteralPath $path))
    $valid=$true;$bytes=[int64]0
    while($pending.Count -and $valid){
        foreach($item in $pending.Pop().EnumerateFileSystemInfos()){
            if(($item.Attributes -band $flag) -or $item.Name -match 'backup|respaldo|rollback|preinstall'){
                $valid=$false;break
            }
            if($item -is [IO.DirectoryInfo]){$dirs.Add($item);$pending.Push($item)}
            elseif($item -is [IO.FileInfo]){$files.Add($item);$bytes+=$item.Length}
        }
    }
    [pscustomobject]@{Valid=$valid;Files=$files;Dirs=$dirs;Bytes=$bytes}
}
function Is-Cargo([string]$path){
    $marker=Join-Path $path 'CACHEDIR.TAG'
    return ((Test-Path -LiteralPath $marker -PathType Leaf) -and
        (Test-Path -LiteralPath (Join-Path $path '.rustc_info.json') -PathType Leaf) -and
        (Get-Content -LiteralPath $marker -TotalCount 1) -eq 'Signature: 8a477f597d28d172789f06886806bc55')
}
Assert-Idle
$tracked=@(git -C $root ls-files -- build tools/host/target ring3/target REDZ/target)
if($LASTEXITCODE -ne 0 -or $tracked.Count){throw 'Ruta generada versionada'}
$revision=git -C $root rev-parse HEAD
if($LASTEXITCODE -ne 0){throw 'Git HEAD unavailable'}
$refs=(git -C $root grep -I -o -i -E '[a-z0-9_-]+-[a-z0-9_]{8}' --) -join "`n"
if($LASTEXITCODE -gt 1){throw 'Git reference scan failed'}
$families=@('amd-mp','audio-contract','audio-delegate','audio-pair','bands-smp','cabina','core-guard','core-retire','desktop','desktop-primary','desktop-graphite','desktop-night','display','doom-abi','doom-ac97-stress','doom-color','doom-elf','doom-guest','doom-heap','doom-input','doom-iwad','doom-launch','doom-preview','doom-runtime','doom-usb','doom-usb-live','grafito-render','grafito-shell','grafito-windows','live-surface','local','master','master-timing','pair','parked','resident','rust04','rust05','services','surface','surface-abc','surface-frame','surface-ipc','surface-pair','surface-rows','survey','terminal-proof','text-live','tile','unified','red-brave-host','red-console','red-control','red-cpl3','red-onion','red-privacy','red-profiles','red-routes-brave','red-routes-live','red-tcp-cpl3','red-virtio','red-virtio-brave','red-virtio-inventory','red-virtio-iommu-survey','red-virtio-live','red-visit','red-youtube-tunnel')
$extensions=@('.o','.a','.rlib','.rmeta','.elf','.pdb','.exe','.obj','.lib','.d','.map','.lst','.dll','.so','.bc')
$rows=[Collections.Generic.List[object]]::new()
$cutoff=[DateTime]::UtcNow.AddHours(-12)
$kept=0;$eligible=0;$skipped=0
foreach($family in $families){
    $runs=@(Get-ChildItem -LiteralPath $hostRoot -Directory |
        Where-Object {$_.Name -cmatch ('^'+[regex]::Escape($family)+'-[a-z0-9_]{8}$')} |
        Sort-Object LastWriteTimeUtc,Name -Descending)
    $i=0
    foreach($run in $runs){
        $i++
        if($i -eq 1 -or $run.LastWriteTimeUtc -gt $cutoff -or $refs -match [regex]::Escape($run.Name)){$kept++;continue}
        if($run.Attributes -band $flag){$skipped++;continue}
        $path=$run.FullName
        if([IO.Path]::GetDirectoryName($path) -ne $hostRoot){throw 'Unexpected run parent'}
        $scan=Scan-Tree $path
        if(!$scan.Valid){$skipped++;continue}
        $eligible++
        $nested=[Collections.Generic.List[string]]::new()
        foreach($dir in $scan.Dirs){
            if($dir.Name -eq 'cargo-target' -and (Is-Cargo $dir.FullName)){
                $cache=Scan-Tree $dir.FullName
                if(!$cache.Valid){continue}
                $nested.Add($dir.FullName+'\')
                $rows.Add([pscustomobject]@{type='cargo';path=$dir.FullName.Substring($root.Length+1);run=$run.Name;files=$cache.Files.Count;bytes=$cache.Bytes;utc=$dir.LastWriteTimeUtc.ToString('o');removed=$false})
            }
        }
        foreach($f in $scan.Files){
            if($f.LastWriteTimeUtc -gt $cutoff){continue}
            if($nested.Where({$f.FullName.StartsWith($_,[StringComparison]::OrdinalIgnoreCase)}).Count){continue}
            if($extensions -notcontains $f.Extension.ToLowerInvariant() -and $f.Name -notin @('code.fd','vars.fd') -and $f.Name -notmatch '^load-[0-9a-fA-F]{8}\.bin$'){continue}
            $rows.Add([pscustomobject]@{type='file';path=$f.FullName.Substring($root.Length+1);run=$run.Name;files=1;bytes=$f.Length;utc=$f.LastWriteTimeUtc.ToString('o');removed=$false})
        }
    }
}
# Estos directorios son solamente cache Cargo, no el compilador ni sus fuentes.
foreach($rel in @('tools\host\target','ring3\target','REDZ\target','build\host\cargo-v01','build\hid-boot','build\ring3-cargo','build\cache\cargo-doom-audio-guest','build\cache\cargo-audio-host')){
    $p=Join-Path $root $rel
    if(!(Test-Path -LiteralPath $p -PathType Container)){continue}
    Assert-Path $p
    if(!(Is-Cargo $p)){continue}
    $cache=Scan-Tree $p
    if(!$cache.Valid){throw 'Cache contiene respaldo o reparse point'}
    $rows.Add([pscustomobject]@{type='cargo';path=$rel;run='cargo-fixed';files=$cache.Files.Count;bytes=$cache.Bytes;utc=(Get-Item -LiteralPath $p).LastWriteTimeUtc.ToString('o');removed=$false})
}
$report=[ordered]@{revision=$revision;cutoff_utc=$cutoff.ToString('o');apply=[bool]$Apply;eligible_runs=$eligible;kept_runs=$kept;skipped_runs=$skipped;items=$rows.Count;candidate_files=[long](($rows|Measure-Object files -Sum).Sum);candidate_bytes=[long](($rows|Measure-Object bytes -Sum).Sum);removed_items=0;removed_files=0;removed_bytes=0;rows=$rows}
$receipt=Join-Path $build 'host-deep-clean-report.json'
$report|ConvertTo-Json -Depth 4 -Compress|Set-Content -LiteralPath $receipt -Encoding utf8
if($Apply){
    Assert-Idle
    if((git -C $root rev-parse HEAD) -ne $revision){throw 'Git changed'}
    try{
        foreach($group in $rows|Group-Object run){
            Assert-Idle
            foreach($r in $group.Group){
                $p=Join-Path $root $r.path
                Assert-Path $p
                $it=Get-Item -LiteralPath $p
                if($it.LastWriteTimeUtc.ToString('o') -ne $r.utc -and $r.type -eq 'file'){throw 'File changed'}
                if($r.type -eq 'cargo'){
                    if(!(Is-Cargo $p)){throw 'Cache marker lost'}
                    $cache=Scan-Tree $p
                    if(!$cache.Valid -or $cache.Bytes -ne $r.bytes -or $cache.Files.Count -ne $r.files){throw 'Cache changed'}
                    Remove-Item -LiteralPath $p -Recurse -Force
                }else{
                    if($it -isnot [IO.FileInfo] -or $it.Length -ne $r.bytes){throw 'File changed'}
                    Remove-Item -LiteralPath $p -ErrorAction Stop
                }
                if(Test-Path -LiteralPath $p){throw 'Not removed'}
                $r.removed=$true;$report.removed_items++;$report.removed_files+=$r.files;$report.removed_bytes+=$r.bytes
            }
        }
    }finally{
        $report|ConvertTo-Json -Depth 4 -Compress|Set-Content -LiteralPath $receipt -Encoding utf8
    }
}
$rows|Group-Object type|ForEach-Object{[pscustomobject]@{Type=$_.Name;Items=$_.Count;Files=($_.Group|Measure-Object files -Sum).Sum;Bytes=($_.Group|Measure-Object bytes -Sum).Sum}}
$report.Remove('rows')
$report|ConvertTo-Json -Depth 3
