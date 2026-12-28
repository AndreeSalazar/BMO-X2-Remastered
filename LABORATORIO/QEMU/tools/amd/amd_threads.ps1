# Solo la afinidad de este proceso auxiliar. No ejecutar en la consola madre.
param([switch]$Cache)
$ErrorActionPreference = "Stop"
$process = [System.Diagnostics.Process]::GetCurrentProcess()
$original = $process.ProcessorAffinity
if ($original.ToInt64() -ne 4095) { throw 'Se requieren 12 procesadores disponibles' }
try {
    $rows = foreach ($index in 0..11) {
        $process.ProcessorAffinity = [IntPtr](1 -shl $index)
        $v = [System.Runtime.Intrinsics.X86.X86Base]::CpuId(0,0)
        $s = [System.Runtime.Intrinsics.X86.X86Base]::CpuId(1,0)
        $m = [System.Runtime.Intrinsics.X86.X86Base]::CpuId(0x80000000,0)
        if (($m.Item1 -band 0x7fffffff) -lt 30) { throw 'Falta CPUID 8000001E' }
        $e = [System.Runtime.Intrinsics.X86.X86Base]::CpuId(0x80000001,0)
        if (($e.Item3 -band 0x400000) -eq 0) { throw 'Sin TopologyExtensions' }
        $t = [System.Runtime.Intrinsics.X86.X86Base]::CpuId(0x8000001e,0)
        $row = [ordered]@{
            index = $index
            vendor = '{0:x8}{1:x8}{2:x8}' -f $v.Item2,$v.Item4,$v.Item3
            signature = $s.Item1
            apic = ($s.Item2 -shr 24) -band 255
            extended = $t.Item1
            ebx = $t.Item2
            ecx = $t.Item3
        }
        if ($Cache) {
            $row.cache = @(foreach ($subleaf in 0..7) {
                $r = [System.Runtime.Intrinsics.X86.X86Base]::CpuId(0x8000001d,$subleaf)
                $type = $r.Item1 -band 31
                if ($type -eq 0) { break }
                $line = ($r.Item2 -band 4095)+1
                $partitions = (($r.Item2 -shr 12) -band 1023)+1
                $ways = (($r.Item2 -shr 22) -band 1023)+1
                $sets = [long]$r.Item3+1
                [ordered]@{
                    level = ($r.Item1 -shr 5) -band 7
                    type = $type
                    maxsharing = (($r.Item1 -shr 14) -band 4095)+1
                    bytes = [long]$line*$partitions*$ways*$sets
                }
            })
            if (!$row.cache.Count) { throw 'CPUID sin datos de cache' }
        }
        $row
    }
} finally {
    $process.ProcessorAffinity = $original
}
ConvertTo-Json -InputObject $rows -Depth 5 -Compress
