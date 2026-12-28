"""Q35 route-only lab: one synthetic relay, failed relay, direct local canary."""
import argparse
import json
import re
import socket
import struct
import tempfile
import threading
import time
from pathlib import Path

from tools.network import red_guest as b, red_virtio_live as lab, red_virtio_brave as http
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

V=lab.V;G=lab.G;T=http.T;R=Path("REDZ/routes")
REPORT=ROOT/"Reports/redz-routes-live.json";H=lab.H
RELAY_PORT=8443;CANARY_PORT=8444
CASES=(("relay",1,0xc1000004),("lost",3,0xc3000000),("direct",4,0xc4000000))

def app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release"
    deps=ROOT/T/"target/x86_64-unknown-none/release/deps"
    routes=ROOT/R/"target/x86_64-unknown-none/release"
    for crate in (V,T,R):
        run("cargo","build","--manifest-path",crate/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    ext=[]
    # bmo-redz is shared by the route model and not the TCP library here.
    # Pin the transitive REDZ instance used by routes, plus transport smoltcp.
    for name,dir in (("bmo_redz",routes/"deps"),("bmo_redz_layers",routes/"deps"),("smoltcp",deps)):
        found=list(dir.glob("lib"+name+"-*.rlib"));require(len(found)==1,"unique crate "+name)
        ext.extend(("--extern",f"{name}={found[0]}"))
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_routes_live",
        "--crate-type","staticlib","--extern",f"bmo_red_virtio={target/'libbmo_red_virtio.rlib'}",
        "--extern",f"bmo_redz_routes={routes/'libbmo_redz_routes.rlib'}",*ext,
        "-L",f"dependency={deps}","-L",f"dependency={routes/'deps'}","-o",archive,G/"routes_live.rs")
    stub=folder/"entry.o";elf=folder/"guest.elf"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,b.APP+"entry.asm")
    run(LLVM/"ld.lld.exe","-T",b.APP+"app.ld","-z","max-page-size=4096","--build-id=none","--gc-sections","-o",elf,stub,archive)
    raw=elf.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,b.VIRTUAL[0],64)
            and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=b.PH.unpack_from(raw,64+i*b.PH.size)
        require((kind,f,va,pa,align)==(1,flags,b.VIRTUAL[i],b.VIRTUAL[i],PAGE) and off%PAGE==0 and
                0<files<=mem and va+b.pages(mem)*PAGE<=b.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segment")
        segs.append((raw[off:off+files],mem))
    return segs,b.symbols(elf)

def machine(args,name,bridge,mode):
    out=lab.machine(args,name,bridge)
    if mode==1:
        idx=out.index("user,id=red,restrict=on")
        out[idx]+=f",guestfwd=tcp:10.0.2.100:443-tcp:127.0.0.1:{RELAY_PORT}"
    # No hostfwd, no default route, no external endpoints.
    return out

def relay_worker(listener,result):
    try:
        listener.settimeout(10)
        connection,_=listener.accept()
        with connection:
            connection.settimeout(5);data=connection.recv(4)
            if data==b"BMO!":connection.sendall(b"ACK!")
            result["payload"]=data.hex()
    except OSError as err:result["error"]=str(err)

def inspect(m,case,proc,l,ul,entries,witness,mode):
    until=time.monotonic()+15
    while time.monotonic()<until:
        regs=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in regs and "CPL=0" in regs:break
        time.sleep(.02)
    else:raise ValueError("not halted")
    debug=(case/"debug.log").read_text()
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
    def grab(pa,n,name):
        require(0<pa<pa+n<=b.RAM,"range")
        m.command("pmemsave",val=pa,size=n,filename=name);data=(case/name).read_bytes()
        require(len(data)==n,"read");return data
    value=struct.unpack("<Q",grab(base+l["guest_data"]+ul["red_witness"]-b.VIRTUAL[2],8,"witness.bin"))[0]
    print("witness",hex(value),debug,flush=True)
    require(value==witness and debug=="KGURT" and m.memory(H+l["nic_phase"])==4 and
        m.memory(H+l["seen_cs"])==0x23 and m.memory(H+l["seen_rip"])==ul["red_done"],"CPL3 route witness")
    require(not m.memory(H+l["final_command"])&4 and m.memory(H+l["last_ack"])==288,"revoke")
    require(not any(grab(base+l["nic_dte"],2*PAGE,"dte.bin")) and not any(grab(base+l["nic_pt"],PAGE,"iopt.bin")),"DMA residual")
    tbl=grab(base+l["guest_pts"],48*PAGE,"user-tables.bin")
    want={}
    for (va,n,flag),tag in zip(entries[:-1],b.PAYLOAD):
        for p in range(n):want[va//PAGE+p]=(base+l[tag]+p*PAGE)|flag
    require(all(pte&~0x60==want.get(i,0) for i,(pte,) in enumerate(struct.iter_unpack("<Q",tbl))),"user PTE")
    trace=(case/"trace").read_text()
    require("amdvi_page_fault " not in trace,"DMA fault")
    trans=[(rid,int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace)]
    require(trans and all(rid=="00:06.0" and lab.IOVA<=io<lab.IOVA+lab.ARENA and
        pa==base+l["nic_arena"]+((io-lab.IOVA)&~(PAGE-1)) for rid,io,pa in trans),"DMA")
    frames=lab.pcap(case/"ethernet.pcap");outgoing=[];payload=[]
    for f in frames:
        if len(f)<54 or f[12:14]!=b"\x08\x00" or f[23]!=6:continue
        h=(f[14]&15)*4;off=14+h;total=int.from_bytes(f[16:18],"big");th=(f[off+12]>>4)*4
        require(h>=20 and th>=20 and 14+total<=len(f) and off+th<=14+total,"TCP")
        if f[26:30]==bytes([10,0,2,15]):
            endpoint=list(f[30:34])+[int.from_bytes(f[off+2:off+4],"big")]
            outgoing.append(endpoint)
            data=f[off+th:14+total]
            if data:payload.append(data.hex())
    want_ep=[10,0,2,2,CANARY_PORT] if mode==4 else [10,0,2,100,443]
    require(all(x==want_ep for x in outgoing),"unexpected route")
    if mode==1:require("424d4f21" in payload and outgoing,"relay payload")
    else:require(not payload,"leaked payload")
    if mode==4:require(outgoing,"direct SYN attempt not exercised")
    return dict(witness=value,cpl3_cs=0x23,debug=debug,bme_off=True,dma_cleared=True,
        virtual_outbound_endpoints=outgoing,payloads=payload,iommu_translations=len(trans),external_network=False)

def hashes():
    result=lab.source_hashes()
    for p in (R/"Cargo.toml",R/"Cargo.lock",R/"src/lib.rs",R/"tests/contract.rs",G/"routes_live.rs",G/"net_device.rs",
        Path("tools/network/red_routes_live.py")):
        result[p.as_posix()]=sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
    for p in sorted((ROOT/"REDZ/layers/src").glob("*.rs")):
        result[p.relative_to(ROOT).as_posix()]=sha256(p.read_bytes().replace(b"\r\n",b"\n"))
    return result

def review(d):
    require(d["state"]=="qemu" and not d["external_network"] and not d["ip_hidden_proven"] and not d["metal"] and
        d["source_hashes"]==hashes(),"scope/source")
    for name,mode,witness in CASES:
        r=d["cases"][name]
        require(r["witness"]==witness and r["debug"]=="KGURT" and r["cpl3_cs"]==0x23 and r["dma_cleared"] and
            not r["canary_accepted"],name)
        if mode==1:require(r["relay"]["payload"]=="424d4f21","known relay")
        else:require(not r["payloads"],"no payload")
    print("REDZ routes: local synthetic relay only; failure blocks, direct bypass canary unreachable.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review(json.loads(REPORT.read_bytes()))
    require(not REPORT.exists(),"evidence exists")
    where=Path(tempfile.mkdtemp(prefix="red-routes-live-",dir=ROOT/"build/host"))
    segs,ul=app(where/"app");cases={}
    for name,mode,witness in CASES:
        raw,l,entries,code,_=lab.envelope(where/(name+"-image"),segs,mode)
        record={}
        with socket.socket() as relay,socket.socket() as canary:
            relay.bind(("127.0.0.1",RELAY_PORT));relay.listen(1)
            canary.bind(("127.0.0.1",CANARY_PORT));canary.listen(1);canary.setblocking(False)
            worker=None
            if mode==1:
                worker=threading.Thread(target=relay_worker,args=(relay,record),daemon=True);worker.start()
            row=b.boot(where/("red-virtio-live-routes-"+name),raw,
                lambda m,c,p:inspect(m,c,p,l,ul,entries,witness,mode),
                configure_machine=lambda a,n,b:machine(a,n,b,mode))
            accepted=False
            try:
                conn,_=canary.accept();accepted=True;conn.close()
            except BlockingIOError:pass
            if worker:worker.join(timeout=2)
            require(not accepted,"direct host canary connected")
        row.update(canary_accepted=accepted,relay=record)
        cases[name]=row
        print(name,row,flush=True)
    result=dict(state="qemu",metal=False,external_network=False,ip_hidden_proven=False,ring0_integrated_bytes_added=0,
        cases=cases,source_hashes=hashes())
    review(result);REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")

if __name__=="__main__":main()
