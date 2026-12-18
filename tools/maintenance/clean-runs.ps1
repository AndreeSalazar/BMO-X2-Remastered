# Solo ejecuciones efimeras del banco. Ejecutar sin pruebas concurrentes.
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath "$PSScriptRoot\..\..").FullName
$base = Join-Path $root 'build\host'
$flag = [IO.FileAttributes]::ReparsePoint
foreach ($dir in @("$root\build",$base)) {
    $item = Get-Item -LiteralPath $dir -Force
    if (($item.Attributes -band $flag) -or $item.FullName -ne $dir) { throw $dir }
}
if ($Apply -and (Get-Process -Name 'qemu-system-x86_64' -ErrorAction SilentlyContinue)) {
    throw 'Hay una instancia QEMU activa.'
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
