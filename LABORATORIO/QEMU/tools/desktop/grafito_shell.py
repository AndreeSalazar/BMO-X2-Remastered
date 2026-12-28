"""Real BMO CPL3 Grafito shell capture, offline Q35, no DRM/KMS."""
import io,json,re,struct,tempfile,time,shutil
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from tools.input.text_fonts import SOURCES,source
from tools.desktop.cursor_shape import rows as cursor_rows
from tools.desktop.icon_shape import shape as icon_shape,NAMES as ICON_NAMES
from tools.input.input_contract import assemble,analyze,dependencies
from tools.input.input_bench import boot,configure
from tools.desktop.refresh import unchanged_kernel
from tools.platform.platform_contract import ROOT,H,PAGE,require,sha256
VERSION=(ROOT/"ring3/desktop/grafito/VERSION").read_text("ascii").strip()
LABELS=("GRAFITO","BMO-X2","RING 3",*(f"{i:02}" for i in range(1,10)),"Controles","Inicio","Espacios","Control","Sistema",f"Grafito-BMO {VERSION}","","Pantalla","Fondo","Red","Dock","800x600","Aurora","REDZ / sin red","Visible","Terminal","Perfil separado","Compositor","CPL3 / VGA","Grafito","Oculto")
def atlas(folder,labels=LABELS):
    raw=source(*SOURCES[2],False)
    font=ImageFont.truetype(io.BytesIO(raw),16)
    chars=sorted(set("".join(labels)));data=[];records=[]
    for c in chars:
        width=round(font.getlength(c))
        require(0<width<=16,"glyph width")
        raster=Image.new("L",(width,16))
        ImageDraw.Draw(raster).text((0,13),c,font=font,fill=255,anchor="ls")
        values=[min(3,(v+42)//85) for v in raster.get_flattened_data()]
        top=min((i//width for i,v in enumerate(values) if v),default=0)
        end=max((i//width+1 for i,v in enumerate(values) if v),default=0)
        require(len(data)<4096,"atlas offset")
        records.append(len(data)|width<<12|top<<17|end<<21)
        for y in range(top,end):
            row=values[y*width:(y+1)*width]
            data.append(sum(v<<(i*2) for i,v in enumerate(row)))
    letters=[];ends=[0];widths=[]
    for label in labels:
        letters.extend(chars.index(c) for c in label);ends.append(len(letters));widths.append(sum(round(font.getlength(c)) for c in label))
    out=folder/"grafito-font.rs"
    patterns=sorted(set(data)); require(len(patterns)<=256,"row dictionary")
    wide=next((i for i,p in enumerate(patterns) if p>65535),len(patterns))
    rows=[patterns.index(r) for r in data]
    low=[r&65535 for r in patterns];high=[r>>16 for r in patterns[wide:]]
    out.write_text(f"const GLYPHS: &[u32] = &{records};\nconst DATA: &[u8] = &{rows};\nconst ROW_LOW: &[u16] = &{low};\nconst ROW_HIGH: &[u16] = &{high};\nconst WIDE: usize = {wide};\nconst LETTERS: &[u8] = &{letters};\nconst ENDS: &[u16] = &{ends};\nconst WIDTHS: &[u16] = &{widths};\n","ascii")
    (folder/"OFL-IBM.txt").write_bytes(source(*SOURCES[3],False))
    return out
def check(m,case,labels):
    def regs():return m.command("human-monitor-command",**{"command-line":"info registers"})
    base=int(re.search(r"CR3=([0-9A-Fa-f]+)",regs())[1],16)-5*PAGE
    require(0<base and base%PAGE==0 and base+23*PAGE<=128*1024*1024,"base")
    count=3
    def stable():
        end=time.monotonic()+15
        while time.monotonic()<end:
            r=regs()
            if f'RIP={H+labels["device_resume"]:016x}' in r:
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="state.bin")
                words=struct.unpack("<8Q",(case/"state.bin").read_bytes())
                if words[0]==count:return words
                require(words[0]<=count,"extra input")
            time.sleep(.01)
        raise ValueError(f"missing event {count}")
    def press(key):
        nonlocal count
        for down in (True,False):
            m.command("input-send-event",events=[dict(type="key",data=dict(key=dict(type="qcode",data=key),down=down))])
            count+=1
            s=stable()
        return s
    def snap(name,s,page,panel):
        require(s[2]&0xffff==(panel<<8)|page,"state")
        m.command("screendump",filename=name,format="png")
        with Image.open(case/name) as im:
            require(im.size==(800,600),"screen")
            require(im.convert("RGB").getpixel((400,47))==(52,64,83),"top rim")
            if panel:
                close=(454,72) if panel==2 else (170,123)
                require(im.convert("RGB").getpixel(close)==(230,125,120),"close control material")
        print(name,flush=True)
    a=stable();snap("grafito-bmo-desktop.png",a,0,0)
    with Image.open(case/"grafito-bmo-desktop.png") as im:
        rgb=im.convert("RGB")
        for i,name in enumerate(ICON_NAMES):
            yy,xx=next((y,x) for y,bits in enumerate(icon_shape(name)) for x in range(16) if bits>>(2*x)&3==1)
            expected=(118,222,237) if i==0 else (232,238,245)
            require(rgb.getpixel((244+i*92+2*xx,522+2*yy))==expected,"icon "+name)
    b=press("f3");snap("grafito-bmo-control.png",b,0,2)
    c=press("f2");snap("grafito-bmo-spaces.png",c,0,1)
    # Actual USB mouse click in the center workspace tile selects 05.
    for down in (True,False):
        m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
        count+=1
        selected=stable()
    require(selected[2]&0xffff==4,"workspace grid click")
    d=press("3");snap("grafito-bmo-workspace3.png",d,2,0)
    e=press("f4");snap("grafito-bmo-system.png",e,2,3)
    require(all(x[4]==600 for x in (a,b,c,selected,d,e)),"initial/full panel repaint")
    m.command("input-send-event",events=[dict(type="rel",data=dict(axis="x",value=30)),dict(type="rel",data=dict(axis="y",value=40))])
    count+=1
    moved=stable()
    require(moved[3]==430|(340<<16) and moved[4]==60,"partial pointer repaint")
    m.command("screendump",filename="grafito-bmo-pointer.png",format="png")
    with Image.open(case/"grafito-bmo-pointer.png") as im:
        rgb=im.convert("RGB")
        require(rgb.getpixel((430,340))==(232,238,245),"pointer hotspot")
        yy,xx=next((y,x) for y,bits in enumerate(cursor_rows()[:8]) for x in range(16) if bits>>(2*x)&3==3)
        require(rgb.getpixel((430+xx,340+yy))==tuple((a+b)//2 for a,b in zip((41,46,58),(232,238,245))),"half coverage edge")
    x,y=430,340
    while (x,y)!=(171,130):
        dx=max(-100,min(100,171-x));dy=max(-100,min(100,130-y))
        m.command("input-send-event",events=[dict(type="rel",data=dict(axis=a,value=v)) for a,v in zip(("x","y"),(dx,dy)) if v])
        count+=1;x+=dx;y+=dy
        pos=stable()
        require(pos[3]==x|(y<<16),"mouse move to close")
    for down in (True,False):
        m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
        count+=1
        closed=stable()
    require(closed[2]&0xffff==2,"close panel preserves workspace")
    x,y=171,130
    while (x,y)!=(720,23):
        dx=max(-100,min(100,720-x));dy=max(-100,min(100,23-y))
        m.command("input-send-event",events=[dict(type="rel",data=dict(axis=a,value=v)) for a,v in zip(("x","y"),(dx,dy)) if v])
        count+=1;x+=dx;y+=dy
        stable()
    for expected in (0x202,2):
        for down in (True,False):
            m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
            count+=1
            toggle=stable()
        require(toggle[2]&0xffff==expected,"toggle control center")
    for down in (True,False):
        m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
        count+=1
        stable()
    for step in range(3):
        events=[dict(type="rel",data=dict(axis="x",value=-100))]
        if step==0:events.append(dict(type="rel",data=dict(axis="y",value=56)))
        m.command("input-send-event",events=events)
        count+=1
        stable()
    for down in (True,False):
        m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
        count+=1
        popover_closed=stable()
    require(popover_closed[2]&0xffff==2,"popover outside dismissal")
    x,y=420,79
    while (x,y)!=(50,23):
        dx=max(-100,min(100,50-x));dy=max(-100,min(100,23-y))
        m.command("input-send-event",events=[dict(type="rel",data=dict(axis=a,value=v)) for a,v in zip(("x","y"),(dx,dy)) if v])
        count+=1;x+=dx;y+=dy
        hover=stable()
    m.command("screendump",filename="grafito-bmo-hover.png",format="png")
    with Image.open(case/"grafito-bmo-hover.png") as im:
        require(im.convert("RGB").getpixel((100,11))==(41,46,58),"menu hover feedback")
    for down in (True,False):
        m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
        count+=1
        menu=stable()
    require(menu[2]&0xffff==0x302,"Grafito menu opens system")
    # Two genuinely applied session settings; no simulated switches.
    contrast=press("f5")
    require((contrast[2]>>16)&3==1,"graphite background flag")
    snap("grafito-bmo-matte.png",contrast,2,3)
    hidden=press("f6")
    require((hidden[2]>>16)&3==3,"dock hidden flag")
    snap("grafito-bmo-focus.png",hidden,2,3)
    with Image.open(case/"grafito-bmo-focus.png") as im:
        require(im.convert("RGB").getpixel((400,550))==(14,17,24),"matte focus pixels")
    restored=press("f6")
    require((restored[2]>>16)&3==1,"dock restored")
    normal=press("f5")
    require((normal[2]>>16)&3==0,"aurora restored")
    press("f3")
    x,y=50,23
    for tx,ty,expected in ((600,178,1),(600,275,3),(600,178,2),(600,275,0)):
        while (x,y)!=(tx,ty):
            dx=max(-100,min(100,tx-x));dy=max(-100,min(100,ty-y))
            m.command("input-send-event",events=[dict(type="rel",data=dict(axis=a,value=v)) for a,v in zip(("x","y"),(dx,dy)) if v])
            count+=1;x+=dx;y+=dy
            stable()
        for down in (True,False):
            m.command("input-send-event",events=[dict(type="btn",data=dict(button="left",down=down))])
            count+=1
            clicked=stable()
        require((clicked[2]>>16)&3==expected,"configuration mouse click")
        if expected==3:snap("grafito-bmo-config.png",clicked,2,2)
    require(m.memory(H+labels["last_fault"])==0,"fault")
    return dict(desktop=a,controls=b,spaces=c,grid_click=selected,workspace=d,system=e,pointer=moved,closed=closed,toggled=toggle,popover_closed=popover_closed,hover=hover,menu=menu,contrast=contrast,hidden=hidden,restored=restored,normal=normal,config_mouse=clicked)
def main():
    where=Path(tempfile.mkdtemp(prefix="grafito-shell-",dir=ROOT/"build/host"))
    print(where,flush=True)
    font=atlas(where)
    witnesses=[]
    for n in ("image","repeat"):
        stage=where/n;stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,grafito_shell_atlas=font)
        pin,sites=analyze(image,clients,labels,dependencies(stage))
        unchanged_kernel(image,json.loads((ROOT/"Reports/apps-baseline.json").read_bytes()))
        witnesses.append((image,labels))
    require(witnesses[0]==witnesses[1],"reproducibility")
    stack=json.loads(sites)["user"]["stack_bytes"]
    print("reader",len(clients["reader"]),"stack",stack,flush=True)
    evidence=boot(where/"live",image,lambda m,c,_:check(m,c,labels),configure_machine=lambda a,n,b:configure(a,n,b)+["-nic","none"])
    captures={}
    for p in (where/"live").glob("grafito-bmo-*.png"):
        captures[p.name]=sha256(p.read_bytes());shutil.copy2(p,ROOT/"Reports"/p.name)
    paths=["tools/desktop/grafito_shell.py","tools/input/input_contract.py","ring3/desktop/grafito/live.rs","ring3/desktop/grafito/scene.rs","ring3/desktop/grafito/state.rs","ring3/desktop/grafito/theme.rs","ring3/desktop/grafito/VERSION","ring3/desktop/grafito/cursor.rs","tools/desktop/cursor_shape.py","ring3/desktop/grafito/icons.rs","tools/desktop/icon_shape.py"]
    report=dict(version=VERSION,state="qemu",metal=False,network=False,scope="native scanline VGA, no DRM/KMS/Wayland/Vulkan",ring0_integrated_bytes_added=0,reader_bytes=len(clients["reader"]),stack_bytes=stack,image_sha256=sha256(image),atlas_sha256=sha256(font.read_bytes()),captures=captures,receipts=evidence,source_hashes={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in paths})
    (ROOT/"Reports/grafito-bmo-shell.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
if __name__=="__main__":main()
