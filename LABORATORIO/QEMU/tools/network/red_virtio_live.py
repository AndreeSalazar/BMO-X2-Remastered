"""Q35-only live VirtIO ARP lab with AMD-Vi. No real host or Internet routing."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

import capstone as cs
from tools.network import red_guest as b
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

V=Path("ring3/network/virtio")
G=V/"guest"
REPORT=ROOT/"Reports/red-virtio-live.json"
H=0xffffffff80000000
IOVA=0x100000
ARENA=14*PAGE
MASK=(1<<63)-1

def app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release"
    run("cargo","build","--manifest-path",V/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    lib=target/"libbmo_red_virtio.rlib"; archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_virtio_live",
        "--crate-type","staticlib","--extern",f"bmo_red_virtio={lib}","-o",archive,G/"live.rs")
    stub=folder/"entry.o"; elf=folder/"guest.elf"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,b.APP+"entry.asm")
    run(LLVM/"ld.lld.exe","-T",b.APP+"app.ld","-z","max-page-size=4096","--build-id=none","--gc-sections","-o",elf,stub,archive)
    raw=elf.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,b.VIRTUAL[0],64)
            and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF user")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=b.PH.unpack_from(raw,64+i*b.PH.size)
        require((kind,f,va,pa,align)==(1,flags,b.VIRTUAL[i],b.VIRTUAL[i],PAGE) and off%PAGE==0 and
                0<files<=mem and va+b.pages(mem)*PAGE<=b.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segment")
        segs.append((raw[off:off+files],mem))
    l=b.symbols(elf)
    require(l["red_entry"]==b.VIRTUAL[0] and b.VIRTUAL[0]<=l["red_done"]<b.VIRTUAL[0]+len(segs[0][0])
        and b.VIRTUAL[2]<=l["red_witness"]<=b.VIRTUAL[2]+len(segs[2][0])-8,"symbols")
    require(segs[0][0][l["red_done"]-b.VIRTUAL[0]:l["red_done"]-b.VIRTUAL[0]+2]==b"\x0f\x0b","UD2")
    return segs,l

def envelope(folder,segs,mode):
    folder.mkdir()
    for i,(data,_) in enumerate(segs):(folder/f"segment-{i}.bin").write_bytes(data)
    (folder/"freedoom.wad").write_bytes(bytes([mode]))
    entries=[(va,b.pages(mem),flags) for va,(_,mem),flags in zip(b.VIRTUAL[:3],segs,(5,b.NX+5,b.NX+7))]
    entries.extend(((b.VIRTUAL[3],b.STACK//PAGE,b.NX+7),(b.VIRTUAL[4],1,b.NX+5),(0x500000,14,b.NX+7)))
    tags=(*b.PAYLOAD,"nic_arena")
    directives=dict(USER_ENTRY=b.VIRTUAL[0],USER_STACK_TOP=b.VIRTUAL[3]+b.STACK,WAD_VA=b.VIRTUAL[4],
        WAD_BYTES=1,DATA_MAP_BYTES=b.pages(segs[2][1])*PAGE,DATA_FILE_BYTES=len(segs[2][0]),STACK_MAP_BYTES=b.STACK)
    (folder/"guest_sizes.inc").write_text("\n".join(f"%define {k} {v}" for k,v in directives.items())+"\n","ascii")
    (folder/"guest_plan.inc").write_text("guest_desc:\n"+"\n".join(
        f"    dq {va//PAGE}, {tag}, {n}, {flag}" for (va,n,flag),tag in zip(entries,tags))+"\n","ascii")
    obj=folder/"guest.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-w-reloc-abs-qword",
        *("-DDENY_TX=1",) if mode==2 else (),"-I",folder.as_posix()+"/","-I","kernel/","-I",G.as_posix()+"/",
        "-p",folder/"guest_sizes.inc",G/"live_boot.asm","-o",obj)
    args=[LLVM/"ld.lld.exe","-T",G/"live_boot.ld","-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    l=b.symbols(folder/"symbols.elf",H)
    raw=(folder/"entry.elf").read_bytes()
    head=b.PH.unpack_from(raw,64)
    require(head[:2]==(1,5) and head[2]==PAGE and head[3]==H and 0<head[5]<=4096,"RX budget")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    ops=list(cpu.disasm(raw[PAGE:PAGE+head[5]],H))
    require(sum(i.size for i in ops)==head[5] and not any(i.mnemonic in ("syscall","sysret","vmcall","vmmcall") for i in ops),"RX decode")
    require(struct.unpack_from("<3H",raw,52)==(64,b.PH.size,7),"segments")
    for i,flags in enumerate((5,6,4,6,4,6,4)):
        typ,f,off,va,pa,files,mem,align=b.PH.unpack_from(raw,64+i*b.PH.size)
        require((typ,f,align)==(1,flags,PAGE) and va==pa and files<=mem and off+files<=len(raw),"layout")
    require(l["nic_arena_end"]-l["nic_arena"]==ARENA and l["nic_arena_end"]-l["nic_state"]==19*PAGE
            and l["nic_arena_end"]<0x100000,"arena")
    return raw,l,entries,head[5],sorted({i.mnemonic for i in ops})

def machine(a,n,bridge):
    require(not bridge and n.startswith("red-virtio-live"),"fixture only")
    stop=a.index("amd-iommu,dma-remap=on")-1
    return a[:stop]+["-device","amd-iommu,dma-remap=on","-netdev","user,id=red,restrict=on",
        "-device","virtio-net-pci,disable-legacy=on,iommu_platform=on,netdev=red,id=rednic,addr=06.0,mac=52:54:00:12:34:56",
        "-object","filter-dump,id=redcap,netdev=red,file=ethernet.pcap"]

def pcap(path):
    raw=path.read_bytes()
    require(raw[:4] in (bytes.fromhex("d4c3b2a1"),bytes.fromhex("4d3cb2a1")) and len(raw)>=24,"pcap")
    require(struct.unpack_from("<I",raw,20)[0]==1,"Ethernet link")
    at=24; frames=[]
    while at<len(raw):
        require(at+16<=len(raw),"pcap header")
        _,_,n,wire=struct.unpack_from("<4I",raw,at)
        at+=16;require(n==wire and n<=1514 and at+n<=len(raw),"pcap size")
        frames.append(raw[at:at+n]);at+=n
    return frames

def inspect(m,case,proc,l,entries,ul,mode):
    until=time.monotonic()+25
    while time.monotonic()<until:
        regs=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in regs and "CPL=0" in regs:break
        time.sleep(.02)
    else:raise ValueError("no halt")
    debug=(case/"debug.log").read_text("ascii")
    print("debug",debug,flush=True)
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
    def grab(pa,n,name):
        require(0<pa<pa+n<=b.RAM,"range")
        m.command("pmemsave",val=pa,size=n,filename=name);x=(case/name).read_bytes()
        require(len(x)==n,"read");return x
    for key in ("nic_phase","initial_command","granted_command","final_command","last_ack","seen_cs","seen_rip"):
        print(key,hex(m.memory(H+l[key])),flush=True)
    raw=grab(base+l["guest_data"]+ul["red_witness"]-b.VIRTUAL[2],8,"witness.bin")
    witness,=struct.unpack("<Q",raw)
    print("witness",hex(witness),flush=True)
    require(debug=="KGURT" and m.memory(H+l["nic_phase"])==4,"guardian did not finish")
    require(m.memory(H+l["seen_cs"])==0x23 and m.memory(H+l["seen_rip"])==ul["red_done"],"CPL3")
    require(m.memory(H+l["granted_command"])&4 and not m.memory(H+l["final_command"])&4,"BME")
    require(m.memory(H+l["last_ack"])==288,"invalidation complete")
    # All user DMA/MMIO PTEs must have been retired. Compare the
    # actual published entries saved in the private supervisor receipt.
    tbl=grab(base+l["guest_pts"],48*PAGE,"user-tables.bin")
    wanted={}
    for (va,n,flag),tag in zip(entries[:-1],b.PAYLOAD):
        for p in range(n):wanted[va//PAGE+p]=(base+l[tag]+p*PAGE)|flag
    for i,(pte,) in enumerate(struct.iter_unpack("<Q",tbl)):
        require(pte&~0x60==wanted.get(i,0),"unexpected user PTE "+str(i))
    high=grab(base+l["paging_pt"],PAGE,"supervisor.bin")
    require(all(pte&4==0 for pte, in struct.iter_unpack("<Q",high)),"user supervisor alias")
    pd=grab(base+l["client_pd"],PAGE,"user-pd.bin")
    require(struct.unpack_from("<Q",pd,3*8)[0]==0,"MMIO PDE remains")
    require(not any(grab(base+l["nic_dte"],2*PAGE,"dte.bin")) and
            not any(grab(base+l["nic_pt"],PAGE,"iopt.bin")),"DMA residual")
    receipt=grab(base+l["nic_ack"],PAGE,"receipt.bin")
    dte=struct.unpack_from("<4Q",receipt,0x100)
    require(dte==((3<<61)|(base+l["nic_pt"])|0x203,1,0,0),"DTE published")
    rights=[1,1,3,1,1,3,2,2,2,2,1,1,1,1]
    leaves=struct.unpack_from("<14Q",receipt,0x200)
    expected=tuple(0 if mode==2 and i==10 else (r<<61)|(base+l["nic_arena"]+i*PAGE)|1
                   for i,r in enumerate(rights))
    require(leaves==expected,"DMA permissions")
    user=struct.unpack_from("<14Q",receipt,0x300)
    require(all((p&~0x60)==((base+l["nic_arena"]+i*PAGE)|b.NX|7) for i,p in enumerate(user)),"arena CPU receipt")
    mmio=struct.unpack_from("<4Q",receipt,0x380)
    require(tuple(p&~0x60 for p in mmio)==(0x800000c00000001f,0,0x800000c00000201d,0x800000c00000301f),"MMIO CPU receipt")
    # Cross-check config registers directly after the guest halted.
    cfg=m.command("human-monitor-command",**{"command-line":"xp /1hx 0xe0030004"})
    status=m.command("human-monitor-command",**{"command-line":"xp /1bx 0xc000000014"})
    require("0x0403" in cfg.lower() and "0x00" in status.lower(),"PCI BME or device reset")
    trace=(case/"trace").read_text()
    faults=[int(x,16) for x in re.findall(r"amdvi_page_fault .*?address (0x[0-9a-f]+)",trace)]
    translations=[(rid,int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace)]
    admitted=[(rid,io,pa) for rid,io,pa in translations if pa]
    denied=[io for rid,io,pa in translations if not pa]
    require(admitted and all(rid=="00:06.0" for rid,_,_ in translations),"wrong requester")
    for _,io,pa in admitted:
        require(IOVA<=io<IOVA+ARENA and pa==base+l["nic_arena"]+((io-IOVA)&~(PAGE-1)),"DMA escaped arena")
    waits=list(re.finditer(r"amdvi_completion_wait .*?address (0x\w+) and store data (0x\w+)",trace))
    require([(int(q[1],16),int(q[2],16)) for q in waits]==[(base+l["nic_ack"],32),(base+l["nic_ack"],288)],"completion receipts")
    require(len(re.findall(r"amdvi_pages_inval .*?domain 0x1\b",trace))==14,"page invalidation count")
    frames=pcap(case/"ethernet.pcap")
    mac=bytes.fromhex("525400123456")
    if mode==1:
        require(witness==0xa500004c and not faults and not denied and len(frames)==2,"ARP success")
        req,reply=frames
        require(req[:6]==b"\xff"*6 and req[6:12]==mac and req[12:14]==b"\x08\x06" and
                req[20:22]==b"\x00\x01" and req[38:42]==bytes([10,0,2,2]),"ARP request")
        require(reply[:6]==mac and reply[12:14]==b"\x08\x06" and reply[20:22]==b"\x00\x02"
                and reply[28:32]==bytes([10,0,2,2]) and reply[32:38]==mac,"ARP reply")
        require(any(io==IOVA+0xa000 for _,io,_ in admitted) and any(io==IOVA+0x6000 for _,io,_ in admitted),"RX/TX DMA")
    else:
        # QEMU may send a zero-filled frame after DMA read failure. This is NOT
        # permission to use the device externally; original payload never left.
        require(witness==0x200 and faults and denied==faults and all(IOVA+0xa000<=io<IOVA+0xb000 for io in denied)
            and not any(IOVA+0xa000<=io<IOVA+0xb000 for _,io,_ in admitted)
            and all(not any(f) for f in frames) and len(frames)<=1,"DMA negative")
    print("frames",[len(f) for f in frames],"DMA allowed",len(admitted),"denied",len(denied),flush=True)
    return dict(witness=witness,mode=mode,cpl3_cs=0x23,debug=debug,base=base,arena_pa=base+l["nic_arena"],
        ptes_after=len(wanted),dma_ptes=list(leaves),dte=list(dte),mmio_ptes=list(mmio),faults=faults,
        translations=[list(t) for t in translations],frames=[f.hex() for f in frames],
        iommu_cleared=True,user_dma_mmio_unmapped=True,bme_off=True,ack=288)

def source_hashes():
    paths=[V/"Cargo.toml",V/"Cargo.lock",G/"live.rs",G/"live_boot.asm",G/"live_boot.ld",
        G/"nic_guard.inc",Path("tools/network/red_virtio_live.py"),
        Path("kernel/memory/paging_root.inc"),Path("kernel/memory/boot_stack.inc"),
        Path("kernel/cpu/early_tables.inc"),Path("kernel/entry/limine.inc"),Path("kernel/entry/requests.inc"),
        Path(b.APP+"entry.asm"),Path(b.APP+"app.ld")]
    paths.extend(p.relative_to(ROOT) for p in sorted((ROOT/V/"src").glob("*.rs")))
    result={p.as_posix():sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in paths}
    result[(V/"fixtures/q35.bin").as_posix()]=sha256((ROOT/V/"fixtures/q35.bin").read_bytes())
    return result

def validate_report(d):
    require(d["state"]=="qemu" and not d["metal"] and not d["network_external"] and
        d["nic_traffic"] and d["ring0_integrated_bytes_added"]==0 and d["source_hashes"]==source_hashes(),"scope or source")
    cases=d["cases"]
    for name,mode,witness in (("positive",1,0xa500004c),("repeat",1,0xa500004c),("denied",2,0x200)):
        row=cases[name]["row"]
        require(row["mode"]==mode and row["witness"]==witness and row["cpl3_cs"]==0x23
                and row["debug"]=="KGURT" and row["ack"]==288 and row["iommu_cleared"]
                and row["bme_off"] and row["user_dma_mmio_unmapped"],name)
        require(len(row["dma_ptes"])==14 and (row["dma_ptes"][10]==0)==(mode==2),"permissions")
        require(all(t[0]=="00:06.0" and (not t[2] or IOVA<=t[1]<IOVA+ARENA and
              t[2]==row["arena_pa"]+((t[1]-IOVA)&~(PAGE-1))) for t in row["translations"]),"translation receipt")
        if mode==1:require(not row["faults"] and len(row["frames"])==2,"positive capture")
        else:require(row["faults"] and all(not any(bytes.fromhex(x)) for x in row["frames"]),"negative capture")
        require(0<cases[name]["supervisor_rx_bytes"]<=4096,"supervisor budget")
    require(cases["positive"]==cases["repeat"],"repeat differs")
    print("RED VIRTIO LIVE: real ARP RX/TX, DMA confinement and revocation; positive repeated, negative verified.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",type=int,choices=(1,2),help="single diagnostic; not recorded")
    p.add_argument("--review",action="store_true")
    a=p.parse_args()
    if a.review:return validate_report(json.loads(REPORT.read_bytes()))
    where=Path(tempfile.mkdtemp(prefix="red-virtio-live-",dir=ROOT/"build/host"))
    print(where,flush=True)
    segs,ul=app(where/"app")
    cases={}
    choices=(("diagnostic",a.mode),) if a.mode else (("positive",1),("repeat",1),("denied",2))
    for name,mode in choices:
        raw,l,entries,code,ops=envelope(where/(name+"-image"),segs,mode)
        row=b.boot(where/("red-virtio-live-"+name),raw,lambda m,c,p:inspect(m,c,p,l,entries,ul,mode),configure_machine=machine)
        cases[name]=dict(supervisor_rx_bytes=code,ops=ops,image_sha256=sha256(raw),row=row)
    if a.mode:
        print(json.dumps(cases,indent=2),flush=True);return
    result=dict(state="qemu",metal=False,network_external=False,nic_traffic=True,
        ring0_integrated_bytes_added=0,arena_bytes=ARENA,source_hashes=source_hashes(),cases=cases)
    validate_report(result)
    if REPORT.exists():require(json.loads(REPORT.read_bytes())==result,"previous evidence differs")
    REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")

if __name__=="__main__":
    main()
