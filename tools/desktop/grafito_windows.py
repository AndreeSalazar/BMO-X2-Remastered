"""Grafito native window admission/lifetime, two distinct CPL3 clients."""
import json,re,struct,tempfile,time,shutil
from pathlib import Path
from PIL import Image
from tools.desktop.grafito_shell import atlas
from tools.desktop.refresh import unchanged_kernel
from tools.input.input_contract import assemble,analyze,dependencies
from tools.input.input_bench import boot,configure
from tools.platform.platform_contract import ROOT,H,PAGE,require,sha256

LABELS=("GRAFITO","BMO-X2","VENTANAS","Abrir A","Abrir B","Cliente A","Cliente B","Superficie IPC","F1/F2 Abrir","F3 Cerrar")+(" ",)*23

def check(m,case,labels):
    def regs():return m.command("human-monitor-command",**{"command-line":"info registers"})
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(PAGE<=base<=128*1024*1024-42*PAGE,"base")
    count=3
    def idle():
        limit=time.monotonic()+20
        while time.monotonic()<limit:
            r=regs()
            if "HLT=1" in r and f'RIP={H+labels["device_resume"]:016x}' in r:
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="state.bin")
                state=struct.unpack("<8Q",(case/"state.bin").read_bytes())
                if state[0]==count:
                    require(m.memory(H+labels["active_service"])==0,"worker still active")
                    return state
            time.sleep(.01)
        raise ValueError(f"event {count} did not finish")
    def events(items):
        nonlocal count
        m.command("input-send-event",events=items)
        count+=1
        return idle()
    def key(k):
        for down in (True,False):
            s=events([dict(type="key",data=dict(key=dict(type="qcode",data=k),down=down))])
        return s
    def button(down):
        return events([dict(type="btn",data=dict(button="left",down=down))])
    x,y=400,300
    def move(tx,ty):
        nonlocal x,y
        while (x,y)!=(tx,ty):
            dx=max(-100,min(100,tx-x));dy=max(-100,min(100,ty-y))
            events([dict(type="rel",data=dict(axis=a,value=v)) for a,v in zip(("x","y"),(dx,dy)) if v])
            x+=dx;y+=dy
    def snap(name,tests):
        name="grafito-windows-"+name+".png"
        m.command("screendump",filename=name,format="png")
        with Image.open(case/name) as im:
            require(im.size==(800,600),"native dimensions")
            for point,color in tests:
                require(im.convert("RGB").getpixel(point)==color,f"{name}: {point}: {im.convert('RGB').getpixel(point)}")
        print(name,flush=True)
        return sha256((case/name).read_bytes())
    initial=idle()
    a=key("f1")
    require(a[5]!=0 and a[6]==0 and a[7]==1,"A independent")
    b=key("f2")
    require(b[5]==a[5] and b[6]!=0 and b[6]!=b[5] and b[7]==0x101 and b[2]&255==1,f"B independent {b}")
    first=snap("two",[((175,161),(33,66,133)),((465,275),(91,57,144))])
    move(200,190);button(True);focused=button(False)
    require(focused[2]&255==0 and focused[7]==0x102,"focus routes to A only")
    updated=snap("focus-a",[((175,161),(42,66,133)),((465,275),(91,57,144))])
    move(500,235);button(True);move(540,205);dragged=button(False)
    require(dragged[2]&255==1 and dragged[7]==0x102,"drag no app update")
    require(0<dragged[4]<600,"drag bounded repaint")
    drag=snap("drag",[((175,161),(42,66,133)),((505,245),(91,57,144))])
    move(451,212);button(True);closed=button(False)
    require(closed[5]==a[5] and closed[6]==0 and closed[7]==2,"close B only")
    close=snap("closed",[((175,161),(42,66,133))])
    reopened=key("f2")
    require(reopened[5]==a[5] and reopened[6]!=b[6] and reopened[6]!=0 and reopened[7]==0x102,"generation renewed")
    restart=snap("reopened",[((175,161),(42,66,133)),((505,245),(91,57,144))])
    faulted=key("f7")
    require(faulted[5]==a[5] and faulted[6]==0 and faulted[7]&65535==2 and faulted[7]>>32==0x406,"fault isolated to B")
    fault=snap("isolated-fault",[((175,161),(42,66,133))])
    recovered=key("f2")
    require(recovered[5]==a[5] and recovered[6]!=reopened[6] and recovered[7]==0x102,"recovery generation")
    recovery=snap("recovered",[((175,161),(42,66,133)),((505,245),(91,57,144))])
    require(m.memory(H+labels["last_fault"])==0 and "L" not in (case/"debug.log").read_text("ascii"),"reader restarted")
    return dict(initial=initial,a=a,b=b,focused=focused,dragged=dragged,closed=closed,reopened=reopened,
                faulted=faulted,recovered=recovered,captures=[first,updated,drag,close,restart,fault,recovery])

def main():
    where=Path(tempfile.mkdtemp(prefix="grafito-windows-",dir=ROOT/"build/host"))
    font=atlas(where,LABELS)
    witnesses=[]
    for name in ("image","repeat"):
        stage=where/name;stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,grafito_windows_atlas=font)
        _,sites=analyze(image,clients,labels,dependencies(stage))
        unchanged_kernel(image,json.loads((ROOT/"Reports/apps-baseline.json").read_bytes()))
        witnesses.append((image,labels))
    require(witnesses[0]==witnesses[1],"reproducibility")
    stack=json.loads(sites)["user"]["stack_bytes"]
    print("reader",len(clients["reader"]),"stack",stack,flush=True)
    require(0x402ff8-stack>=0x402dc0+32,"reader stack overlaps two caches")
    data=boot(where/"live",image,lambda m,c,_:check(m,c,labels),configure_machine=lambda a,n,b:configure(a,n,b)+["-nic","none"])
    captures={}
    for p in (where/"live").glob("grafito-windows-*.png"):
        captures[p.name]=sha256(p.read_bytes());shutil.copy2(p,ROOT/"Reports"/p.name)
    paths=["tools/desktop/grafito_windows.py","tools/desktop/grafito_shell.py","tools/input/input_contract.py","ring3/desktop/grafito/live_windows.rs","ring3/desktop/grafito/windows.rs","ring3/desktop/grafito/scene.rs","ring3/desktop/grafito/theme.rs"]
    report=dict(version="0.1.6",state="qemu",metal=False,network=False,scope="two synthetic clients with independent CPL3 handles, not general apps",ring0_integrated_bytes_added=0,reader_bytes=len(clients["reader"]),stack_bytes=stack,cache_bytes=256,cache_end="0x402dc0",tile_size=[8,4],image_sha256=sha256(image),captures=captures,receipts=data,source_hashes={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in paths})
    (ROOT/"Reports/grafito-windows.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
if __name__=="__main__":main()
