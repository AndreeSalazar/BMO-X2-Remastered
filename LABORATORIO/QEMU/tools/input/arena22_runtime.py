"""QEMU only: execute the full-arena candidate, including rejection before PCI."""
import argparse
import json
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path
from tools.amd.retirement import sites
from tools.core import core_guard,core_retire
from tools.core.qmp import Monitor,registers
from tools.input import arena22,integrated22,route02,usb15,usb16
from tools.input.input_bench import controller_args
from tools.input.input_dma import verify_order
from tools.platform.platform_contract import H,PAGE,ROOT,LLVM,require,sha256

REPORT=ROOT/"Reports/arena22-runtime.json"
LAYOUT=core_guard.Layout(1,4040,0xc020000000,4053)
CASES=("retire","outside_dma","port_line","stale_ack","absent","short","first","last")
ACTIVE=("retire","outside_dma","port_line","stale_ack")

def launch(folder,image,l,key):
    folder.mkdir()
    esp=folder/"esp";(esp/"EFI/BOOT").mkdir(parents=True)
    shutil.copyfile(ROOT/"build/limine/limine-binary/BOOTX64.EFI",esp/"EFI/BOOT/BOOTX64.EFI")
    (esp/"entry.elf").write_bytes(image)
    conf=(ROOT/"kernel/boot/limine.conf").read_bytes().rstrip()+b"\n"
    payload=arena22.PAYLOAD
    if key=="short":payload=payload[:-32]
    elif key=="first":payload=bytes(32)+payload[32:]
    elif key=="last":payload=payload[:-1]+b"\x01"
    if key!="absent":
        conf+=b"    module_path: boot():/arena.bin\n"
        (esp/"arena.bin").write_bytes(payload)
    (esp/"limine.conf").write_bytes(conf)
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name,src in (("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")):
        shutil.copyfile(q.parent/"share"/src,folder/(name+".fd"))
    points={l[n]:n for n in ("branch15","remote_ap","remote_ap.flush","remote_ap.ack",
        "remote_close","remote_close.seal","remote_close.abort","retire_driver","channel_close",
        "dma_reopen","reset_only","terminal","finish16","scan15.bad")}
    points[0]="start";points[sites(image,l)[3]]="terminal_reload"
    args=usb15.config(controller_args(q),"retire",False,points)
    for event in integrated22.TRACE:args+=["-trace","enable="+event]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));addr=sock.getsockname()
    with socket.socket() as qserver:
        qserver.bind(("127.0.0.1",0));qaddr=qserver.getsockname()
    if key in ("outside_dma","port_line","stale_ack"):
        args+=["-qtest",f"tcp:127.0.0.1:{qaddr[1]},server=on,wait=off","-qtest-log","none"]
    args+=["-display","none","-no-shutdown","-trace","enable=amdvi_*,file=trace",
           "-qmp",f"tcp:127.0.0.1:{addr[1]},server=on,wait=off","-global","hpet.msi=on"]
    with subprocess.Popen(args,cwd=folder,creationflags=getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)) as proc:
        try:
            end=time.monotonic()+40
            while True:
                try:
                    conn=socket.create_connection(addr,timeout=5);break
                except ConnectionRefusedError:
                    require(time.monotonic()<end and proc.poll() is None,"QMP")
                    time.sleep(.05)
            with conn,conn.makefile("rwb") as stream:
                m=Monitor(stream)
                log=folder/"debug.log"
                while not log.exists() or not log.stat().st_size:
                    require(time.monotonic()<end and proc.poll() is None,"entrada")
                    time.sleep(.03)
                if key!="outside_dma":time.sleep(.25)
                injected=None
                if key=="outside_dma":
                    # A production-mode parameter in the guest's private data
                    # page; the exact ELF and all mapped hardware remain unchanged.
                    end=time.monotonic()+15
                    while True:
                        m.command("stop")
                        root=m.memory(H+l["remote_root"])
                        regs=registers(m,0)
                        cr3=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)
                        if root and cr3==root:
                            base=root-5*PAGE
                            break
                        m.command("cont");time.sleep(.005)
                        require(time.monotonic()<end,"ventana de inyeccion")
                    with socket.create_connection(qaddr,timeout=5) as conn_, conn_.makefile("rwb") as qt:
                        def req(cmd):
                            qt.write((cmd+"\n").encode("ascii"));qt.flush()
                            row=qt.readline().split()
                            require(row and row[0]==b"OK","qtest")
                            return row[1:]
                        mode=base+13*PAGE+32
                        require(int(req(f"readl {base+13*PAGE:#x}")[0],16)==0,
                                "driver ya inicio servicio")
                        end=time.monotonic()+10
                        while int(req(f"readl {mode:#x}")[0],16)!=2:
                            require(time.monotonic()<end,"modo previo no publicado")
                            m.command("cont");time.sleep(.002);m.command("stop")
                        require(int(req(f"readl {base+13*PAGE:#x}")[0],16)==0,
                                "driver ya publico estado")
                        req(f"writel {mode:#x} 3")
                        require(int(req(f"readl {mode:#x}")[0],16)==3,"modo no inyectado")
                        injected=dict(offset=32,old=2,new=3,before_service=True)
                    m.command("cont")
                if key not in ACTIVE:
                    while not log.read_text("ascii").endswith("!"):
                        require(time.monotonic()<end,"sin rechazo");time.sleep(.03)
                    require(log.read_text("ascii")=="KV!","rechazo por otra causa "+log.read_text("ascii"))
                    m.command("stop")
                    require("HLT=1" in registers(m,0),"BSP no detenido")
                    row=dict(debug="KV!",arena_granted=False)
                else:
                    def inspect(m,case,phase,l):
                        sample=usb15.snapshot(m,case,phase,l,LAYOUT)
                        base=sample["root"]-5*PAGE
                        data=(case/phase/"page-1.bin").read_bytes()
                        pa=struct.unpack_from("<Q",data,l["arena22_pa"]-PAGE)[0]
                        require(0<pa<128*1024*1024-arena22.SIZE and pa%PAGE==0 and
                             (pa+arena22.SIZE<=base or pa>=base+23*PAGE),"reserva")
                        filename=phase+"/arena.bin"
                        m.command("pmemsave",val=pa,size=arena22.SIZE,filename=filename)
                        arena=(case/filename).read_bytes()
                        expected=bytearray(arena22.PAYLOAD)
                        expected[:PAGE]=core_guard.pool(base,LAYOUT)
                        require(arena==expected,"DTE ajena o permiso adicional")
                        # The old local page now contains Limine requests, never a DTE.
                        sample["legacy_page_sha256"]=sample["dte_sha256"]
                        sample["dte_sha256"]=sha256(arena[:PAGE])
                        core_guard.verify_sample(sample,image,phase=="after",LAYOUT)
                        sample["arena_pa"]=pa
                        sample["arena_sha256"]=sha256(arena)
                        sample["arena_dtes"]=65536
                        name=phase+"/saved.bin"
                        m.command("pmemsave",val=base+l["saved_pt"],size=48,filename=name)
                        sample["saved_clear"]=(case/name).read_bytes()==bytes(48)
                        sample["route"]=route02.observe(m,case,phase,l)
                        sample["irq"]=integrated22.irq_sample(m,case,phase,l)
                        if phase=="before" and key in ("port_line","stale_ack"):
                            with socket.create_connection(qaddr,timeout=5) as injected_conn,injected_conn.makefile("rwb") as stream:
                                usb16.inject(stream,key,base,l)
                        if phase=="after":
                            sample["post_usb_before"]=[x["name"] for x in m.command("qom-list",path="/machine/peripheral")]
                            m.command("device_del",id="slow");m.command("cont");time.sleep(.2);m.command("stop")
                            m.command("pmemsave",val=base+PAGE,size=PAGE,filename="post-state.bin")
                            post=(case/"post-state.bin").read_bytes()
                            sample["post_irq_count"]=struct.unpack_from("<Q",post,l["irq_count"]-PAGE)[0]
                            sample["post_pic"]=m.command("human-monitor-command",**{"command-line":"info pic"})
                            sample["post_usb_after"]=[x["name"] for x in m.command("qom-list",path="/machine/peripheral")]
                        return sample
                    row=core_retire.capture_retirement(m,folder,l,inspect,usb16.marker(key) if key in ("port_line","stale_ack") else "KZ")
                    if injected is not None:row["fault_fixture"]=injected
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:proc.terminate()
    trace=usb15.executed((folder/"trace").read_text("ascii"))
    body=trace.split(f"/{H:x}/",1)[1]
    if key not in ACTIVE:
        require("pci_cfg_write" not in body and not re.search(r"amdvi_(mmio_write|translation_result|completion_wait)",body),
                "efecto de hardware tras rechazo")
        return row
    before,after=row["before"],row["after"]
    pa=before["arena_pa"];base=before["root"]-5*PAGE
    require(after["arena_pa"]==pa and after["arena_sha256"]==before["arena_sha256"],"arena modificada")
    configs=re.findall(r"amdvi_mmio_write AMDVI_MMIO_DEVICE_TABLE write addr 0x0, size 8, val (0x[0-9a-f]+)",trace)
    require(configs==[hex(pa+511)],"base o tam arena")
    require(re.findall(r"amdvi_devtab_inval .*?devid: (\S+)",trace)==["00:05.0"],"RID")
    require(re.findall(r"amdvi_pages_inval .*?domain (0x\w+)",trace)==["0x1"],"invalidacion")
    translations=re.findall(r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace)
    faults=re.findall(r"amdvi_page_fault .*?address (0x[0-9a-f]+)",trace)
    expected_faults=["0x2080","0x2084","0x2088","0x208c"] if key=="outside_dma" else []
    require(faults==expected_faults,"rechazos DMA distintos "+str(faults))
    require(translations and all(d=="00:05.0" and
                ((io in faults and int(phys,16)==0) or
                 (0x1000<=int(io,16)<0x2000 and int(phys,16)==base+18*PAGE))
                for d,io,phys in translations),"traduccion")
    require(not faults or all(any(d=="00:05.0" and io==f and int(phys,16)==0
                for d,io,phys in translations) for f in faults),"sin rechazo observado")
    dma=dict(hardware={"bdf":"00:05.0"},invalidations=1,completion={"address":hex(base+PAGE+504),
             "observed":64,"stopped_at":0},frames=[base+18*PAGE])
    verify_order(trace,"reader_stop",dma)
    events=core_retire.trace_events(trace,points)
    expected_key=key if key in ("port_line","stale_ack") else "retire"
    usb16.verify_order(events,expected_key)
    usb16.check_trace(row,folder,trace,l,expected_key)
    require(before["ready"]==after["ready"]==4095 and before["done"]==0 and after["done"]==(0x80000002 if key=="stale_ack" else 8191)
            and before["receipt"]==32 and after["receipt"]==64 and after["saved_clear"]
            and not any(after["grants"].values()) and before["passes"]==1 and after["passes"]==(1 if key in ("port_line","stale_ack") else 2),
            "cierre")
    require((key=="port_line" or before["branch"]==after["branch"]) and route02.ownership(before)==route02.ownership(after),
            "rama alterada")
    route02.verify_route(before,expected_key,False);route02.verify_route(after,expected_key,True)
    require(after["irq"]["irq_count"]>before["irq"]["irq_count"]
            and after["post_irq_count"]==after["irq"]["irq_count"]
            and "slow" in after["post_usb_before"] and "slow" not in after["post_usb_after"]
            and re.search(r"pic1:.*imr=ff.*isr=00",after["post_pic"]),"IRQ")
    require(usb15.scan(trace,l["branch15"],"pci_cfg_write")==257,"inventario")
    if key in ("retire","outside_dma"):
        require(usb15.scan(trace,l["reset_only"],f'/{H+l["finish16"]:x}/')==257,"segundo inventario")
    row.update(dma=dma,events=events,dma_rejected=faults,translation_count=len(translations),trace_sha256=sha256((folder/"trace").read_bytes()))
    return row

def main():
    p=argparse.ArgumentParser();p.add_argument("--case",choices=CASES);a=p.parse_args()
    m=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    folder=Path(tempfile.mkdtemp(prefix="arena22-run-",dir=ROOT/"build/host"));print(folder,flush=True)
    base,bl,files,_=usb15.build(folder,m,"usb16",usb16.LAYOUT)
    image,l,overlay=arena22.assemble(folder/"candidate",folder/"first",bl,m)
    require((image,l,overlay)==arena22.assemble(folder/"repeat",folder/"first",bl,m),"enlace distinto")
    stats=arena22.examine(image,l,base,bl)
    require((stats["critical"],stats["auxiliary"])==(LAYOUT.critical_bytes,LAYOUT.aux_bytes),"cuota")
    rows={}
    for key in ((a.case,) if a.case else CASES):
        print(key,flush=True)
        rows[key]=launch(folder/("case-"+key),image,l,key)
        print(key,rows[key].get("after",{}).get("debug",rows[key].get("debug")),flush=True)
    r=dict(profile="arena22-q35-experimental",state="qemu",elf_sha256=sha256(image),base_elf=files["entry.elf"],
        overlay=overlay,stats=stats,arena_payload_sha256=sha256(arena22.PAYLOAD),cases=rows,
        permissions_metal=[],dma_outside_tested="outside_dma" in rows,branch_granted=False)
    (folder/"report.json" if a.case else REPORT).write_text(json.dumps(r,separators=(",",":"))+"\n","ascii",newline="\n")
    print("Arena candidate verified in bounded QEMU scope",flush=True)

if __name__=="__main__":main()

