"""Oraculo de la SONDA 05. Valores leidos de la RAM y el panel."""
from tools.amd.resident_bench import interrupted, SECOND
from tools.platform.platform_contract import PAGE, require


RELOADED = 156
FLUSH = 180
LAPIC_TAG = 192
FINAL_GENERATION = 2
CPU_COUNT = 12


def retirement_receipts(ram,slots):
    """Acta final de Sonda 05: nunca inferir los acuses del panel."""
    require(len(ram)==28*PAGE and slots%PAGE==480 and 0<=slots
            and slots+(CPU_COUNT-1)*PAGE+LAPIC_TAG+4<=len(ram),
            "retirada: volcado incompleto")
    require(ram[slots+FLUSH]==FINAL_GENERATION,"retirada: generacion final distinta")
    result = []
    for cpu in range(CPU_COUNT):
        pos = slots+cpu*PAGE
        tag = int.from_bytes(ram[pos+LAPIC_TAG:pos+LAPIC_TAG+4],"little")
        generation = int.from_bytes(ram[pos+RELOADED:pos+RELOADED+4],"little")
        require(tag==cpu,"retirada: identidad LAPIC "+str(cpu))
        require(generation==FINAL_GENERATION,"retirada: acuse LAPIC "+str(cpu))
        result.append((tag,generation))
    return result


def preflight_files(report,manifest,config_sha):
    """Bind the expected boot files, without promoting QEMU evidence."""
    require(report.get("profile")=="ryzen_recovery" and report.get("state")=="qemu"
            and report.get("frozen") is False,"preflight: solo referencia QEMU de Sonda 05")
    files = {"entry.elf":manifest["ryzen_recovery"]["sha256"],
             "BOOTX64.EFI":manifest["bootloader"]["efi_sha256"],"limine.conf":config_sha}
    require(report.get("files")==files,"preflight: huellas de medio distintas al manifiesto")
    return files


def check_recovery(name,row):
    v = row["values"]
    require(v[2]==4095 and v[3]==(0x429b17e if name=="ryzen32" else 10000000),name+" reloj")
    if name in ("wrong_stamp","stale_epoch","missing_flush","stale_flush"):
        code = "T" if name.endswith("flush") else "X"
        require(v[1]==ord(code) and v[5]!=4095 and "workers" not in row,name+" bloqueo")
        return
    require(v[4:6]==[4095,4095],name+" acuses")
    a,b = row["workers"]
    require([a["cpu"],b["cpu"]]==[2,4] and all(w["ticks"] and
            w["ack"]==(0xfffffffe if w["trap"] else 1) for w in (a,b)),name+" retirada")
    if v[1]==ord("D"):
        require(v[0]!=9,name+" exito tras baja")
        if name in ("cancel_late","current_token"):
            require(row["epoch"]==SECOND and v[0]==8 and
                    any(w["trap"]==64 for w in (a,b)),name+" cancelacion final")
            if name=="cancel_late":
                interrupted(b,a,32,64)
            else:
                require(all(not w["consumed"] for w in (a,b)),name+" token vigente")
        elif name=="lost_ipi":
            require(not any(w["wait_ipi"] or w["first_wait_ipi"] for w in (a,b)) and
                    any(w["trap"]==1 and (w["exit"]-w["enter"])%2**32>=50000000
                        for w in (a,b)),name+" vencimiento")
        else:
            require(row["epoch"]==0 and v[0]==7 and "first" not in row,name+" sin reapertura")
            if name in ("bad_cancel","page_fault"):
                interrupted(a,b,32,14 if name=="page_fault" else 6)
                require(a["cr2"]==0x401000 if name=="page_fault" else a["refused"]==1,name)
            elif name in ("quota","expired_wrap"):
                require(any(w["trap"]==1 and (w["calls"]==33 if name=="quota" else
                            w["enter"]==0xfc000000 and w["exit"]<w["enter"]) for w in (a,b)),name)
            else:
                trap = dict(io=13,foreign_page=14,stack_nx=14,write_rx=14,bad_stack=2,bad_launch=6)[name]
                require(all(w["trap"]==trap and not w["proof"] and not w["consumed"] for w in (a,b)),name)
        return
    require(v[1]==82 and row["epoch"]==SECOND,name+" segunda pareja")
    first = row["first"]
    require(v[6:8]==[first[0]["trap"],first[1]["phase"]],name+" primera baja")
    if name=="no_cancel":
        require(all(w["consumed"]==256 and w["phase"]==3 for w in first),name)
    else:
        count = 0 if name=="cancel_early" else 32
        interrupted(*first,count,64)
        require(first[0]["calls"]==3*count+1,name+" cuota inicial")
    # Los dos acumulados tienen identica mitad baja. Comprobar tambien el rol.
    expected = sum(range(3*65536,3*65536+255*256))
    require(v[8:16]==[expected&0xffffffff]*2+[771,771,2,2,a["wait_ipi"],b["wait_ipi"]],name+" panel")
    origin = first[0]["enter"]
    def elapsed(value):
        return (value-origin+2**31)%2**32-2**31
    require(max(elapsed(w["exit"]) for w in first)<min(elapsed(w["enter"]) for w in (a,b))
            and max(elapsed(w["enter"]) for w in (a,b))<min(elapsed(w["exit"]) for w in (a,b)),
            name+" orden y solape")
    for i,w in enumerate((a,b)):
        require(w["proof"]==expected+(i<<32) and w["phase"]==3 and not w["trap"] and
                w["consumed"]==256 and w["event"]==2048 and w["calls"]==771 and
                w["refused"]==2 and 0<(w["exit"]-w["enter"])%2**32<50000000,name+" prueba final")
        if name=="wrap":
            require(w["wait_start"]==0xfffffff0 and 16<=w["wait_ticks"]<25000000,name+" vuelta")
    if name in ("lost_ipi","no_receipt"):
        require(not any(w["first_wait_ipi"] or w["wait_ipi"] for w in (a,b)),name+" IPI")
    else:
        require(b["first_wait_ipi"] and b["wait_ipi"] and b["halts"] and first[1]["halts"],name+" WAIT")
