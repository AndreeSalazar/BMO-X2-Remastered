"""Prueba de terminal nativo CPL3 Q35 sin red."""
from tools.input.text_fonts import source, SOURCES
from tools.input.input_contract import assemble, analyze, dependencies
from tools.desktop.refresh import unchanged_kernel
from tools.input.input_bench import boot, configure
from tools.platform.platform_contract import ROOT, H, PAGE, require, sha256
from pathlib import Path
from PIL import Image, ImageFont, ImageDraw
import tempfile, json, io, re, struct, time

def check(m, case, labels):
    def regs():
        return m.command("human-monitor-command", **{"command-line":"info registers"})
    base = int(re.search(r"CR3=([0-9A-Fa-f]+)",regs())[1],16)-5*PAGE
    require(0 < base and base % PAGE == 0 and base+23*PAGE <= 128*1024*1024,"base")
    count = 3
    def stable():
        end = time.monotonic()+15
        while time.monotonic()<end:
            if f'RIP={H+labels["device_resume"]:016x}' in regs():
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="state.bin")
                s = struct.unpack("<8Q",(case/"state.bin").read_bytes())
                if s[0] == count: return s
                require(s[0]<=count,f"unexpected {s}")
            time.sleep(.01)
        raise ValueError(f"missing receipt {count}")
    def press(keys):
        nonlocal count
        for key in keys:
            for down in (True,False):
                m.command("input-send-event",events=[dict(type="key",data=dict(key=dict(type="qcode",data=key),down=down))])
                count += 1
                s = stable()
                require(s[2]&~0x1ff==0x10000 and bool(s[2]&256)==down,"edge")
        return s
    def command(t):
        return press([{" ":"spc",".":"dot"}.get(c,c) for c in t]+["ret"])
    def snap(name):
        m.command("screendump",filename=name,format="png")
        with Image.open(case/name) as screen:
            require(screen.size==(800,600),"screen")
            want=(241,197,117) if "pending" in name or "denied" in name else (243,119,139)
            rgb=screen.convert("RGB")
            require(rgb.getpixel((606,16))==want,"status indicator")
            completed=1 if "pending" in name else 2 if "denied" in name else 3
            for i in range(3):
                expected=(50,54,61) if i<completed else (16,18,22)
                require(rgb.getpixel((500,220+70*i))==expected,"command divider")
                mark=((241,197,117) if i==0 else (243,119,139)) if i<completed else (16,18,22)
                if i!=completed:
                    require(rgb.getpixel((17,164+70*i))==mark,"command status mark")
            require(rgb.getpixel((17,160+70*completed))==(92,221,237),"active prompt")
        print(name,flush=True)
    initial=stable()
    require(press(["f4"])[3]==65536,"focus")
    permit=command("redz permitir youtube")
    require(permit[4:8]==(1,2,2,0),"permit")
    snap("redz-terminal-pending.png")
    invalid=command("redz permitir youtube.com.evil")
    require(invalid[4:8]==(2,2,2,1),"invalid")
    snap("redz-terminal-denied.png")
    block=command("redz bloquear youtube")
    require(block[4:8]==(3,1,3,1),"block")
    snap("redz-terminal.png")
    network=command("redz red")
    require(network[4:8]==(4,1,3,1),"network read only")
    permissions=command("redz permisos")
    require(permissions[4:8]==(5,1,3,1),"permissions read only")
    verify=command("redz verificar")
    require(verify[4:8]==(6,1,3,1),"verify read only")
    m.command("screendump",filename="redz-terminal-control.png",format="png")
    with Image.open(case/"redz-terminal-control.png") as screen:
        rgb=screen.convert("RGB")
        require(rgb.getpixel((606,16))==(243,119,139),"closed state")
        for i,color in enumerate([(145,166,189),(92,221,237),(241,197,117)]):
            require(rgb.getpixel((17,164+70*i))==color,"diagnostic status mark")
        require(rgb.getpixel((17,370))==(92,221,237),"active prompt")
    print("redz-terminal-control.png",flush=True)
    again=command("redz permitir youtube")
    require(again[4:8]==(7,2,4,1),"reapprove")
    revoke=command("redz revocar")
    require(revoke[4:8]==(8,1,5,1),"revocation")
    return dict(initial=initial,permit=permit,invalid=invalid,block=block,network=network,permissions=permissions,verify=verify,again=again,revoke=revoke)


def main():
    where=Path(tempfile.mkdtemp(prefix="terminal-proof-",dir=ROOT/"build/host"))
    print(where,flush=True)
    font=ImageFont.truetype(io.BytesIO(source(*SOURCES[0],False)),14)
    rows=[]
    for code in b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 $+-./:=>?_~|@":
        im=Image.new("L",(8,14))
        ImageDraw.Draw(im).text((0,11),chr(code),font=font,fill=255,anchor="ls")
        a=tuple(im.get_flattened_data())
        rows.extend(sum(min(3,(a[y*8+x]+38)//85)<<(2*x) for x in range(8)) for y in range(14))
    dictionary=sorted(set(rows))
    require(len(dictionary)==210,"font dictionary")
    indexes={v:i for i,v in enumerate(dictionary)}
    atlas=bytearray(indexes[v] for v in rows)
    atlas.extend(struct.pack("<210H",*dictionary))
    ascii=where/"terminal-font.bin";ascii.write_bytes(atlas)
    results=[]
    dependency_sets=[]
    for n in ("image","repeat"):
        stage=where/n;stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,terminal_atlas=ascii)
        deps=dependencies(stage)
        dependency_sets.append(deps)
        pin,sites=analyze(image,clients,labels,deps)
        unchanged_kernel(image,json.loads((ROOT/"Reports/apps-baseline.json").read_bytes()))
        results.append((image,labels))
    require(results[0]==results[1] and dependency_sets[0]==dependency_sets[1],"reproducibility")
    print("reader",len(clients["reader"]),"stack",json.loads(sites)["user"]["stack_bytes"],flush=True)
    def cfg(a,n,b):return configure(a,n,b)+["-nic","none"]
    evidence=boot(where/"live",image,lambda m,c,_:check(m,c,labels),configure_machine=cfg)
    captures={}
    for p in (where/"live").glob("redz-terminal*.png"):
        captures[p.name]=sha256(p.read_bytes())
        # Captures remain under the isolated live directory.
    paths=["tools/desktop/terminal_live.py","ring3/desktop/apps/terminal/live_terminal.rs","REDZ/console/src/commands.rs","tools/input/input_contract.py"]
    record=dict(state="qemu",metal=False,network=False,ring0_integrated_bytes_added=0,reader_bytes=len(clients["reader"]),stack_bytes=json.loads(sites)["user"]["stack_bytes"],image_sha256=sha256(image),atlas_sha256=sha256(atlas),captures=captures,receipts=evidence,source_hashes={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in paths})
    record["dependencies"]=dependency_sets[0]
    record["repeat"]=True
    target=where/"redz-terminal-live.json"
    with target.open("x",encoding="ascii",newline="\n") as out:
        json.dump(record,out,indent=2);out.write("\n")
    print(target,flush=True)

if __name__=="__main__":
    main()
