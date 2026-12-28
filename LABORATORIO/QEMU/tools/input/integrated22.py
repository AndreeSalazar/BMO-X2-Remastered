"""Integrated usb16 Q35 evidence, one ELF; no physical device actions."""
import argparse
import json
import re
import socket
import struct
import tempfile
import time
from copy import deepcopy
from pathlib import Path

from tools.amd.retirement import sites
from tools.core import core_guard, core_retire
from tools.core.qmp import registers
from tools.input import route02, usb15, usb16
from tools.input.input_bench import boot, verify_trace
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

REPORT=ROOT/"Reports/integrated22.json"
KEYS=("retire","port_line","stale_ack")
IRQ_FIELDS=("irq_count","ticks","external","ticket","reason","closed")
TRACE=("usb_xhci_irq_intx","usb_xhci_queue_event","pic_set_irq","pic_update_irq","ioapic_set_irq","pic_ioport_write")


def irq_sample(m,case,phase,labels):
    data=(case/phase/"page-1.bin").read_bytes()
    fields={k:struct.unpack_from("<B" if k in ("reason","closed") else "<Q",data,labels[k]-PAGE)[0]
            for k in IRQ_FIELDS}
    fields["pic"]=m.command("human-monitor-command",**{"command-line":"info pic"})
    fields["cpu"]=registers(m,0)
    return fields


def trial(folder,image,labels,files,key):
    points={labels[n]:n for n in ("branch15","remote_ap","remote_ap.flush","remote_ap.ack",
        "remote_close","remote_close.seal","remote_close.abort","retire_driver","channel_close",
        "dma_reopen","reset_only","terminal","finish16","scan15.bad")}
    points[0]="start"
    points[sites(image,labels)[3]]="terminal_reload"
    case=folder/key
    print(key,flush=True)
    with socket.socket() as server:
        server.bind(("127.0.0.1",0))
        server.listen(1)
        server.settimeout(5)

        def config(args,name,bridge):
            args=usb15.config(args,name,bridge,points)
            for event in TRACE:
                args+=["-trace","enable="+event]
            if key!="retire":
                args+=["-qtest",f"tcp:127.0.0.1:{server.getsockname()[1]}","-qtest-log","none"]
            return args

        def inspect(m,case,phase,l):
            sample=usb15.snapshot(m,case,phase,l,usb16.LAYOUT)
            core_guard.verify_sample(sample,image,phase=="after",usb16.LAYOUT)
            base=sample["root"]-5*PAGE
            require(base==sample["control"][0]["CR3"]-5*PAGE,"raiz")
            name=phase+"/saved.bin"
            m.command("pmemsave",val=base+l["saved_pt"],size=48,filename=name)
            sample["saved_clear"]=(case/name).read_bytes()==bytes(48)
            sample["route"]=route02.observe(m,case,phase,l)
            sample["irq"]=irq_sample(m,case,phase,l)
            if phase=="before" and key!="retire":
                conn,_=server.accept()
                conn.settimeout(5)
                with conn,conn.makefile("rwb") as stream:
                    usb16.inject(stream,key,base,l)
            if phase=="after":
                # Only virtual device interaction after terminal closure, no
                # physical device or host storage attached to the VM.
                # A further hotplug must not deliver IRQ or DMA to the guest.
                sample["post_usb_before"]=[x["name"] for x in m.command("qom-list",path="/machine/peripheral")]
                m.command("device_del",id="slow")
                m.command("cont")
                time.sleep(.20)
                m.command("stop")
                m.command("pmemsave",val=base+PAGE,size=PAGE,filename="post-state.bin")
                post=(case/"post-state.bin").read_bytes()
                sample["post_usb_after"]=[x["name"] for x in m.command("qom-list",path="/machine/peripheral")]
                sample["post_irq_count"]=struct.unpack_from("<Q",post,l["irq_count"]-PAGE)[0]
                sample["post_pic"]=m.command("human-monitor-command",**{"command-line":"info pic"})
                sample["post_cpu"]=registers(m,0)
            return sample

        def capture(m,case,proc):
            return core_retire.capture_retirement(m,case,labels,inspect,usb16.marker(key))

        result=boot(case,image,capture,configure_machine=config)
    esp=case/"esp"
    require({p.relative_to(esp).as_posix():sha256(p.read_bytes()) for p in esp.rglob("*") if p.is_file()}==files,
            "otra ESP")
    raw=(case/"trace").read_text("ascii")
    trace=usb15.executed(raw)
    result["events"]=core_retire.trace_events(trace,points)
    usb16.check_trace(result,case,trace,labels,key)
    result["scans"]=[usb15.scan(trace,labels["branch15"],"pci_cfg_write")]
    if key=="retire":
        result["scans"].append(usb15.scan(trace,labels["reset_only"],f'/{H+labels["finish16"]:x}/'))
    base=result["before"]["root"]-5*PAGE
    dma=dict(hardware={"bdf":"00:05.0"},completion=dict(address=hex(base+PAGE+504),
             observed=result["after"]["receipt"],stopped_at=0),frames=[base+18*PAGE])
    verify_trace(case,"reader_stop",dma)
    result["dma"]=dma
    # Retain actual trace records after guest entry; no synthetic IRQ receipt.
    body=trace.split(f"/{H:x}/",1)[1]
    result["irq_trace"]=[line for line in body.splitlines() if line.startswith(TRACE+("amdvi_translation_result","amdvi_completion_wait"))]
    result["trace_sha256"]=sha256((case/"trace").read_bytes())
    return result


def verify(result,image,reader,key):
    usb16.verify(result,image,reader,key)
    before,after=result["before"],result["after"]
    route02.verify_route(before,key,False)
    route02.verify_route(after,key,True)
    require(route02.ownership(before)==route02.ownership(after),"propiedad de rama")
    require(after["irq"]["irq_count"]>before["irq"]["irq_count"],
            "sin entrega IRQ durante sesion")
    require(after["post_irq_count"]==after["irq"]["irq_count"],"IRQ entregada tras cierre")
    require("HLT=1" in after["post_cpu"] and "CPL=0" in after["post_cpu"],"no terminal")
    # QEMU PIC output and trace syntax are checked without counting timer IRQ0.
    require(re.search(r"pic1:.*imr=ff",after["irq"]["pic"]) is not None and
            re.search(r"pic1:.*imr=ff",after["post_pic"]) is not None,"PIC esclavo no enmascarado")
    irq=result["irq_trace"]
    chains=[]
    for n,line in enumerate(irq):
        if line.startswith("usb_xhci_queue_event") and "ER_PORT_STATUS_CHANGE" in line:
            window=irq[n+1:n+20]
            allowed=any(x.startswith("amdvi_translation_result devid: 00:05.0 gpa 0x1") for x in window)
            raised=any(x=="ioapic_set_irq vector: 10 level: 1" for x in window)
            if allowed and raised:
                chains.append(n)
    require(len(chains)>=2,"fuente xHCI y ruta 10 sin correlacion")
    require("slow" in after["post_usb_before"] and "slow" not in after["post_usb_after"],"desconexion virtual posterior no confirmada")
    require(re.search(r"pic0:.*imr=ff.*isr=00",after["irq"]["pic"]) is not None and
            re.search(r"pic1:.*imr=ff.*isr=00",after["irq"]["pic"]) is not None,"EOI o mascara")

    require(after["receipt"]==64 and not any(after["grants"].values()) and
            result["dma"]["invalidations"]==1,"residuo")
    return {"irq_before":before["irq"]["irq_count"],"irq_after":after["irq"]["irq_count"],
            "irq_post":after["post_irq_count"],"receipt":after["receipt"],"final":after["debug"]}


def negatives(rows,image,reader):
    tests=(
        ("irq_faked",("after","irq","irq_count"),0),
        ("irq_after_close",("after","post_irq_count"),999),
        ("bad_mask",("after","post_pic"),"pic1: imr=fb"),
        ("no_source",("irq_trace",),[]),
        ("no_hotplug",("after","post_usb_after"),["slow"]),
        ("wrong_receipt",("after","receipt"),32),
        ("grant_left",("after","grants","rx"),0x10005),
        ("wrong_route",("before","route","line"),11),
        ("wrong_rid",("dma","hardware","bdf"),"01:00.3"),
    )
    rejected=[]
    for name,path,value in tests:
        bad=deepcopy(rows["retire"]["result"])
        target=bad
        for part in path[:-1]:
            target=target[part]
        target[path[-1]]=value
        try:
            verify(bad,image,reader,"retire")
        except ValueError:
            rejected.append(name)
        else:
            raise ValueError("control aceptado "+name)
    return rejected


def encode(report):
    # Keep evidence complete within the repository's 1000-line rule.
    raw=json.dumps(report,separators=(",",":"),ensure_ascii=True)+"\n"
    require(json.loads(raw)==report,"serializacion")
    return raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--case",choices=KEYS)
    mode.add_argument("--review",action="store_true")
    a=p.parse_args()
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    folder=Path(tempfile.mkdtemp(prefix="integrated22-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,labels,files,controls=usb15.build(folder,manifest,"usb16",usb16.LAYOUT)
    reader=manifest["usb16"]["clients"]["reader"]
    if a.review:
        report=json.loads(REPORT.read_bytes())
        require(report["profile"]=="usb16" and report["state"]=="qemu" and report["files"]==files
                and report["core"]==manifest["unified"]["image_sha256"]
                and report["permissions_metal"]==[] and report["closed_metal"] is False
                and report["dma_outside_tested"] is False and report["branch_granted"] is False
                and set(report["cases"])==set(KEYS),"alcance")
        rows=report["cases"]
        for key,row in rows.items():
            require(verify(row["result"],image,reader,key)==row["summary"],"resumen")
        require(negatives(rows,image,reader)==report["rejected_controls"],"controles")
        print("QEMU integrated22 review: 3 casos, 9 controles")
        return
    keys=(a.case,) if a.case else KEYS
    rows={}
    for key in keys:
        row=trial(folder,image,labels,files,key)
        # Preserve raw observation on any fail, without claiming a pass.
        (folder/key/"integrated-sample.json").write_text(json.dumps(row,indent=2)+"\n","ascii")
        print("IRQ",row["before"]["irq"]["irq_count"],row["after"]["irq"]["irq_count"],
              row["after"]["post_irq_count"],flush=True)
        print("PIC",row["after"]["irq"]["pic"].splitlines()[-2:],flush=True)
        print("TRACE",row["irq_trace"][:12],flush=True)
        summary=verify(row,image,reader,key)
        rows[key]=dict(summary=summary,result=row)
    report=dict(profile="usb16",state="qemu",files=files,core=manifest["unified"]["image_sha256"],
                permissions_metal=[],closed_metal=False,dma_outside_tested=False,
                branch_granted=False,source="direct virtual xHCI; blocked branch B",cases=rows)
    target=folder/"report.json" if a.case else REPORT
    if not a.case:
        report["rejected_controls"]=negatives(rows,image,reader)
    target.write_text(encode(report),"ascii",newline="\n")
    print("QEMU integrated22 success (bounded virtual scope)",flush=True)


if __name__=="__main__":
    main()
