"""Real CPL3 raster service, independent coordinator and revocable worker."""
import json,re,shutil,struct,tempfile,time
from pathlib import Path
from PIL import Image
from tools.desktop.grafito_shell import atlas, VERSION
from tools.desktop.refresh import unchanged_kernel
from tools.input.input_contract import assemble,analyze,dependencies
from tools.input.input_bench import boot,configure
from tools.platform.platform_contract import ROOT,H,PAGE,require,sha256

def check(m,case,labels):
    def regs():return m.command("human-monitor-command",**{"command-line":"info registers"})
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(PAGE<=base<=128*1024*1024-42*PAGE,"pool")
    events=3
    def idle():
        end=time.monotonic()+35
        while time.monotonic()<end:
            if f'RIP={H+labels["device_resume"]:016x}' in regs():
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="state.bin")
                st=struct.unpack("<8Q",(case/"state.bin").read_bytes())
                if st[0]==events:
                    require(m.memory(H+labels["active_service"])==0,"worker still active")
                    return st
            time.sleep(.005)
        raise ValueError(f"no completion {events}: {(case/'debug.log').read_bytes()}")
    def send(ev):
        nonlocal events
        m.command("input-send-event",events=ev);events+=1
        return idle()
    def key(code):
        t=time.perf_counter()
        for down in (True,False):
            state=send([dict(type="key",data=dict(key=dict(type="qcode",data=code),down=down))])
        return state,round(1000*(time.perf_counter()-t),2)
    def snap(name):
        name="grafito-render-"+name+".png"
        m.command("screendump",filename=name,format="png")
        with Image.open(case/name) as im:
            require(im.size==(800,600),"native VGA")
            rgb=im.convert("RGB")
            return name,sha256(rgb.tobytes())
    initial=idle()
    require(initial[5]==0x10010 and initial[6]==0 and initial[4]==600,"worker boot")
    desktop=snap("desktop")
    # The producer's last row must be copied to the coordinator, not aliased.
    m.command("pmemsave",val=base+24*PAGE,size=3200,filename="worker.bin")
    m.command("pmemsave",val=base+20*PAGE+64,size=3200,filename="reader.bin")
    require((case/"worker.bin").read_bytes()==(case/"reader.bin").read_bytes(),"row copy")
    panel,ms_panel=key("f3")
    require(panel[2]&0xffff==0x200 and panel[5]==initial[5] and panel[4]==600,"control")
    controls=snap("controls")
    matte,ms_matte=key("f5")
    require(matte[2]>>16&3==1,"background")
    change=snap("matte")
    time.sleep(.2)
    require(idle()==matte,"idle work")
    recovered,ms_recover=key("f7")
    require(recovered[5]==0x20010 and recovered[6]==1 and recovered[2]&0xffffff==matte[2]&0xffffff,"fault recovery without state reset")
    after=snap("recovered")
    require(after[1]==change[1],"not pixel-identical after restart")
    moved=send([dict(type="rel",data=dict(axis="y",value=40))])
    require(moved[4]==60 and moved[5]==recovered[5],"bounded cursor damage")
    pointer=snap("pointer")
    time.sleep(.2)
    require(idle()==moved,"idle frames")
    final,ms_final=key("f1")
    require(final[5]==recovered[5] and final[2]&0xffff==0,"manager still alive")
    return dict(initial=initial,controls=panel,matte=matte,recovered=recovered,pointer=moved,final=final,
        qmp_key_ms=dict(panel=ms_panel,matte=ms_matte,recover=ms_recover,final=ms_final),
        captures=dict([desktop,controls,change,after,pointer]),row_copy_bytes=3200)

def main():
    where=Path(tempfile.mkdtemp(prefix="grafito-render-",dir=ROOT/"build/host"))
    font=atlas(where)
    witnesses=[]
    for name in ("image","repeat"):
        stage=where/name;stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,grafito_shell_atlas=font,grafito_render_service=True)
        _,sites=analyze(image,clients,labels,dependencies(stage))
        unchanged_kernel(image,json.loads((ROOT/"Reports/apps-baseline.json").read_bytes()))
        witnesses.append((image,labels))
    require(witnesses[0]==witnesses[1],"reproducible")
    stack=json.loads(sites)["user"]["stack_bytes"]
    print("reader",len(clients["reader"]),"stack",stack,flush=True)
    data=boot(where/"live",image,lambda m,c,_:check(m,c,labels),configure_machine=lambda a,n,b:configure(a,n,b)+["-nic","none"])
    for p in (where/"live").glob("grafito-render-*.png"):
        shutil.copy2(p,ROOT/"Reports"/p.name)
    sources=["ring3/desktop/grafito/"+x for x in ("live_render_service.rs","render_service_scene.rs","scene.rs","state.rs","theme.rs","cursor.rs","icons.rs","VERSION")]+["tools/desktop/grafito_render_service.py","tools/desktop/grafito_shell.py","tools/input/input_contract.py"]
    report=dict(version=VERSION,state="qemu",metal=False,network=False,scope="compact raster service, not general desktop",ring0_integrated_bytes_added=0,reader_bytes=len(clients["reader"]),stack_bytes=stack,loan_bytes=3200,full_frame_transfer_bytes=600*3200,renderer_calls_per_full_frame=600,image_sha256=sha256(image),receipts=data,source_hashes={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in sources})
    (ROOT/"Reports/grafito-render-service.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
    print(json.dumps(data,indent=2),flush=True)

if __name__=="__main__":main()
