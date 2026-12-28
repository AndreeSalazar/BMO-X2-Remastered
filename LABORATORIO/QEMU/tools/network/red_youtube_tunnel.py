"""Restricted QoS TLS tunnel, QEMU guestfwd only: TLS lab/YouTube origin."""
import argparse
import datetime
import ipaddress
import http.client as http_client
import json
import re
import select
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from tools.network import red_guest as b, red_virtio_live as lab, red_virtio_brave as http
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256
from tools.network.red_brave_host import brave_path
from playwright.sync_api import sync_playwright

V=lab.V;G=lab.G;T=http.T;P=Path("ring3/network/tunnel")
TARGET="www.youtube.com"
PORT=8443
H=lab.H
OK=b"HTTP/1.1 200 Connection Established\r\n\r\n"

def app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release"
    deps=ROOT/T/"target/x86_64-unknown-none/release/deps"
    tunnel=ROOT/P/"target/x86_64-unknown-none/release"
    artifacts={}
    for crate in (V,T,P):
        output=run("cargo","build","--manifest-path",crate/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline","--message-format=json")
        if crate==T:
            for line in output.splitlines():
                row=json.loads(line)
                if row.get("reason")!="compiler-artifact":continue
                name=row["target"]["name"]
                if name not in ("bmo_redz","smoltcp"):continue
                paths=[Path(f).resolve() for f in row["filenames"] if f.endswith(".rlib")]
                require(len(paths)==1 and paths[0].parent==deps.resolve() and paths[0].is_file(),"cargo artifact")
                require(name not in artifacts or artifacts[name]==paths[0],"duplicate artifact from cargo")
                artifacts[name]=paths[0]
    require(set(artifacts)=={"bmo_redz","smoltcp"},"required build artifacts")
    ext=[]
    for name in ("bmo_redz","smoltcp"):
        ext.extend(("--extern",f"{name}={artifacts[name]}"))
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_virtio_tunnel",
        "--crate-type","staticlib","--extern",f"bmo_red_virtio={target/'libbmo_red_virtio.rlib'}",
        "--extern",f"bmo_red_tunnel={tunnel/'libbmo_red_tunnel.rlib'}",*ext,"-L",f"dependency={deps}",
        "-L",f"dependency={tunnel/'deps'}","-o",archive,G/"tunnel_live.rs")
    stub=folder/"entry.o";elf=folder/"guest.elf"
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

def machine(args,name,bridge):
    out=http.machine(args,name,bridge)
    idx=next(i for i,v in enumerate(out) if isinstance(v,str) and v.startswith("user,id=red,restrict=on,hostfwd="))
    out[idx]+=f",guestfwd=tcp:10.0.2.100:443-tcp:127.0.0.1:{PORT}"
    return out

def cert(folder):
    openssl=Path("C:/Program Files/Git/usr/bin/openssl.exe")
    require(openssl.exists(),"OpenSSL missing")
    crt=folder/"lab.crt";key=folder/"lab.key"
    subprocess.run([str(openssl),"req","-x509","-newkey","rsa:2048","-nodes","-keyout",str(key),"-out",str(crt),
        "-days","1","-subj","/CN="+TARGET,"-addext","subjectAltName=DNS:"+TARGET],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return crt,key

def read_header(s):
    data=bytearray()
    while b"\r\n\r\n" not in data:
        part=s.recv(1)
        require(part and len(data)<8192,"header incomplete")
        data.extend(part)
    return bytes(data)

def origin_relay(listener,external,crt,key,record):
    try:
        listener.settimeout(20)
        link,_=listener.accept()
        with link:
            link.settimeout(20)
            if not external:
                ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(crt,key)
                with ctx.wrap_socket(link,server_side=True) as tls:
                    received=read_header(tls)
                    require(received.startswith(b"GET / HTTP/1.1"),"local TLS request")
                    body=b"TLS LAB through BMO REDZ"
                    tls.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: "+str(len(body)).encode()+b"\r\nConnection: close\r\n\r\n"+body)
                    record.update(tls=tls.version(),request_bytes=len(received),response_body=body.decode(),connected=True)
                return
            # Do not dial until TLS payload actually crosses REDZ. Only this
            # fixed public target is eligible; no user-supplied relay address.
            initial=link.recv(4096)
            require(initial[:2]==b"\x16\x03","TLS ClientHello expected")
            addresses=socket.getaddrinfo(TARGET,443,socket.AF_INET,socket.SOCK_STREAM)
            public=[row[4][0] for row in addresses if ipaddress.ip_address(row[4][0]).is_global]
            require(public,"no public IPv4 for target")
            with socket.create_connection((public[0],443),timeout=10) as upstream:
                upstream.settimeout(10);upstream.sendall(initial)
                record.update(connected=True,endpoint=public[0],target=TARGET)
                record["egress"]=len(initial);record["ingress"]=0
                until=time.monotonic()+35
                while time.monotonic()<until:
                    ready,_,_=select.select([link,upstream],[],[],.2)
                    for src in ready:
                        chunk=src.recv(16384)
                        if not chunk:return
                        dst=upstream if src==link else link
                        field="egress" if src==link else "ingress"
                        record[field]+=len(chunk)
                        require(record["egress"]<=262144 and record["ingress"]<=1048576,"relay limit")
                        dst.sendall(chunk)
    except Exception as e:record["error"]=str(e)

def tls_client(external,crt):
    with socket.create_connection(("127.0.0.1",8080),timeout=15) as s:
        s.settimeout(15)
        s.sendall(b"CONNECT www.youtube.com:443 HTTP/1.1\r\nHost: www.youtube.com:443\r\n\r\n")
        require(read_header(s)==OK,"CONNECT not admitted")
        ctx=ssl.create_default_context() if external else ssl.create_default_context(cafile=str(crt))
        with ctx.wrap_socket(s,server_hostname=TARGET) as tls:
            # TLS validation remains enabled; local CA is test-only.
            path=b"/robots.txt" if external else b"/"
            tls.sendall(b"GET "+path+b" HTTP/1.1\r\nHost: www.youtube.com\r\nConnection: close\r\nUser-Agent: BMO-REDZ-test\r\n\r\n")
            response=http_client.HTTPResponse(tls)
            response.begin()
            require(response.status==200,"HTTPS status "+str(response.status))
            body=response.read(1048577)
            require(len(body)<=1048576,"client limit")
            if external:require(b"User-agent" in body or b"User-Agent" in body,"YouTube robots content")
            else:require(body==b"TLS LAB through BMO REDZ","local TLS payload")
            return dict(status=200,tls=tls.version(),peer_certificate=sha256(tls.getpeercert(binary_form=True)),
                bytes=len(body),body_sha256=sha256(body),host=TARGET,path=path.decode())

def browser_client(case,homepage):
    url="https://www.youtube.com/" if homepage else "https://www.youtube.com/robots.txt"
    flags=["--disable-gpu","--disable-background-networking","--disable-component-update","--disable-sync",
           "--disable-extensions","--no-first-run","--no-default-browser-check","--disable-breakpad",
           "--disable-quic","--metrics-recording-only","--disable-features=OptimizationHints,MediaRouter"]
    # This HOST pre-filter is ONLY to keep background browser requests from
    # consuming the single guest connection. It never generates a successful
    # CONNECT, never connects to Internet, and never sees plaintext TLS.
    counters=dict(rejected=0,forwarded=0)
    lock=threading.Lock();closed=threading.Event();workers=[]
    with socket.socket() as guard:
        guard.bind(("127.0.0.1",0));guard.listen(8);guard.settimeout(.2)
        def connection(client):
            try:
                with client:
                    client.settimeout(5);header=read_header(client)
                    with lock:
                        allowed=header.startswith(b"CONNECT www.youtube.com:443 HTTP/1.1\r\n") and counters["forwarded"]==0
                        if allowed:counters["forwarded"]+=1
                        else:counters["rejected"]+=1
                    if not allowed:
                        client.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                        return
                    with socket.create_connection(("127.0.0.1",8080),timeout=10) as guest:
                        guest.settimeout(10);guest.sendall(header)
                        client.settimeout(10);until=time.monotonic()+35
                        while time.monotonic()<until and not closed.is_set():
                            ready,_,_=select.select([client,guest],[],[],.2)
                            for src in ready:
                                data=src.recv(16384)
                                if not data:return
                                dst=guest if src==client else client;dst.sendall(data)
            except (OSError,ValueError):return
        def accept():
            while not closed.is_set():
                try:client,_=guard.accept()
                except TimeoutError:continue
                except OSError:return
                # Bound background connections; no forwarding other hosts.
                if len(workers)>=16:client.close();continue
                w=threading.Thread(target=connection,args=(client,),daemon=True);workers.append(w);w.start()
        acceptor=threading.Thread(target=accept,daemon=True);acceptor.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=str(brave_path()),headless=True,args=flags,
                    proxy={"server":f"http://127.0.0.1:{guard.getsockname()[1]}"},timeout=15000)
                try:
                    ctx=browser.new_context(viewport={"width":1200,"height":800},java_script_enabled=False)
                    def route(r):
                        if r.request.url==url:r.continue_()
                        else:r.abort()
                    ctx.route("**/*",route)
                    page=ctx.new_page()
                    response=page.goto(url,wait_until="domcontentloaded",timeout=20000)
                    require(response is not None and response.status==200,"YouTube HTTP status")
                    dom=page.content()
                    if not homepage:require("User-agent" in dom or "User-Agent" in dom,"YouTube robots")
                    page.screenshot(path=str(case/"youtube-brave.png"),timeout=10000)
                    result=dict(status=response.status,host=TARGET,path="/" if homepage else "/robots.txt",
                        browser="Brave",dom_sha256=sha256(dom.encode("utf8")),title=page.title(),
                        screenshot_sha256=sha256((case/"youtube-brave.png").read_bytes()))
                finally:browser.close()
        finally:
            closed.set();acceptor.join(timeout=1)
            for w in workers:w.join(timeout=.5)
    require(counters["forwarded"]==1,"no connection through guest")
    result["host_prefilter"]=counters
    return result

def inspect(m,case,proc,l,ul,mode,external,crt,record,browser=False,homepage=False):
    until=time.monotonic()+15
    while time.monotonic()<until:
        try:
            if m.memory(ul["NET_READY"])==0x5245445a:break
        except (TypeError,ValueError):pass
        time.sleep(.02)
    else:raise ValueError("not ready")
    if mode==3:
        with socket.create_connection(("127.0.0.1",8080),timeout=10) as s:
            s.settimeout(10)
            s.sendall(b"CONNECT www.youtube.com:443 HTTP/1.1\r\nHost: www.youtube.com:443\r\n\r\n")
            require(not s.recv(1024),"denied CONNECT")
        result=dict(status=None)
    elif browser:result=browser_client(case,homepage)
    else:result=tls_client(external,crt)
    print("TLS client",result,flush=True)
    until=time.monotonic()+15
    while time.monotonic()<until:
        regs=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in regs and "CPL=0" in regs:break
        time.sleep(.02)
    else:raise ValueError("guest not retired")
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
    def grab(pa,n,name):
        require(0<pa<pa+n<=b.RAM,"range")
        m.command("pmemsave",val=pa,size=n,filename=name)
        data=(case/name).read_bytes();require(len(data)==n,"read");return data
    def val(name):return struct.unpack("<Q",grab(base+l["guest_data"]+ul[name]-b.VIRTUAL[2],8,name+".bin"))[0]
    witness=val("red_witness");counts=val("NET_COUNTS");debug=(case/"debug.log").read_text()
    print("witness",hex(witness),"counts",hex(counts),"debug",debug,"relay",record,flush=True)
    require(witness==(0xb5000000 if mode==3 else 0xb4000000),"tunnel witness")
    require(debug=="KGURT" and m.memory(H+l["nic_phase"])==4 and m.memory(H+l["seen_cs"])==0x23
        and m.memory(H+l["seen_rip"])==ul["red_done"] and not m.memory(H+l["final_command"])&4
        and m.memory(H+l["last_ack"])==288,"guardian")
    require(not any(grab(base+l["nic_dte"],2*PAGE,"dte.bin")) and not any(grab(base+l["nic_pt"],PAGE,"iopt.bin")),"DMA residual")
    trace=(case/"trace").read_text()
    trans=[(rid,int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace)]
    require(trans and all(rid=="00:06.0" and lab.IOVA<=io<lab.IOVA+lab.ARENA and
        pa==base+l["nic_arena"]+((io-lab.IOVA)&~(PAGE-1)) for rid,io,pa in trans),"DMA escaped")
    require("amdvi_page_fault " not in trace,"DMA fault")
    require((counts==0)==(mode==3),"quota counts")
    # Reassemble encrypted TCP payloads from both guest NIC connections.
    # Never persist decrypted external content, account data, or certificates.
    streams={}
    ip_guest=bytes([10,0,2,15]);ip_client=bytes([10,0,2,2]);ip_origin=bytes([10,0,2,100])
    for f in lab.pcap(case/"ethernet.pcap"):
        if len(f)<54 or f[12:14]!=b"\x08\x00" or f[23]!=6:continue
        h=(f[14]&15)*4;total=int.from_bytes(f[16:18],"big");off=14+h
        th=(f[off+12]>>4)*4
        require(h>=20 and th>=20 and 14+total<=len(f) and off+th<=14+total,"TCP frame")
        src,dst=f[26:30],f[30:34];sport,dport=struct.unpack_from(">HH",f,off)
        label=("client_in" if src==ip_client and dst==ip_guest and dport==8080 else
               "client_out" if src==ip_guest and dst==ip_client and sport==8080 else
               "origin_out" if src==ip_guest and dst==ip_origin and dport==443 else
               "origin_in" if src==ip_origin and dst==ip_guest and sport==443 else None)
        require(label is not None,"unexpected TCP endpoint")
        data=f[off+th:14+total]
        if not data:continue
        seq=int.from_bytes(f[off+4:off+8],"big")
        first,values=streams.setdefault(label,(seq,{}))
        offset=(seq-first)&0xffffffff
        require(offset<2097152,"TCP sequence limit")
        for i,x in enumerate(data):
            pos=offset+i;require(pos not in values or values[pos]==x,"TCP overlap");values[pos]=x
    def stream(label):
        _,values=streams.get(label,(0,{}))
        require(not values or max(values)+1==len(values),"TCP stream gap")
        return bytes(values[i] for i in range(len(values)))
    cli=stream("client_in");clo=stream("client_out");ori=stream("origin_in");oro=stream("origin_out")
    require(cli.startswith(b"CONNECT www.youtube.com:443 HTTP/1.1\r\n"),"CONNECT wire")
    if mode==3:
        require(not clo and not ori and not oro,"denied tunnel data")
    else:
        sent=cli.partition(b"\r\n\r\n")[2]
        require(clo.startswith(OK),"CONNECT reply")
        received=clo[len(OK):]
        require(sent==oro and received==ori and len(oro)==(counts&0xffffffff) and len(ori)==(counts>>32),
            "opaque bytes differ across guest")
        require(oro.startswith(b"\x16\x03") and ori.startswith(b"\x16\x03"),"TLS records")
    result.update(wire_ingress_sha256=sha256(ori),wire_egress_sha256=sha256(oro),
        witness=witness,ingress=counts>>32,egress=counts&0xffffffff,translations=len(trans),debug=debug,
        bme_off=True,dma_cleared=True,cpl3_cs=0x23)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--external",action="store_true");p.add_argument("--deny",action="store_true")
    p.add_argument("--browser",action="store_true");p.add_argument("--homepage",action="store_true")
    a=p.parse_args();require(not (a.external and a.deny) and (not a.browser or a.external) and (not a.homepage or a.browser),"fixture flags")
    where=Path(tempfile.mkdtemp(prefix="red-youtube-tunnel-",dir=ROOT/"build/host"));print(where,flush=True)
    segs,ul=app(where/"app")
    mode=3 if a.deny else 1
    raw,l,entries,code,ops=lab.envelope(where/"image",segs,mode)
    crt,key=cert(where) if not a.external else (None,None)
    record={}
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",PORT));listener.listen(1)
        worker=threading.Thread(target=origin_relay,args=(listener,a.external,crt,key,record),daemon=True);worker.start()
        result=b.boot(where/"red-virtio-live-tunnel",raw,lambda m,c,p:inspect(m,c,p,l,ul,mode,a.external,crt,record,a.browser,a.homepage),
            configure_machine=machine)
        listener.close();worker.join(timeout=2)
    if a.external:require(record.get("connected") and result["ingress"]==record["ingress"] and result["egress"]==record["egress"],"relay byte mismatch")
    proof=dict(result=result,relay=record,external=a.external,supervisor_rx_bytes=code,image_sha256=sha256(raw))
    (where/"result.json").write_text(json.dumps(proof,indent=2)+"\n","ascii")
    print(json.dumps(proof,indent=2),flush=True)

if __name__=="__main__":main()
