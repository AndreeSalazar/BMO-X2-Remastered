# Deduplicar solo las copias de firmware de bancos viejos.
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$base=(Resolve-Path (Join-Path $root 'build\host')).Path
if($base -ne (Join-Path $root 'build\host')){throw 'Unexpected root'}
$flag=[IO.FileAttributes]::ReparsePoint
foreach($p in @($root,(Join-Path $root 'build'),$base)){if((Get-Item -LiteralPath $p).Attributes -band $flag){throw 'Reparse root'}}
function Assert-Idle {if(Get-Process -Name 'qemu*','nasm','ld.lld','cargo','rustc','clang' -ErrorAction SilentlyContinue){throw 'Banco activo'}}
Assert-Idle
$tracked=@(git -C $root ls-files -- build)
if($LASTEXITCODE -ne 0 -or $tracked.Count){throw 'Build tracked'}
$rev=git -C $root rev-parse HEAD
$refs=(git -C $root grep -I -o -i -E '[a-z0-9_-]+-[a-z0-9_]{8}' --) -join "`n"
if($LASTEXITCODE -gt 1){throw 'Git reference scan'}
$canonical=@{}
foreach($pair in @(
    @('code.fd','C:\Program Files\qemu\share\edk2-x86_64-code.fd'),
    @('BOOTX64.EFI',(Join-Path $root 'build\limine\limine-binary\BOOTX64.EFI')))){
    if(Test-Path -LiteralPath $pair[1] -PathType Leaf){
        $p=(Resolve-Path -LiteralPath $pair[1]).Path
        $canonical[$pair[0]]=@{path=$p;sha=(Get-FileHash -LiteralPath $p).Hash;bytes=(Get-Item -LiteralPath $p).Length}
    }
}
if($canonical.Count -ne 2){throw 'Missing source firmware'}
$rows=[Collections.Generic.List[object]]::new()
$cutoff=[DateTime]::UtcNow.AddHours(-24)
$families=@(Get-ChildItem -LiteralPath $base -Directory|Where-Object{
    $_.Name -match '^(.+)-[a-z0-9_]{8}$' -or $_.Name -match '^tmp[a-z0-9_]{8}$'
}|Group-Object {if($_.Name -match '^tmp[a-z0-9_]{8}$'){'tmp'}else{$_.Name.Substring(0,$_.Name.Length-9)}})
foreach($family in $families){
    if($family.Name -match '^(active|arena|metal|probe|esp|instalacion|menu|gsi|backup|respaldo|rollback|preinstall|sonda)'){continue}
    $runs=@($family.Group|Sort-Object LastWriteTimeUtc,Name -Descending|Select-Object -Skip 1)
    foreach($run in $runs){
        if($run.LastWriteTimeUtc -gt $cutoff -or $run.Attributes -band $flag -or $refs -match [regex]::Escape($run.Name)){continue}
        $path=$run.FullName
        if([IO.Path]::GetDirectoryName($path) -ne $base){throw 'Run outside root'}
        $pending=[Collections.Generic.Stack[IO.DirectoryInfo]]::new()
        $pending.Push($run)
        $files=[Collections.Generic.List[IO.FileInfo]]::new()
        $valid=$true
        while($pending.Count -and $valid){
            foreach($x in $pending.Pop().EnumerateFileSystemInfos()){
                if(($x.Attributes -band $flag) -or $x.Name -match 'backup|respaldo|rollback|preinstall'){ $valid=$false;break }
                if($x -is [IO.DirectoryInfo]){$pending.Push($x)}
                elseif($canonical.ContainsKey($x.Name) -and $x.LastWriteTimeUtc -le $cutoff){$files.Add($x)}
            }
        }
        if(!$valid){continue}
        foreach($f in $files){
            $c=$canonical[$f.Name]
            if($f.Length -ne $c.bytes){continue}
            if((Get-FileHash -LiteralPath $f.FullName).Hash -ne $c.sha){continue}
            $rows.Add([pscustomobject]@{path=$f.FullName.Substring($base.Length+1);name=$f.Name;bytes=$f.Length;sha256=$c.sha;retained=$c.path;removed=$false})
        }
    }
}
$report=[ordered]@{revision=$rev;apply=[bool]$Apply;candidate_files=$rows.Count;candidate_bytes=[long](($rows|Measure-Object bytes -Sum).Sum);removed_files=0;removed_bytes=0;rows=$rows}
$receipt=Join-Path $root 'build\host-firmware-clean-report.json'
$report|ConvertTo-Json -Depth 4 -Compress|Set-Content -LiteralPath $receipt -Encoding utf8
if($Apply){
    Assert-Idle
    if((git -C $root rev-parse HEAD) -ne $rev){throw 'HEAD changed'}
    try{
        foreach($r in $rows){
            if($report.removed_files % 32 -eq 0){Assert-Idle}
            $target=Join-Path $base $r.path
            $path=(Resolve-Path -LiteralPath $target).Path
            if($path -ne $target -or !$path.StartsWith($base+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Unsafe path'}
            for($x=Get-Item -LiteralPath $path;$x.FullName -ne $base;){
                if($x.Attributes -band $flag){throw 'Reparse changed'}
                $x=if($x -is [IO.FileInfo]){$x.Directory}else{$x.Parent}
                if(!$x){throw 'Parent lost'}
            }
            if((Get-FileHash -LiteralPath $r.retained).Hash -ne $r.sha256 -or (Get-FileHash -LiteralPath $path).Hash -ne $r.sha256){throw 'Hash changed'}
            Remove-Item -LiteralPath $path
            if(Test-Path -LiteralPath $path){throw 'Not removed'}
            $r.removed=$true;$report.removed_files++;$report.removed_bytes+=$r.bytes
        }
    }finally{$report|ConvertTo-Json -Depth 4 -Compress|Set-Content -LiteralPath $receipt -Encoding utf8}
}
$report.Remove('rows');$report|ConvertTo-Json
