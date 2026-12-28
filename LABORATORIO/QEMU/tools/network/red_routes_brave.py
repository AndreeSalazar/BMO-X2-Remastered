"""Actual Brave denied by remote-only REDZ route. No external network."""
import argparse
import json
import re
import select
import socket
import struct
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, Error as BrowserError
from tools.network import red_guest as b, red_virtio_live as lab, red_virtio_brave as http, red_routes_live as routes
from tools.network.red_brave_host import brave_path
from tools.platform.platform_contract import ROOT,LLVM,PAGE,require,run,sha256

V=lab.V;G=lab.G;T=http.T;R=Path("REDZ/routes");P=Path("ring3/network/tunnel");H=lab.H
REPORT=ROOT/"Reports/redz-routes-brave.json";SCREEN=ROOT/"Reports/redz-routes-brave.png"
DENIED=b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"

def app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release";deps=ROOT/T/"target/x86_64-unknown-none/release/deps"
    rt=ROOT/R/"target/x86_64-unknown-none/release";tt=ROOT/P/"target/x86_64-unknown-none/release"
    for crate in (V,T,R,P):
        run("cargo","build","--manifest-path",crate/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    ext=[]
    for name,d in (("bmo_redz",rt/"deps"),("bmo_redz_layers",rt/"deps"),("smoltcp",deps)):
        found=list(d.glob("lib"+name+"-*.rlib"));require(len(found)==1,"unique crate "+name)
        ext.extend(("--extern",f"{name}={found[0]}"))
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_routes_brave",
        "--crate-type","staticlib","--extern",f"bmo_red_virtio={target/'libbmo_red_virtio.rlib'}",
        "--extern",f"bmo_redz_routes={rt/'libbmo_redz_routes.rlib'}","--extern",f"bmo_red_tunnel={tt/'libbmo_red_tunnel.rlib'}",
        *ext,"-L",f"dependency={deps}","-L",f"dependency={rt/'deps'}","-L",f"dependency={tt/'deps'}",
        "-o",archive,G/"routes_brave.rs")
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

def browser(case):
    counters=dict(rejected=0,forwarded=0)
    stop=threading.Event();lock=threading.Lock();workers=[]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0));listener.listen(8);listener.settimeout(.2)
        def handle(client):
            try:
                with client:
                    client.settimeout(4);header=bytearray()
                    while b"\r\n\r\n" not in header and len(header)<4096:
                        part=client.recv(1)
                        if not part:return
                        header.extend(part)
                    with lock:
                        allowed=header.startswith(b"CONNECT www.youtube.com:443 HTTP/1.1\r\n") and counters["forwarded"]==0
                        if allowed:counters["forwarded"]+=1
                        else:counters["rejected"]+=1
                    if not allowed:
                        client.sendall(DENIED);return
                    # Forward the request and actual guest's response. No host
                    # success or fabricated response for the authorized origin.
                    with socket.create_connection(("127.0.0.1",8080),timeout=5) as guest:
                        guest.sendall(header);guest.settimeout(8)
                        while True:
                            data=guest.recv(4096)
                            if not data:return
                            client.sendall(data)
            except OSError:return
        def accept():
            while not stop.is_set():
                try:c,_=listener.accept()
                except TimeoutError:continue
                except OSError:return
                if len(workers)>=16:c.close();continue
                w=threading.Thread(target=handle,args=(c,),daemon=True);workers.append(w);w.start()
        acceptor=threading.Thread(target=accept,daemon=True);acceptor.start()
        flag=["--disable-background-networking","--disable-component-update","--disable-sync","--disable-extensions",
              "--no-first-run","--no-default-browser-check","--disable-quic","--disable-gpu"]
        try:
            with sync_playwright() as pw:
                brave=pw.chromium.launch(executable_path=str(brave_path()),headless=True,args=flag,
                    proxy={"server":f"http://127.0.0.1:{listener.getsockname()[1]}"},timeout=15000)
                try:
                    ctx=brave.new_context(viewport={"width":1150,"height":800})
                    ctx.route("**/*",lambda r:r.continue_() if r.request.url=="https://www.youtube.com/" else r.abort())
                    page=ctx.new_page()
                    try:
                        response=page.goto("https://www.youtube.com/",wait_until="domcontentloaded",timeout=10000)
                        raise ValueError(f"unexpected browser success {response}")
                    except BrowserError as e:
                        error=str(e);require("ERR_TUNNEL_CONNECTION_FAILED" in error or "ERR_PROXY_CONNECTION_FAILED" in error,error)
                        page.screenshot(path=str(case/"blocked.png"),timeout=5000)
                        result=dict(error=error,url="https://www.youtube.com/",browser="Brave",screenshot_sha256=sha256((case/"blocked.png").read_bytes()))
                finally:brave.close()
        finally:
            stop.set();acceptor.join(timeout=1)
            for w in workers:w.join(timeout=.5)
    require(counters["forwarded"]==1,"no request through BMO")
    result["prefilter"]=counters
    return result

def inspect(m,case,proc,l,ul,entries):
    until=time.monotonic()+15
    while time.monotonic()<until:
        try:
            if m.memory(ul["NET_READY"])==0x5245445a:break
        except (ValueError,TypeError):pass
        time.sleep(.02)
    else:raise ValueError("not ready")
    result=browser(case)
    print("Browser",result,flush=True)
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
    require(value==(0xd1000000|len(DENIED)) and debug=="KGURT" and m.memory(H+l["nic_phase"])==4 and
        m.memory(H+l["seen_cs"])==0x23 and m.memory(H+l["seen_rip"])==ul["red_done"],"route denial witness")
    require(not m.memory(H+l["final_command"])&4 and m.memory(H+l["last_ack"])==288,"revoke")
    require(not any(grab(base+l["nic_dte"],2*PAGE,"dte.bin")) and not any(grab(base+l["nic_pt"],PAGE,"iopt.bin")),"DMA residual")
    tbl=grab(base+l["guest_pts"],48*PAGE,"user-tables.bin")
    want={}
    for (va,n,flag),tag in zip(entries[:-1],b.PAYLOAD):
        for p in range(n):want[va//PAGE+p]=(base+l[tag]+p*PAGE)|flag
    require(all(pte&~0x60==want.get(i,0) for i,(pte,) in enumerate(struct.iter_unpack("<Q",tbl))),"user PTE")
    trace=(case/"trace").read_text()
    require("amdvi_page_fault " not in trace,"DMA fault")
    request,response,packets=http.capture_tcp(lab.pcap(case/"ethernet.pcap"))
    # capture_tcp rejects every TCP endpoint other than guest server+host peer.
    require(request.startswith(b"CONNECT www.youtube.com:443 HTTP/1.1\r\n") and response==DENIED,"guest did not deny request")
    result.update(witness=value,cpl3_cs=0x23,debug=debug,bme_off=True,dma_cleared=True,
        external_network=False,only_loopback=True,http_connect_response=403,wire_request_sha256=sha256(request),
        wire_response_sha256=sha256(response),tcp_frames=packets)
    return result

def hashes():
    rows=routes.hashes()
    for p in (G/"routes_brave.rs",Path("tools/network/red_routes_brave.py"),P/"src/lib.rs"):
        rows[p.as_posix()]=sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
    return rows

def review(d):
    require(d["source_hashes"]==hashes() and d["state"]=="qemu" and not d["metal"] and not d["external_network"],"scope")
    r=d["result"]
    require(r["http_connect_response"]==403 and r["witness"]==(0xd1000000|len(DENIED)) and
        r["debug"]=="KGURT" and r["cpl3_cs"]==0x23 and r["dma_cleared"] and r["only_loopback"]
        and r["screenshot_sha256"]==sha256(SCREEN.read_bytes()),"proof")
    print("Brave: BMO refused YouTube CONNECT 403; no external or direct connection.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review(json.loads(REPORT.read_bytes()))
    require(not REPORT.exists() and not SCREEN.exists(),"evidence exists")
    with socket.socket() as check:check.bind(("127.0.0.1",8080))
    where=Path(tempfile.mkdtemp(prefix="red-routes-brave-",dir=ROOT/"build/host"));print(where,flush=True)
    segs,ul=app(where/"app")
    raw,l,entries,code,_=lab.envelope(where/"image",segs,1)
    case=where/"red-virtio-live-brave-deny"
    row=b.boot(case,raw,lambda m,c,p:inspect(m,c,p,l,ul,entries),configure_machine=http.machine)
    SCREEN.write_bytes((case/"blocked.png").read_bytes())
    d=dict(state="qemu",metal=False,external_network=False,ring0_integrated_bytes_added=0,source_hashes=hashes(),result=row)
    review(d);REPORT.write_text(json.dumps(d,indent=2)+"\n","ascii")

if __name__=="__main__":main()
