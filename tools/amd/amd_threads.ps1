# Solo la afinidad de este proceso auxiliar. No ejecutar en la consola madre.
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
        [ordered]@{
            index = $index
            vendor = '{0:x8}{1:x8}{2:x8}' -f $v.Item2,$v.Item4,$v.Item3
            signature = $s.Item1
            apic = ($s.Item2 -shr 24) -band 255
            extended = $t.Item1
            ebx = $t.Item2
            ecx = $t.Item3
        }
    }
} finally {
    $process.ProcessorAffinity = $original
}
ConvertTo-Json -InputObject $rows -Compress
