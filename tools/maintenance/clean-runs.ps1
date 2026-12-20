# Solo ejecuciones efimeras del banco. Ejecutar sin pruebas concurrentes.
[CmdletBinding()]
param([switch]$Apply,[switch]$Intermediates)
$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath "$PSScriptRoot\..\..").FullName
$base = Join-Path $root 'build\host'
$flag = [IO.FileAttributes]::ReparsePoint
foreach ($dir in @("$root\build",$base)) {
    $item = Get-Item -LiteralPath $dir -Force
    if (($item.Attributes -band $flag) -or $item.FullName -ne $dir) { throw $dir }
}
if ($Apply -and (Get-Process -Name 'qemu-system-x86_64','nasm','ld.lld','cargo','rustc' -ErrorAction SilentlyContinue)) {
    throw 'Hay un banco QEMU o compilador activo.'
}
function Measure-LinkResidue {
    $profiles = @(
        @{ Name='doom-usb-live'; Stage='kernel'; Objects=@('boot.o','symbols.elf') },
        @{ Name='audio-pair'; Stage='probe'; Objects=@('game.o','kernel.o','symbols.elf') },
        @{ Name='doom-iwad'; Stage='link'; Objects=@('kernel.o','symbols.elf') },
        @{ Name='doom-guest'; Stage='build'; Objects=@('guest.o','symbols.elf') }
    )
    # No tocar ejecuciones citadas, aunque sus binarios se puedan regenerar.
    $references = @(git -C $root grep -I -o -i -E '(doom-usb-live|audio-pair|doom-iwad|doom-guest)-[a-z0-9_]{8}' -- Doc Reports README.md REFERENCE.es.md kernel ring3 tools)
    if ($LASTEXITCODE -gt 1) { throw 'No se pudieron revisar las referencias Git.' }
    $pins = @{}
    foreach ($ref in $references) { $pins[($ref -split ':')[-1]] = $true }
    foreach ($profile in $profiles) {
        $prefix = [regex]::Escape($profile.Name)
        $recent = Get-ChildItem -LiteralPath $base -Directory -Force |
            Where-Object { $_.Name -cmatch "^$prefix-[a-z0-9_]{8}$" } |
            Sort-Object CreationTimeUtc, Name -Descending |
            Where-Object { !($_.Attributes -band $flag) }
        $keep = @($recent | Select-Object -First 3 -ExpandProperty Name)
        $keep += @($recent | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'report.json') -PathType Leaf } |
            Select-Object -First 3 -ExpandProperty Name)
        foreach ($run in $recent) {
            if ($keep -contains $run.Name -or $pins.ContainsKey($run.Name)) { continue }
            $reportPath = Join-Path $run.FullName 'report.json'
            $stage = Join-Path $run.FullName $profile.Stage
            foreach ($required in @($reportPath,$stage,(Join-Path $stage 'entry.elf'))) {
                $it = Get-Item -LiteralPath $required -Force -ErrorAction SilentlyContinue
                if (!$it -or ($it.Attributes -band $flag)) { break }
            }
            if (!$it -or ($it.Attributes -band $flag)) { continue }
            try { $report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json -ErrorAction Stop }
            catch { continue }
            if ($report.state -cne 'qemu') { continue }
            if ($profile.Name -eq 'doom-iwad') { $hash = $report.contract.kernel_sha256 }
            else { $hash = $report.elf_sha256 }
            if ($hash -notmatch '^[0-9a-f]{64}$') { continue }
            if ((Get-FileHash -LiteralPath (Join-Path $stage 'entry.elf') -Algorithm SHA256).Hash -ne $hash) { continue }
            foreach ($name in $profile.Objects) {
                $path = Join-Path $stage $name
                $file = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
                if (!$file -or $file.PSIsContainer -or ($file.Attributes -band $flag) -or $file.FullName -ne $path) { continue }
                [pscustomobject]@{ File=$file.FullName; Bytes=$file.Length; Run=$run.Name }
            }
        }
    }
}
if ($Intermediates) {
    $residue = @(Measure-LinkResidue)
    [long]$total = 0
    foreach ($row in $residue) {
        if ($Apply) { Remove-Item -LiteralPath $row.File }
        $total += $row.Bytes
        Write-Output "$($row.Bytes) $($row.File)"
    }
    $runs = @($residue | Group-Object Run).Count
    Write-Output "Apply=$Apply Runs=$runs Files=$($residue.Count) Bytes=$total"
    return
}

$families = 'uefi|pair|survey|local|services|unified|ryzen|metal-pci|usb-b|quarantine|master|amd-mp|parked|platform|diagnostic|resident|desktop|tile|surface|display|rust04|rust05'
$groups = Get-ChildItem -LiteralPath $base -Directory -Force |
    Where-Object { $_.Name -cmatch "^((?:$families)-|tmp)[a-z0-9_]{8}$" } |
    Group-Object { $_.Name.Substring(0,$_.Name.Length - 8) }
$count = 0
[long]$bytes = 0
foreach ($group in $groups) {
    $old = $group.Group | Sort-Object LastWriteTimeUtc -Descending | Select-Object -Skip 1
    foreach ($run in $old) {
        $path = (Resolve-Path -LiteralPath $run.FullName).ProviderPath
        if ($path -ne (Join-Path $base $run.Name) -or ($run.Attributes -band $flag)) { continue }
        $pending = [Collections.Generic.Stack[IO.DirectoryInfo]]::new()
        $pending.Push($run)
        $known = $true
        $marker = $false
        [long]$size = 0
        while ($known -and $pending.Count) {
            foreach ($obj in $pending.Pop().EnumerateFileSystemInfos()) {
                if (($obj.Attributes -band $flag) -or $obj.Name -match 'respaldo|backup|rollback|preinstall') {
                    $known = $false
                    break
                }
                if ($obj -is [IO.DirectoryInfo]) {
                    if ($obj.Name -match 'BMO-X2' -and
                        !($obj.FullName.EndsWith('\isolated\esp\EFI\BMO-X2') -and
                        (Test-Path -LiteralPath (Join-Path $obj.Parent.Parent.Parent.FullName 'code.fd')))) {
                        $known = $false
                        break
                    }
                    $pending.Push($obj)
                    continue
                }
                if ($obj.Name -match 'BMO-X2' -or $obj.Name -notmatch '^(.+\.(bin|fd|elf|log|conf|EFI|o|d|map|bits|nsh|tail|err)|screen\.(png|ppm)|trace|ivrs|frame\d+|events|dbg|registers\.txt|(result|row|entry|boot|resources|report|unified|captures|input|input-bridge|survey|local|ring3-input|ring3-xhci)\.json|desktop\.o|preview\.(exe|pdb)|libdesktop\.rlib|display\.a)$') {
                    $known = $false
                    break
                }
                if ($obj.Name -in @('code.fd','preview.exe') -or
                    ($obj.Name -in @('asm.d','kernel.d') -and
                    ((Test-Path -LiteralPath (Join-Path $obj.DirectoryName 'kernel.o')) -or
                     (Test-Path -LiteralPath (Join-Path $obj.DirectoryName 'pair-asm.o'))))) {
                    $marker = $true
                }
                $size += $obj.Length
            }
        }
        if (!$known -or !$marker) { continue }
        if ($Apply) {
            Remove-Item -LiteralPath $path -Recurse -Force
            if (Test-Path -LiteralPath $path) { throw $path }
        }
        $bytes += $size
        $count++
        Write-Output "$size $path"
    }
}
Write-Output "Apply=$Apply Runs=$count Bytes=$bytes"
