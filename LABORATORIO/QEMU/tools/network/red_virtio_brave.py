"""Brave HOST loopback -> QEMU VirtIO -> CPL3 smoltcp + Rust + REDZ HTTP."""
import argparse
import json
import re
import socket
import struct
import tempfile
import time
from pathlib import Path

from tools.network import red_guest as b, red_virtio_live as lab, red_brave_host as brave, red_tcp_guest as tcp
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

V=lab.V
G=lab.G
T=Path("ring3/network/transport")
REPORT=ROOT/"Reports/red-virtio-brave.json"
SCREEN=ROOT/"Reports/red-virtio-brave.png"
H=lab.H
PAYLOAD=b" BMO-X2_R / RED MAESTRO\nRust + REDZ: autorizado\n"

def app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release"
    deps=ROOT/T/"target/x86_64-unknown-none/release/deps"
    for crate in (V,T):
        run("cargo","build","--manifest-path",crate/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    lib=target/"libbmo_red_virtio.rlib"; archive=folder/"guest.a"
    flags=[]
    for name in ("bmo_red_transport","bmo_redz","smoltcp"):
        found=list(deps.glob("lib"+name+"-*.rlib"));require(len(found)==1,"unique crate "+name)
        flags.extend(("--extern",f"{name}={found[0]}"))
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_virtio_brave",
        "--crate-type","staticlib","--extern",f"bmo_red_virtio={lib}",*flags,"-L",f"dependency={deps}",
        "-o",archive,G/"http_live.rs")
    stub=folder/"entry.o";elf=folder/"guest.elf"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,b.APP+"entry.asm")
    run(LLVM/"ld.lld.exe","-T",b.APP+"app.ld","-z","max-page-size=4096","--build-id=none","--gc-sections","-o",elf,stub,archive)
    raw=elf.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,b.VIRTUAL[0],64)
        and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF user")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=b.PH.unpack_from(raw,64+i*b.PH.size)
        require((kind,f,va,pa,align)==(1,flags,b.VIRTUAL[i],b.VIRTUAL[i],PAGE) and off%PAGE==0
            and 0<files<=mem and va+b.pages(mem)*PAGE<=b.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segment")
        segs.append((raw[off:off+files],mem))
    l=b.symbols(elf)
    require(l["red_entry"]==b.VIRTUAL[0] and b.VIRTUAL[0]<=l["red_done"]<b.VIRTUAL[0]+len(segs[0][0])
          and b.VIRTUAL[2]<=l["red_witness"]<=b.VIRTUAL[2]+len(segs[2][0])-8,"symbols")
    require(segs[0][0][l["red_done"]-b.VIRTUAL[0]:l["red_done"]-b.VIRTUAL[0]+2]==b"\x0f\x0b","UD2")
    for symbol in ("NET_READY","NET_COUNTS"):
        require(b.VIRTUAL[2]<=l[symbol]<=b.VIRTUAL[2]+segs[2][1]-8,symbol)
    return segs,l

def machine(args,name,bridge):
    require(not bridge and name.startswith("red-virtio-live"),"isolated")
    result=lab.machine(args,name,bridge)
    idx=result.index("user,id=red,restrict=on")
    result[idx]+=",hostfwd=tcp:127.0.0.1:8080-10.0.2.15:8080"
    return result

def capture_tcp(frames):
    server=bytes([10,0,2,15])
    client=bytes([10,0,2,2])
    outgoing={};incoming={};tcp_count=0
    for f in frames:
        if len(f)<54 or f[12:14]!=b"\x08\x00" or f[23]!=6:continue
        h=(f[14]&15)*4
        tot=int.from_bytes(f[16:18],"big")
        off=14+h
        th=(f[off+12]>>4)*4
        require(h>=20 and th>=20 and 14+tot<=len(f) and off+th<=14+tot,"TCP frame")
        src,dst=f[26:30],f[30:34]
        sport,dport=struct.unpack_from(">HH",f,off)
        if src==server and dst==client and sport==8080:target=outgoing
        elif src==client and dst==server and dport==8080:target=incoming
        else:raise ValueError("unexpected TCP endpoint")
        tcp_count+=1
        seq=int.from_bytes(f[off+4:off+8],"big")
        data=f[off+th:14+tot]
        for i,x in enumerate(data):
            pos=seq+i
            require(pos not in target or target[pos]==x,"TCP payload conflict")
            target[pos]=x
    def assemble(parts):
        if not parts:return b""
        low=min(parts);high=max(parts)
        require(high-low+1==len(parts) and len(parts)<=4096,"TCP noncontiguous/limit")
        return bytes(parts[i] for i in range(low,high+1))
    return assemble(incoming),assemble(outgoing),tcp_count

def inspect(m,case,proc,l,entries,ul,mode,use_browser):
    ready_deadline=time.monotonic()+15
    while time.monotonic()<ready_deadline:
        try:
            if m.memory(ul["NET_READY"])==0x5245445a:break
        except (ValueError,TypeError):pass
        require(proc.poll() is None,"QEMU exited before ready")
        time.sleep(.02)
    else:raise ValueError("guest server not ready")
    positive=mode==1
    if use_browser:
        status,dom,error=brave.browser(brave.brave_path(),case,positive)
        (case/"dom.txt").write_text(dom,"utf8")
        print("Brave",status,error,flush=True)
    else:
        with socket.create_connection(("127.0.0.1",8080),timeout=10) as s:
            s.settimeout(10)
            target=b"/invalid" if mode==4 else b"/"
            request=b"GET "+target+b" HTTP/1.1\r\nHost: bmo.test:8080\r\nConnection: close\r\n\r\n"
            for at in range(0,len(request),11):
                s.sendall(request[at:at+11]);time.sleep(.02)
            data=bytearray()
            while True:
                part=s.recv(4096)
                if not part:break
                data.extend(part)
        status=200 if data.startswith(b"HTTP/1.1 200") else None
        dom=data.decode("ascii",errors="replace");error=""
        print("socket",status,repr(dom),flush=True)
    until=time.monotonic()+15
    while time.monotonic()<until:
        regs=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in regs and "CPL=0" in regs:break
        time.sleep(.02)
    else:raise ValueError("guest did not retire")
    debug=(case/"debug.log").read_text("ascii")
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
    def grab(pa,n,name):
        require(0<pa<pa+n<=b.RAM,"range")
        m.command("pmemsave",val=pa,size=n,filename=name)
        data=(case/name).read_bytes();require(len(data)==n,"read");return data
    def user_value(name):
        return struct.unpack("<Q",grab(base+l["guest_data"]+ul[name]-b.VIRTUAL[2],8,name+".bin"))[0]
    witness=user_value("red_witness");counts=user_value("NET_COUNTS")
    print("witness",hex(witness),"counts",hex(counts),"debug",debug,flush=True)
    require(debug=="KGURT" and m.memory(H+l["nic_phase"])==4,"guardian did not finish")
    require(m.memory(H+l["seen_cs"])==0x23 and m.memory(H+l["seen_rip"])==ul["red_done"],"CPL3")
    require(m.memory(H+l["granted_command"])&4 and not m.memory(H+l["final_command"])&4 and
            m.memory(H+l["last_ack"])==288,"DMA revoke")
    require(witness==(0xb1000068 if positive else (0xb3000000 if mode==4 else 0xb2000000)),"HTTP witness")
    require((counts>>32)>0 and ((counts>>16)&0xffff)>0 and (counts&0xffff)>0,"frames & fragments")
    tbl=grab(base+l["guest_pts"],48*PAGE,"user-tables.bin")
    wanted={}
    for (va,n,flag),tag in zip(entries[:-1],b.PAYLOAD):
        for p in range(n):wanted[va//PAGE+p]=(base+l[tag]+p*PAGE)|flag
    for i,(pte,) in enumerate(struct.iter_unpack("<Q",tbl)):
        require(pte&~0x60==wanted.get(i,0),"user PTE")
    high=grab(base+l["paging_pt"],PAGE,"supervisor.bin")
    require(all(pte&4==0 for pte, in struct.iter_unpack("<Q",high)),"supervisor alias")
    pd=grab(base+l["client_pd"],PAGE,"user-pd.bin")
    require(struct.unpack_from("<Q",pd,3*8)[0]==0,"MMIO PDE")
    require(not any(grab(base+l["nic_dte"],2*PAGE,"dte.bin")) and
            not any(grab(base+l["nic_pt"],PAGE,"iopt.bin")),"DMA residual")
    receipt=grab(base+l["nic_ack"],PAGE,"receipt.bin")
    dte=struct.unpack_from("<4Q",receipt,0x100)
    require(dte==((3<<61)|(base+l["nic_pt"])|0x203,1,0,0),"DTE")
    rights=[1,1,3,1,1,3,2,2,2,2,1,1,1,1]
    leaves=struct.unpack_from("<14Q",receipt,0x200)
    require(leaves==tuple((r<<61)|(base+l["nic_arena"]+i*PAGE)|1 for i,r in enumerate(rights)),"DMA rights")
    trace=(case/"trace").read_text()
    require(not re.findall(r"amdvi_page_fault ",trace),"unexpected IOMMU fault")
    translations=[(rid,int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace)]
    require(translations and all(rid=="00:06.0" and
        lab.IOVA<=io<lab.IOVA+lab.ARENA and pa==base+l["nic_arena"]+((io-lab.IOVA)&~(PAGE-1))
        for rid,io,pa in translations),"DMA escaped")
    waits=list(re.finditer(r"amdvi_completion_wait .*?address (0x\w+) and store data (0x\w+)",trace))
    require([(int(q[1],16),int(q[2],16)) for q in waits]==[(base+l["nic_ack"],32),(base+l["nic_ack"],288)],"DMA ack")
    request,response,tcp_count=capture_tcp(lab.pcap(case/"ethernet.pcap"))
    print("request",len(request),"response",len(response),"TCP",tcp_count,"DMA",len(translations),flush=True)
    require(request.startswith(b"GET /invalid HTTP/1.1\r\n" if mode==4 else b"GET / HTTP/1.1\r\n") and b"Host: bmo.test:8080" in request and tcp_count>=5,"wire request")
    if positive:
        require(status==200 and "Rust + REDZ: autorizado" in dom and response.startswith(b"HTTP/1.1 200") and
            response.endswith(PAYLOAD) and len(response)==104,"wire response")
        if use_browser:require((case/"brave.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),"capture")
    else:require(status is None and not response and "Rust + REDZ: autorizado" not in dom,"denied app payload")
    return dict(http_status=status,witness=witness,cpl3_cs=0x23,debug=debug,rx=counts>>32,
        tx=(counts>>16)&0xffff,fragments=counts&0xffff,request_bytes=len(request),response_bytes=len(response),
        wire_request_sha256=sha256(request),wire_response_hex=response.hex(),tcp_frames=tcp_count,
        iommu_translations=len(translations),iommu_faults=0,bme_off=True,retired_cpu_dma_mmio=True,
        dma_cleared=True,ack=288,dom_contains_redz="Rust + REDZ: autorizado" in dom,browser_error=error)

def source_hashes():
    rows=lab.source_hashes()
    rows.update(tcp.hashes())
    for p in (G/"net_device.rs",G/"http_live.rs",Path("tools/network/red_virtio_brave.py"),Path("tools/network/red_brave_host.py")):
        rows[p.as_posix()]=sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
    return rows

def review(d):
    require(d["state"]=="qemu" and not d["metal"] and not d["external_network"] and
        d["loopback_only"] and not d["host_http_server"] and d["source_hashes"]==source_hashes(),"scope / sources")
    require(sha256(SCREEN.read_bytes())==d["screenshot_sha256"],"screenshot")
    for name,w,resp in (("brave_allow",0xb1000068,104),("brave_deny",0xb2000000,0),
                         ("split_socket",0xb1000068,104),("invalid_route",0xb3000000,0)):
        row=d["cases"][name]["result"]
        require(row["witness"]==w and row["response_bytes"]==resp and row["cpl3_cs"]==0x23 and
            row["iommu_faults"]==0 and row["dma_cleared"] and row["bme_off"] and
            row["retired_cpu_dma_mmio"] and row["ack"]==288,name)
        require((row["http_status"]==200)==bool(resp) and len(bytes.fromhex(row["wire_response_hex"]))==resp,name+" wire")
    require(d["cases"]["split_socket"]["result"]["fragments"]>=2,"fragmentation")
    require(d["cases"]["brave_allow"]["result"]["dom_contains_redz"] and
            "ERR_EMPTY_RESPONSE" in d["cases"]["brave_deny"]["result"]["browser_error"],"Brave")
    print("Brave real -> QEMU NIC -> Rust+REDZ: HTTP 200, zero egress payload when denied; split request and invalid route.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--socket",action="store_true",help="diagnostic using loopback TCP client")
    p.add_argument("--mode",type=int,choices=(1,3,4),help="single diagnostic mode; not recorded")
    p.add_argument("--review",action="store_true")
    a=p.parse_args()
    if a.review:return review(json.loads(REPORT.read_bytes()))
    diagnostic=a.socket or a.mode is not None
    if not diagnostic:require(not REPORT.exists() and not SCREEN.exists(),"evidence exists")
    where=Path(tempfile.mkdtemp(prefix="red-virtio-brave-",dir=ROOT/"build/host"))
    print(where,flush=True)
    segs,ul=app(where/"app")
    cases={}
    suite=(("diagnostic",a.mode or 1,not a.socket),) if diagnostic else (
        ("brave_allow",1,True),("brave_deny",3,True),("split_socket",1,False),("invalid_route",4,False))
    for name,mode,use_browser in suite:
        with socket.socket() as listener:listener.bind(("127.0.0.1",8080))
        raw,l,entries,code,ops=lab.envelope(where/(name+"-image"),segs,mode)
        folder=where/("red-virtio-live-"+name)
        row=b.boot(folder,raw,
            lambda m,c,p:inspect(m,c,p,l,entries,ul,mode,use_browser),configure_machine=machine)
        cases[name]=dict(image_sha256=sha256(raw),supervisor_rx_bytes=code,browser=use_browser,result=row)
        if name=="brave_allow":SCREEN.write_bytes((folder/"brave.png").read_bytes())
    if diagnostic:print(json.dumps(cases,indent=2),flush=True);return
    result=dict(state="qemu",metal=False,external_network=False,loopback_only=True,host_http_server=False,
        browser="Brave headless on HOST; guest HTTP response",url=brave.URL,screenshot_sha256=sha256(SCREEN.read_bytes()),
        source_hashes=source_hashes(),cases=cases)
    review(result)
    REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")

if __name__=="__main__":
    main()
