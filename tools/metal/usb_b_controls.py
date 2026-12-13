"""Controles independientes. Nunca ejecutar los casos activos en la placa."""
import re
import struct

from tools.platform.dte_plan import DENIED
from tools.input.input_bench import boot, inspect, verify_trace
from tools.platform.platform_contract import PAGE, require, sha256
from tools.services.unified_bench import build, workload


def group(m):
    devices = m.command("query-pci")[0]["devices"]
    port, = [d for d in devices if "pci_bridge" in d]
    children = sorted(port["pci_bridge"]["devices"],key=lambda d:d["function"])
    require(port["slot"]==5 and port["function"]==0 and
            all(d["slot"]==0 and d["bus"]==1 for d in children),"puerto virtual")
    require([d["function"] for d in children if d["qdev_id"]=="input_xhci"]==[3],"falta xHCI.3")
    return [d["function"] for d in children]


def run_controls(folder, manifest):
    folder.mkdir()
    _,image,labels,_ = build(folder,manifest)
    probes = workload(image,labels)
    def reject(m,c,p):
        dbg = (c/"debug.log").read_text("ascii")
        regs = m.command("human-monitor-command",**{"command-line":"info registers"})
        require("HLT=1" in regs and dbg=="KP!","el kernel admitio el grupo")
        return dict(functions=group(m),debug=dbg)
    case = folder/"usb_b"
    rejection = boot(case,image,reject,True)
    trace = (case/"trace").read_text()
    require(not re.search(r"amdvi_(devtab_inval|pages_inval|translation_result|page_fault|mmio_write )",
                          trace),"actividad DMA tras rechazo")
    rejection.update(sha256=sha256(image),amdvi_writes=0)
    controls = {"usb_b":rejection}
    for name in ("recovery","restart","no_receipt"):
        case = folder/name
        def sample(m,c,p):
            row = inspect(m,c,p,name,labels)
            # Inspeccionar independientemente DTE y hoja mientras el servicio
            # esta activo o retirado. Estado bajo stop, sin carreras del BSP.
            m.command("stop")
            base = int(row["completion"]["address"],16)-PAGE-504
            m.command("pmemsave",val=base+16*PAGE,size=5*PAGE,filename="domain.bin")
            raw = (c/"domain.bin").read_bytes()
            dte = (base+20*PAGE+0x203) | (3<<61)
            want = DENIED*256+struct.pack("<4Q",dte,1,0,0)+DENIED*255
            require(raw[:4*PAGE]==want,"DTE vecina o destino incorrecto")
            pt = struct.unpack("<512Q",raw[4*PAGE:])
            target = 0 if name=="no_receipt" else (row["frames"][-1]|1|(3<<61))
            require(pt==(0,target)+510*(0,),"hoja de E/S no autorizada")
            row["active_leaves"] = int(bool(target))
            return row
        row = boot(case,probes[name],sample,True)
        verify_trace(case,name,row)
        keys = ("debug","irq_count","received","frames","invalidations","rejected_dma","completion",
                "active_leaves","handles")
        controls[name] = dict(sha256=sha256(probes[name]),**{k:row[k] for k in keys if k in row})
        print("control Q35",name,row["debug"],flush=True)
    return controls


def verify_controls(controls, recorded):
    require(set(controls)=={"usb_b","recovery","restart","no_receipt"},"controles incompletos")
    require(controls["usb_b"]==dict(functions=[0,1,3,4],debug="KP!",amdvi_writes=0,
                                    sha256=recorded["persistent"]["image_sha256"]),"rechazo B")
    for name in ("recovery","restart","no_receipt"):
        row = controls[name]
        reference = recorded[name]
        require(row["sha256"]==reference["image_sha256"] and row["debug"]==reference["debug"]
                and row["invalidations"]==reference["invalidations"]
                and row["rejected_dma"]==reference["rejected_dma"]
                and row["active_leaves"]==int(name!="no_receipt"),"control "+name)
        if name=="no_receipt":
            require(row["handles"]==0 and not row["frames"] and row["completion"]["observed"]==0,
                    "autoridad sin recibo")
        else:
            require(row["irq_count"]>0 and row["received"]==reference["received"] and
                    len(set(row["frames"]))==1+int(name=="restart") and
                    row["completion"]["observed"]==32*(1+row["invalidations"]),"IRQ o retirada")
