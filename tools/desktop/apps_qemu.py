"""Nueve prestamos en una VM. Oraculo de pixeles separado del invitado."""
import re
import struct
import time
from tools.core.resources import process_seconds
from tools.desktop.apps_contract import probes
from tools.input.input_bench import boot, verify_trace
from tools.input.input_dma import capture
from tools.input.input_inventory import inventory
from tools.platform.platform_contract import H, PAGE, require, sha256


def canvas(kind,click,level=9):
    pixels = []
    for y in range(32):
        for x in range(32):
            col = x//4
            if kind==1:
                color = (0x272b51,0x383963)[(col+y//4)%2]
                if click and col==4 and y//4==5:
                    color ^= 0x57d6b4
            else:
                height = level if click and col==4 else 4+col*7%23
                color = 0x1b1c3e if x%4==3 or y<32-height else (0x66f2cb,0xbca4ff)[col%2]
            pixels.append(color)
    tile = struct.pack("<1024I",*pixels)
    rgb = b"".join(b"".join(c.to_bytes(3,"big")*5 for c in pixels[i:i+32])*5
                   for i in range(0,1024,32))
    return tile,rgb


def exercise(m,case,proc,l,name,preview=None):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})
    base = int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(0<base<=128*1024*1024-42*PAGE and base%PAGE==0,"reserva")

    def page(n,count=1):
        m.command("pmemsave",val=base+n*PAGE,size=PAGE*count,filename="view.bin")
        return (case/"view.bin").read_bytes()

    def field(key,kind="g"):
        return m.memory(H+l[key],kind)

    frames_rgb,skipped = [],[]
    top_hash = None

    def stable():
        nonlocal top_hash
        end = time.monotonic()+6
        while time.monotonic()<end:
            state = regs()
            if "HLT=1" in state and f'RIP={H+l["device_resume"]:016x}' in state:
                info = struct.unpack_from("<8Q",page(20))
                if info[0]==events:
                    require(field("waiting","b")==1 and field("sent")==field("received")==events,
                            "buzon del escritorio")
                    require(field("active_service")==field("service_due")==0,"turno sin liberar")
                    require(not info[2] & (1<<31),"entrega pendiente durante WAIT")
                    # Capturar tambien los cuatro clics sin cambio para demostrar
                    # que la imagen sigue intacta incluso sin nueva generacion.
                    skip = events in (15,33,51,69)
                    if name=="apps" and (skip or info[2]>>32!=len(frames_rgb)):
                        require(info[2]>>32==len(frames_rgb)+int(not skip),"secuencia de publicacion")
                        m.command("screendump",filename="frame.ppm")
                        raw = (case/"frame.ppm").read_bytes()
                        require(raw[:15]==b"P6\n800 600\n255\n" and len(raw)==1440015,"cuadro RGB")
                        if not frames_rgb:
                            top_hash = sha256(raw[15:720015])
                        digest = sha256(raw[15:])
                        if skip:
                            require(digest==frames_rgb[-1][2],"imagen alterada sin publicacion")
                            skipped.append([events,digest])
                        else:
                            frames_rgb.append([events,info[4],digest])
                    return info
            time.sleep(.005)
        raise ValueError(f"{name} evento {events} {(case/'debug.log').read_bytes()} {state[340:425]}")

    def send(kind,**data):
        nonlocal events
        m.command("input-send-event",events=[dict(type=kind,data=data)])
        events += 1
        return stable()

    def key(code):
        for down in (True,False):
            info = send("key",down=down,key=dict(type="qcode",data=code))
        return info

    def switch(j):
        send("key",down=True,key=dict(type="qcode",data="meta_l"))
        key("kp_"+str(j+1))
        info = send("key",down=False,key=dict(type="qcode",data="meta_l"))
        require(info[2]&255==j,"foco")
        return info

    def slots():
        return struct.unpack_from("<9I",page(1),l["service_slots"]-PAGE)

    def picture(kind,clicked,label=None,level=9,rgb=None):
        if rgb is None:
            _,rgb = canvas(kind,clicked,level)
        m.command("screendump",filename="view.ppm")
        data = (case/"view.ppm").read_bytes()
        require(data[:15]==b"P6\n800 600\n255\n" and len(data)==1440015,"pantalla")
        crop = b"".join(data[15+2400*y+960:15+2400*y+1440] for y in range(184,344))
        require(crop==rgb,"pixeles presentados")
        if label:
            m.command("screendump",filename=label+".png",format="png")
            result["pictures"][label] = sha256((case/(label+".png")).read_bytes())
        result["screens"].append(sha256(crop))

    def isolation():
        pt = struct.unpack("<512Q",page(8))
        video = pt[43]&0x7ffffffffffff000
        require(128*1024*1024<=video<=0xfea2b000 and not pt[42],"ventana de video")
        for j in range(469):
            require(pt[43+j]&~0x60==(video+j*PAGE)|0x800000000000001b,"video supervisor")
        for j in range(23,41):
            require(pt[j]&~0x60==(base+j*PAGE)|0x8000000000000003,"pool supervisor")
        require(page(17)==struct.pack("<2Q",0,0x6000000000000001|(base+18*PAGE))+bytes(PAGE-16),
                "solo USB en IOVA")
        client = page(11)
        require(not any(client[:16]+client[72:]),"vista del driver")

    events = 3
    stable()
    isolation()
    result = dict(hardware=inventory(m,case,field,page,False),frames=[base+18*PAGE],pictures={},screens=[])
    capture(name,result,base,page)
    wall,cpu = time.monotonic(),process_seconds(proc)
    if name in ("worker_map","manager_map"):
        worker = name=="worker_map"
        target = l["service_tick"]-5 if worker else l["service_done"]
        m.command("input-send-event",events=[dict(type="key",data=dict(down=True,
                  key=dict(type="qcode",data="f4")))])
        until = time.monotonic()+6
        while True:
            snapshot = regs()
            if "HLT=1" in snapshot and f"RIP={H+target+1:016x}" in snapshot:
                break
            require(time.monotonic()<until,"captura de PT")
            time.sleep(.005)
        mappings = [(0,19,5),(1,22,5),(2,23 if worker else 20,(1<<63)|7),
                    (4,24,(1<<63)|(7 if worker else 5))]
        expected = [0]*512
        for index,frame,flags in mappings:
            expected[index] = (base+frame*PAGE)|flags
        require([p&~0x60 for p in struct.unpack("<512Q",page(11))]==expected
                and field("owner","b")== (3 if worker else 2),"hojas de la instancia")
        result.update(debug=(case/"debug.log").read_text("ascii"),leaves=len(mappings),
                      stack_frame=mappings[2][1],writable=worker)
        return result
    if name=="regions":
        key("f5")
        send("rel",axis="y",value=-60)
        for n in range(2):
            before = stable()
            send("btn",button="left",down=True)
            after = send("btn",button="left",down=False)
            require((after[2]>>32)-(before[2]>>32)==1-n and after[4]==60,"altura o clic repetido")
        send("rel",axis="x",value=112)
        picture(2,True,level=21)
        require(page(24)==canvas(2,True,21)[0],"contenido de la barra")
        key("f6")
        empty = stable()
        require(key("f6")[2]==empty[2],"cierre sin instancia")
        result["changed_rows"] = after[4]
    elif name=="doom_preview":
        tile,rgb = preview

        def shot(pixels, label=None):
            m.command("screendump",filename="view.ppm")
            raw = (case/"view.ppm").read_bytes()
            require(raw[:15]==b"P6\n800 600\n255\n" and (raw[15:]==rgb)==pixels,
                    "cuadro completo de Doom")
            if label:
                m.command("screendump",filename=label+".png",format="png")
                result["pictures"][label] = sha256((case/(label+".png")).read_bytes())
                result["screens"].append(sha256(raw[15:]))

        def super_one(side="meta_l"):
            send("key",down=True,key=dict(type="qcode",data=side))
            key("1")
            return send("key",down=False,key=dict(type="qcode",data=side))

        require(key("1")[5]==0 and not any(page(24)),"1 sin Super no lanza Doom")
        require(switch(1)[2]&255==1 and key("f5")[5]==0x10011,"alta del vecino")
        send("rel",axis="x",value=112)
        neighbor = page(26)
        info = super_one()
        token = info[5]
        require(info[2]&255==0 and info[4]==600 and token==0x10010 and page(24)==tile,
                "Super + 1 publica todas las filas")
        pt = struct.unpack("<512Q",page(8))
        require(pt[43]&4==0 and field("service_view")==0x8000000000000005|(base+24*PAGE),
                "Doom R/NX, video solo supervisor")
        send("rel",axis="x",value=112)
        shot(True,"doom-pantalla-completa")
        require(super_one()[5]==token and page(24)==tile,"atajo repetido cambia instancia")
        require(switch(1)[5]==0x10011 and page(26)==neighbor,"vecino alterado")
        picture(2,False)
        info = super_one("meta_r")
        require(info[5]==token and info[4]==600 and page(24)==tile,"cuadro perdido al volver")
        shot(True)
        info = key("esc")
        require(info[5]==0 and info[4]==600 and not any(page(23,2)) and page(26)==neighbor,
                "Escape restaura escritorio y retira la superficie")
        shot(False)
        require(super_one()[5]==0x20010,"reapertura de Doom")
        shot(True)
        require(key("f6")[5]==0 and not any(page(23,2)),"F6 retira Doom")
    elif name=="session":
        from tools.input.typing_bench import EXPECTED, KEYS

        def physical(code,down):
            return send("key",down=down,key=dict(type="qcode",data=code))

        def text_sample(value,at,anchor):
            raw=page(24)
            length,point,mark,pad=struct.unpack_from("<4B",raw)
            actual=raw[4:4+length*2].decode("utf-16-le")
            require((actual,point,mark,pad)==(value,at,anchor,0),"contenido o seleccion del editor")
            return raw

        def tile_alias(frame):
            expected=(1<<63)|(base+frame*PAGE)|5
            require(field("service_view")==expected,"prestamo R/NX reservado para volver al compositor")

        require(key("f4")[5]==0x10010,"Texto en espacio 1")
        tile_alias(24)
        for action in KEYS[:-1]:
            if action[0] in "+-": physical(action[1:],action[0]=="+")
            else: key(action)
        value=EXPECTED.rstrip("\n")
        n=len(value)
        text_sample(value,n,n)
        key("home")
        first=value.index("Per\u00fa")
        last=first+4
        for _ in range(first): key("right")
        physical("shift",True)
        for _ in range(4): key("right")
        original=text_sample(value,last,first)
        saved=sha256(original)
        require(switch(1)[5]==0,"espacio 2 inicia sin app")
        require(key("f5")[5]==0x10011,"Barras en espacio 2")
        tile_alias(26)
        key("z")
        require(page(24)==original and page(26)==canvas(2,False)[0],"teclado enviado a la app equivocada")
        physical("shift",False)
        send("btn",button="left",down=True)
        send("btn",button="left",down=False)
        send("rel",axis="x",value=112)
        bars=page(26)
        require(bars==canvas(2,True)[0],"Barras editada en su espacio")
        picture(2,True,"02-barras")
        require(switch(0)[5]==0x10010,"Texto mantiene su instancia")
        tile_alias(24)
        require(text_sample(value,last,first)==original and page(26)==bars,"estado perdido al volver")
        m.command("screendump",filename="texto.ppm")
        raw=(case/"texto.ppm").read_bytes()
        lo=15+3*(236*800+164+12*first+1)
        require(raw[lo:lo+9]==bytes.fromhex("345061")*3,
                "seleccion conservada pero no dibujada")
        m.command("screendump",filename="01-guion-seleccion.png",format="png")
        result["pictures"]["01-guion-seleccion"]=sha256((case/"01-guion-seleccion.png").read_bytes())
        key("x")
        text_sample(value[:first]+"x"+value[last:],first+1,first+1)
        require(page(26)==bars,"editar Texto altero Barras")
        require(key("f6")[5]==0 and not any(page(23,2)) and page(26)==bars,
                "cerrar Texto no limpio solo su instancia")
        require(key("f4")[5]==0x20010,"reabrir Texto no cambia generacion")
        text_sample("",0,0)
        def type_keys(keys):
            for k in keys: key(k)

        key("tab")
        physical("shift",True)
        type_keys("int")
        physical("shift",False)
        type_keys(("dot","spc"))
        physical("shift",True)
        type_keys("casa")
        physical("shift",False)
        key("ret")
        type_keys("llueve")
        key("ret")
        type_keys(("tab","tab"))
        physical("shift",True)
        type_keys("ana")
        physical("shift",False)
        key("ret")
        type_keys("hola")
        script=page(24)
        entries=(("INT. CASA",1),("llueve",0),("ANA",2),("hola",3))
        for i,(line,kind) in enumerate(entries):
            base_at=i*76
            n,_,_,seen_kind=struct.unpack_from("<4B",script,base_at)
            require(script[base_at+4:base_at+4+2*n].decode("utf-16-le")==line and
                    seen_kind==kind,"texto o tipo de bloque del guion")
        require(script[456:458]==bytes([3,3]),"linea activa del guion")
        require(switch(1)[5]==0x10011 and page(26)==bars,"Guion altero Barras")
        require(switch(0)[5]==0x20010 and page(24)==script,"guion se pierde al cambiar de espacio")
        key("up")
        require(page(24)[456:458]==bytes([2,3]),"navegacion vertical")
        key("down")
        require(page(24)==script,"volver al dialogo cambia el texto")
        m.command("screendump",filename="script.ppm")
        raw=(case/"script.ppm").read_bytes()
        def ink(x,y):
            p=15+3*(y*800+x)
            return raw[p:p+3]
        for i,kind in enumerate((b"\x52\xf2\xed",b"\x20\x26\x33",b"\xc2\x9c\xff",b"\x9a\xbe\xeb")):
            require(ink(151,216+26*i)==kind,"estilo de bloque no representado")
        m.command("screendump",filename="04-guion-bloques.png",format="png")
        result["pictures"]["04-guion-bloques"]=sha256((case/"04-guion-bloques.png").read_bytes())
        result["script_blocks"]=[{"text":line,"kind":kind} for line,kind in entries]
        if preview is not None:
            # Se toma fondo limpio de dos posiciones disjuntas y se coteja
            # la flecha completa pixel a pixel, no solo un color testigo.
            def move_to(x,y):
                pos=stable()[3]
                for axis,target,current in (("x",x,pos&65535),("y",y,pos>>16)):
                    while current!=target:
                        delta=max(-100,min(100,target-current))
                        send("rel",axis=axis,value=delta)
                        current+=delta
                require(stable()[3]==x+(y<<16),"punto del puntero")
                m.command("screendump",filename="pointer.ppm")
                raw=(case/"pointer.ppm").read_bytes()
                require(raw[:15]==b"P6\n800 600\n255\n" and len(raw)==1440015,"cuadro del puntero")
                return raw[15:]

            a,b=(680,410),(695,450)
            ref=bytearray(move_to(*a))
            clean=move_to(*b)
            for y in range(a[1],a[1]+13):
                lo,hi=3*(y*800+a[0]-4),3*(y*800+a[0]+12)
                ref[lo:hi]=clean[lo:hi]
            def expected(x,y):
                rgb=bytearray(ref)
                for dy,mask in enumerate(preview):
                    for j in range(16):
                        xx,yy=x+j-4,y+dy
                        tone=(mask>>(2*j))&3
                        if tone and 0<=xx<800 and 0<=yy<600:
                            i=3*(yy*800+xx)
                            rgb[i:i+3]=bytes.fromhex("454545" if tone==1 else "f4f4f4")
                return rgb
            points=(a,b,(0,0),(799,599),(201,232))
            for x,y in points:
                require(move_to(x,y)==expected(x,y),f"punto de clic o rastro {x},{y}")
            m.command("screendump",filename="03-breeze-primario.png",format="png")
            result["pictures"]["03-breeze-primario"]=sha256((case/"03-breeze-primario.png").read_bytes())
            result["pointer_points"]=points
        result.update(spanish_input=True, selection_preserved=True, blur_cleared_modifier=True,
                      independent_surfaces=True, selection_sha256=saved, neighbor_sha256=sha256(bars))
    elif name in ("night","graphite"):
        modern = name=="graphite"
        focus=bytes.fromhex("52f2ed")
        occupied=bytes.fromhex("c29cff")
        hover=bytes.fromhex("38294c")
        surface=bytes.fromhex("211733")
        border=bytes.fromhex("695c7e")

        def color(*checks, label=None, font=False):
            m.command("screendump",filename="view.ppm")
            raw=(case/"view.ppm").read_bytes()
            require(raw[:15]==b"P6\n800 600\n255\n" and len(raw)==1440015,"pantalla")
            for x,y,expected in checks:
                pos=15+3*(y*800+x)
                require(raw[pos:pos+3]==expected,f"color de interfaz {x},{y}: {raw[pos:pos+3].hex()}")
            if font:
                shades={raw[15+3*(y*800+x):18+3*(y*800+x)] for y in range(16,30) for x in range(46,80)}
                require(len(shades)==4 and bytes.fromhex("191d27") in shades and
                        bytes.fromhex("d8e3eb") in shades,"rotulo con IBM Plex suavizado")
            if label:
                m.command("screendump",filename=label+".png",format="png")
                result["pictures"][label]=sha256((case/(label+".png")).read_bytes())

        def move(x,y):
            pos=stable()[3]
            for axis,target,current in (("x",x,pos&65535),("y",y,pos>>16)):
                while current!=target:
                    step=max(-100,min(100,target-current))
                    send("rel",axis=axis,value=step)
                    current+=step
            require(stable()[3]==x+(y<<16),"posicion del cursor")

        def click(x,y):
            move(x,y)
            before=send("btn",button="left",down=True)
            after=send("btn",button="left",down=False)
            require(before[5]==after[5],"soltar repitio la accion")
            return after

        bar=bytes.fromhex("191d27")
        on=bytes.fromhex("243c44")
        if modern:
            hover=bytes.fromhex("303a4b")
            color((200,551,on),(250,551,bar),(197,559,on),(247,559,bar),font=True)
        else:
            color((177,529,focus),(227,529,border),(197,559,surface),(247,559,surface))
        move(200,24)
        color((189,36,hover))
        move(460,24)
        color((189,36,bar if modern else surface))
        pixel=click(200,24)[5]
        require(pixel==0x10010,"boton Pixel")
        if modern:
            color((197,559,focus),(314,178,focus))
        else:
            color((197,559,occupied),(308,168,focus))
        require(click(245,549)[2]&255==1,"segundo espacio por raton")
        require(key("f5")[5]==0x10011,"Barras por teclado")
        move(600,420)
        picture(2,False)
        if modern:
            color((197,559,occupied),(247,559,focus),(250,551,on),(200,551,bar),
                  label="grafito-dos-espacios")
        else:
            color((197,559,occupied),(247,559,occupied),(227,529,focus),(177,529,border),
                  label="noche-dos-espacios")
        click(550,24)
        require((stable()[2]>>8)&255==1,"Cabina por boton")
        if modern:
            color((185,190,focus),(490,385,bytes.fromhex("11141b")),label="grafito-cabina")
        else:
            color((166,167,focus),(490,385,bytes.fromhex("110e20")),label="noche-cabina")
        require(key("esc")[2]&65535==1,"Escape devuelve foco")
        picture(2,False)
        require(switch(0)[5]==pixel,"Pixel sobrevive al cambiar espacio")
        picture(1,False)
        click(480,175)
        require(not stable()[5] and not any(page(23,2)) and any(page(26)),
                "cerrar elimina solo la instancia en foco")
        color((197,559,on if modern else surface),(247,559,occupied))
        result.update(focus_colors=True,hover_repaint=True,dock=True,mouse_close=True,
                      keyboard_switch=True,neighbor_preserved=True)
    elif name=="recovery_demo":
        pixel = key("f4")[5]
        require(pixel==0x10010,"alta Pixel")
        for down in (True,False):
            send("btn",button="left",down=down)
        send("rel",axis="x",value=112)
        picture(1,True,"01-pixel-before")
        before = page(24)
        require(before==canvas(1,True)[0],"estado Pixel antes del timeout")
        switch(1)
        old = key("f5")[5]
        require(old==0x10011 and page(26)==canvas(2,False)[0],"alta Barras")
        info = send("btn",button="left",down=True)
        error = struct.unpack("<q",struct.pack("<Q",info[7]))[0]
        require(error==-5 and info[5]==0 and not field("service_view")
                and not any(page(25,2)) and slots()[:2]==(pixel,0x10000),
                "Barras no se limpio tras el plazo")
        send("btn",button="left",down=False)
        require(switch(0)[5]==pixel and page(24)==before,"Pixel perdio estado")
        picture(1,True,"02-pixel-survived")
        switch(1)
        denied = field("denied")
        reopened = key("f5")
        require(reopened[5]==0x20011 and field("denied")==denied+6
                and page(26)==canvas(2,False)[0],"Barras no abrio con nueva generacion")
        for down in (True,False):
            send("btn",button="left",down=down)
        send("rel",axis="x",value=112)
        picture(2,True,"03-bars-reopened")
        require(page(24)==before and page(26)==canvas(2,True)[0] and slots()[:2]==(pixel,0x20011),
                "Barras nueva no responde o Pixel cambio")
        result.update(error=error,pixel=pixel,retired=old,reopened=reopened[5],
                      unchanged_pixel_sha256=sha256(before))
    elif name!="apps":
        info = key("f4")
        error = struct.unpack("<q",struct.pack("<Q",info[7]))[0]
        require(not info[5] and not field("service_view") and not any(page(23,18))
                and slots()==(65536,)+(0,)*8,"limpieza tras fallo")
        require(switch(1)[2]&65535==1 and key("f2")[2]&65535==257,"continuidad del lector")
        result["error"] = error
    else:
        result["top_sha256"] = top_hash
        result["skipped_rgb"] = skipped
        result["frames_rgb"] = frames_rgb
        result["handles"] = []
        expected = [bytes(PAGE)]*9
        for j in range(9):
            if j:
                switch(j)
            kind = 1+j%2
            info = key("f4" if kind==1 else "f5")
            token = 0x10010+j
            require(info[5]==slots()[j]==token and info[7]==0,"alta del espacio")
            result["handles"].append(token)
            require(page(24+j*2)==canvas(kind,False)[0],"superficie inicial")
            for down in (True,False):
                send("btn",button="left",down=down)
            expected[j] = canvas(kind,True)[0]
            info = send("rel",axis="x",value=112)
            require(info[3]==512+(300<<16),"coordenadas")
            picture(kind,True,("pixel","bars")[j] if j<2 else None)
            require(field("service_view")==0x8000000000000005|(base+(24+2*j)*PAGE),"lector R/NX")
            pool = page(23,18)
            for n in range(9):
                require(pool[(2*n+1)*PAGE:(2*n+2)*PAGE]==expected[n],"vecino alterado")
                require(struct.unpack_from("<Q",pool,n*8192)[0]==(1+n%2 if n<=j else 0),"pila ajena")
        # Conservar un panel encima del prestamo durante un cambio de foco.
        key("f3")
        switch(0)
        require(switch(8)[2]&65535==520,"panel del espacio nueve")
        key("esc")
        for j in reversed(range(9)):
            info = switch(j)
            require(info[5]==0x10010+j,"volver a una instancia")
            picture(1+j%2,True)
            old = field("denied")
            info = key("f6")
            require(info[5]==0 and info[6]==0x10010+j and field("denied")==old+2
                    and not field("service_view") and slots()[j]==65536
                    and not any(page(23+2*j,2)),"revocacion y borrado")
            info = key("f5" if j%2==0 else "f4")
            require(info[5]==0x20010+j and not info[7] and field("denied")==old+8,"reutilizacion")
            picture(2-j%2,False)
        result["renewed"] = list(slots())
    end = process_seconds(proc)
    result.update(seconds=round(time.monotonic()-wall,4),
                  cpu_seconds=None if cpu is None or end is None else round(end-cpu,4))
    ticks = field("ticks")
    time.sleep(.25)
    info = stable()
    isolation()
    result.update(events=events,debug=(case/"debug.log").read_text("ascii"),presentations=info[2]>>32,
                  idle_ticks=field("ticks")-ticks)
    for k in ("sent","received","denied","irq_count","expired","last_fault"):
        result[k] = field(k)
    return result


def recovery_demo(folder,image,fixture,l):
    def observe(m,case,proc):
        return exercise(m,case,proc,l,"recovery_demo")
    case = folder/"recovery_demo"
    row = boot(case,fixture,observe)
    verify_trace(case,case.name,row)
    require(not row["rejected_dma"] and not row["invalidations"] and row["debug"]=="K"
            and row["irq_count"]>0 and row["idle_ticks"]>0
            and row["events"]==row["sent"]==row["received"],"continuidad del invitado")
    return dict(state="qemu",frozen=False,base_image_sha256=sha256(image),
                demo_image_sha256=sha256(fixture),result=row)


def trials(folder,image,l):
    cases = {}
    for name,blob in dict(apps=image,regions=image,**probes(image,l)).items():
        def observe(m,case,proc):
            if name=="half_frame":
                end = time.monotonic()+5
                while (case/"debug.log").read_bytes()!=b"KLQRZ":
                    require(time.monotonic()<end,"falta parada de fila")
                    time.sleep(.01)
                regs = m.command("human-monitor-command",**{"command-line":"info registers"})
                require("HLT=1" in regs and "CPL=0" in regs,"fallo fuera de reposo")
                base = int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="partial.bin")
                info = struct.unpack("<8Q",(case/"partial.bin").read_bytes())
                m.command("screendump",filename="partial.ppm")
                raw = (case/"partial.ppm").read_bytes()[15:]
                require(len(raw)==1440000 and not any(raw[720000:]),"escritura tras rechazo")
                return dict(debug="KLQRZ",tag=info[2],lines=info[4],top_sha256=sha256(raw[:720000]))
            if name in ("bad_pitch","reader_video"):
                regs = m.command("human-monitor-command",**{"command-line":"info registers"})
                require("HLT=1" in regs and "CPL=0" in regs,"parada de video")
                row = dict(debug=(case/"debug.log").read_text("ascii"))
                if name=="reader_video":
                    row["fault"] = hex(m.memory(H+l["last_fault"]))
                    require(not any(m.memory(H+l[k]) for k in ("domain_handle","rx","tx")),"baja")
                return row
            return exercise(m,case,proc,l,name)
        row = boot(folder/name,blob,observe)
        if name=="bad_pitch":
            require("amdvi_mmio_write" not in (folder/name/"trace").read_text(),"DMA antes de validar")
        elif name not in ("reader_video","half_frame"):
            verify_trace(folder/name,name,row)
        row["image_sha256"] = sha256(blob)
        cases[name] = row
        print(name,row["debug"],row.get("error"),row.get("events"),flush=True)
    return cases
