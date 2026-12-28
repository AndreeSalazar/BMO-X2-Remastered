# Retencion de artefactos de bancos antiguos. No elimina directorios ni evidencia.
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$base=(Resolve-Path (Join-Path $root 'build\host')).Path
if($base -ne (Join-Path $root 'build\host')){throw 'Unexpected build root'}
$flag=[IO.FileAttributes]::ReparsePoint
foreach($dir in @((Join-Path $root 'build'),$base)){
    if((Get-Item -LiteralPath $dir).Attributes -band $flag){throw 'Reparse root'}
}
function Assert-Idle {
    if(Get-Process -Name 'qemu*','nasm','ld.lld','cargo','rustc' -ErrorAction SilentlyContinue){
        throw 'Banco o compilador en ejecucion'
    }
}
Assert-Idle
$tracked=@(git -C $root ls-files -- build)
if($LASTEXITCODE -ne 0 -or $tracked.Count){throw 'Build versionado o Git no disponible'}
$revision=git -C $root rev-parse HEAD
if($LASTEXITCODE -ne 0){throw 'Git HEAD unavailable'}
$refs=(git -C $root grep -I -o -i -E '(doom-usb-live|audio-pair|doom-iwad|doom-guest)-[a-z0-9_]{8}' --) -join "`n"
if($LASTEXITCODE -gt 1){throw 'Git reference scan failed'}
$profiles=@(
    @{Name='doom-usb-live'; Canonical='kernel\entry.elf'; Stages=@('app','kernel','kernel-negative')},
    @{Name='audio-pair'; Canonical='probe\entry.elf'; Stages=@('probe')},
    @{Name='doom-iwad'; Canonical='link\entry.elf'; Stages=@('link','base')},
    @{Name='doom-guest'; Canonical='build\entry.elf'; Stages=@('guest','build')}
)
$rows=[Collections.Generic.List[object]]::new()
$kept=0;$eligible=0;$skipped=0;$retiredBytes=[int64]0
$start=[datetime]::UtcNow
foreach($profile in $profiles){
    $family=$profile.Name
    $dirs=@(Get-ChildItem -LiteralPath $base -Directory |
        Where-Object {$_.Name -cmatch ('^'+[regex]::Escape($family)+'-[a-z0-9_]{8}$')} |
        Sort-Object LastWriteTimeUtc,Name -Descending)
    $keep=@($dirs|Select-Object -First 3 -ExpandProperty Name)
    $keep+=@($dirs|Where-Object {Test-Path -LiteralPath (Join-Path $_.FullName 'report.json') -PathType Leaf}|Select-Object -First 3 -ExpandProperty Name)
    foreach($run in $dirs){
        if($keep -contains $run.Name -or $refs -match [regex]::Escape($run.Name) -or $run.LastWriteTimeUtc -gt $start.AddHours(-24)){
            $kept++;continue
        }
        if($run.Attributes -band $flag){$skipped++;continue}
        $path=(Resolve-Path -LiteralPath $run.FullName).Path
        if(![string]::Equals([IO.Path]::GetDirectoryName($path),$base,'OrdinalIgnoreCase')){throw 'Run fuera de build/host'}
        $reportPath=Join-Path $path 'report.json'
        $canonical=Join-Path $path $profile.Canonical
        if(!(Test-Path -LiteralPath $reportPath -PathType Leaf) -or !(Test-Path -LiteralPath $canonical -PathType Leaf)){$skipped++;continue}
        # Recorrido propio: nunca atravesar enlaces ni tocar respaldos.
        $pending=[Collections.Generic.Stack[IO.DirectoryInfo]]::new()
        $pending.Push($run)
        $files=[Collections.Generic.List[IO.FileInfo]]::new()
        $valid=$true
        while($pending.Count -and $valid){
            foreach($item in $pending.Pop().EnumerateFileSystemInfos()){
                if(($item.Attributes -band $flag) -or $item.Name -match 'backup|respaldo|rollback|preinstall'){
                    $valid=$false;break
                }
                if($item -is [IO.DirectoryInfo]){$pending.Push($item)}
                elseif($item -is [IO.FileInfo]){$files.Add($item)}
            }
        }
        if(!$valid){$skipped++;continue}
        try{$report=Get-Content -LiteralPath $reportPath -Raw|ConvertFrom-Json}catch{$skipped++;continue}
        if($report.state -cne 'qemu'){$skipped++;continue}
        $hash=if($family -eq 'doom-iwad'){$report.contract.kernel_sha256}else{$report.elf_sha256}
        if($hash -notmatch '^[0-9a-fA-F]{64}$' -or (Get-FileHash -LiteralPath $canonical).Hash -ne $hash){$skipped++;continue}
        $eligible++
        foreach($file in $files){
            if($file.Length -lt 1MB -or $file.FullName -eq $canonical){continue}
            $relative=$file.FullName.Substring($path.Length+1)
            $stage=($relative -split '\\')[0]
            $reason=$null
            if($profile.Stages -contains $stage -and $file.Extension.ToLowerInvariant() -in @('.o','.a','.rlib')){
                $reason='intermedio de compilacion regenerable'
            } elseif($file.Name -eq 'entry.elf' -and $file.DirectoryName.EndsWith('\esp',[StringComparison]::OrdinalIgnoreCase)){
                if((Get-FileHash -LiteralPath $file.FullName).Hash -eq $hash){$reason='copia EFI identica al ELF conservado'}
            }
            if(!$reason){continue}
            $resolved=(Resolve-Path -LiteralPath $file.FullName).Path
            if(!$resolved.StartsWith($path+'\',[StringComparison]::OrdinalIgnoreCase) -or !$resolved.StartsWith($base+'\',[StringComparison]::OrdinalIgnoreCase)){
                throw 'Archivo fuera del banco'
            }
            $sha=(Get-FileHash -LiteralPath $resolved).Hash
            $rows.Add([pscustomobject]@{family=$family;run=$run.Name;path=$resolved.Substring($base.Length+1);
                bytes=$file.Length;sha256=$sha;canonical=$canonical.Substring($base.Length+1);canonical_sha256=$hash;
                reason=$reason;removed=$false})
        }
    }
}
$bytes=($rows|Measure-Object bytes -Sum).Sum
$report=[ordered]@{revision=$revision;utc=$start.ToString('o');apply=[bool]$Apply;kept_runs=$kept;eligible_runs=$eligible;
    skipped_runs=$skipped;candidate_files=$rows.Count;candidate_bytes=[int64]$bytes;removed_files=0;removed_bytes=0;candidates=$rows}
$reportPath=Join-Path $root 'build\host-retention-report.json'
$report|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $reportPath -Encoding utf8
if($Apply){
    Assert-Idle
    if((git -C $root rev-parse HEAD) -ne $revision){throw 'HEAD changed'}
    foreach($r in $rows){
        Assert-Idle
        $target=Join-Path $base $r.path
        $retained=Join-Path $base $r.canonical
        foreach($checked in @($target,$retained)){
            $actual=(Resolve-Path -LiteralPath $checked).Path
            if(!$actual.StartsWith($base+'\',[StringComparison]::OrdinalIgnoreCase) -or $actual -ne $checked){throw 'Ruta cambio'}
            for($parent=Get-Item -LiteralPath $actual;$parent.FullName -ne $base;){
                if($parent.Attributes -band $flag){throw 'Reparse changed'}
                $parent=if($parent -is [IO.FileInfo]){$parent.Directory}else{$parent.Parent}
                if(!$parent){throw 'Parent lost'}
            }
        }
        if((Get-FileHash -LiteralPath $retained).Hash -ne $r.canonical_sha256){throw 'ELF conservado cambio'}
        if((Get-FileHash -LiteralPath $target).Hash -ne $r.sha256){throw 'Candidato cambio'}
        Remove-Item -LiteralPath $target -ErrorAction Stop
        if(Test-Path -LiteralPath $target){throw 'No retirado'}
        $r.removed=$true;$report.removed_files++;$report.removed_bytes+=$r.bytes
    }
    $report|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $reportPath -Encoding utf8
}
$rows|Group-Object family|ForEach-Object{[pscustomobject]@{Family=$_.Name;Files=$_.Count;Bytes=($_.Group|Measure-Object -Property bytes -Sum).Sum}}
$report.Remove('candidates')
$report|ConvertTo-Json -Depth 3
