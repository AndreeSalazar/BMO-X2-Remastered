"""Contratos del diagnostico visual y USB B. Solo NASM, sin concesiones DMA."""
import json
import struct

import capstone as cs
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

ASM = "kernel/metal/boot.asm"
LD = "kernel/metal/boot.ld"
SITES = "kernel/metal/sites.json"
REPORT = "Reports/metal-probe.json"
CONFIG = "kernel/boot/limine.conf"
EFI = "build/limine/limine-binary/BOOTX64.EFI"
MODULES = [
    ("_start","boot.asm","Validar entrega y limites GOP","no_fb"),
    ("inventory","acpi.inc","Identificar aperturas y origen de tablas","no_ivrs"),
    ("match_prt","prt.inc","Cotejar dos paquetes directos de la DSDT","bad_pin"),
    ("paging","paging.inc","Aislar una sola pagina UC y contener fallos","guard"),
    ("devices","devices.inc","Validar unidad y fuentes IOAPIC","wrong_efr"),
    ("branch","branch.inc","Contar funciones y riesgos de cada rama","shared_group"),
    ("read_routes","irq.inc","Tomar muestra estable sin entregar IRQ","bad_index"),
    ("finish","display.inc","Mostrar resultado y parada","no_ivrs"),
]


B_FILES = ["kernel/usb_b/"+f+".inc" for f in ("state","members","prepare")]
B_MODULES = [
    ("record_member","members.inc","Medir cada miembro del grupo B","usb_b_extra"),
    ("prepare_b","prepare.inc","Verificar 36 paginas de denegacion y cinco indices","usb_b_short_segment"),
]


F_MODULES = [
    B_MODULES[0],
    ("quarantine","group.inc","Retirar permisos al grupo Q35 sintetico","usb_b_fence_pending"),
    ("recover_group","recover.inc","Un reset conjunto y nueva cuarentena en Q35","usb_b_fence_receipt"),
]


SURVEY = "kernel/cpu/amd/ryzen_5_5600x/"
SURVEY_CONFIG = "kernel/boot/ryzen_survey.conf"
AP_CONFIG = "kernel/boot/ryzen_ap.conf"
IPI_CONFIG = "kernel/boot/ryzen_ipi.conf"


def assemble(folder, usb_b=False, fence=False, survey=False, ap=False, ipi=False, retire=False, branch=False, owner=False, revoke=False, active=False, segment=False, route=False, gsi=False):
    folder.mkdir(parents=True)
    obj = folder/"kernel.o"
    ld = "kernel/usb_b/boot.ld" if usb_b else LD
    options = ["-DUSB_B=1"] if usb_b else []
    if gsi:
        require(not any((usb_b,fence,survey,ap,ipi,retire,branch,owner,revoke,active,segment,route)),"perfil 18")
        options.append("-DGSI18=1")
    if segment:
        require(usb_b and not any((fence,survey,ap,ipi,retire,branch,owner,revoke,active)),"perfil 14")
        options.append("-DSEGMENT14=1")
    if revoke:
        require(branch and not owner,"09 requiere solo el grupo B")
        options.append("-DCPU_REVOKE=1")
    if owner:
        require(branch,"08 requiere el grupo B")
        options.append("-DCPU_OWNER=1")
    if branch:
        require(retire,"grupo B requiere retirada")
        options.append("-DCPU_BRANCH=1")
    if retire:
        require(ipi,"retirada requiere el arranque de doce CPU")
        options.append("-DCPU_RETIRE=1")
    if ipi:
        require(ap,"IPI requiere MP")
        options.append("-DCPU_IPI=1")
    if ap:
        require(survey,"AP requiere sonda BSP")
        options.append("-DCPU_AP=1")
    if survey:
        require(not usb_b and not fence,"sonda de CPU sin PCI")
        ld = SURVEY+"diagnostics/survey.ld"
        options.append("-DCPU_SURVEY=1")
    if active:
        require(revoke,"10 requiere ECAM")
        options.append("-DCPU_ACTIVE=1")
        ld = "kernel/usb_b/active.ld"
    if route:
        require(owner and not revoke,"17 requiere 08")
        options.append("-DCPU_ROUTE=1")
        ld = "kernel/usb_b/route17.ld"
    if fence:
        require(usb_b,"se requiere el inventario de cinco miembros")
        ld = "kernel/quarantine/boot.ld"
        options.append("-DFENCE=1")
    run("nasm","-Wall","-w-reloc-rel-dword","-w-reloc-abs-dword","-w-reloc-abs-qword",
        "-Werror",*options,"-f","elf64","-I","kernel/","-MD",folder/"asm.d","-MT","kernel.o","-o",obj,ASM)
    deps = (folder/"asm.d").read_text().replace("\\\n"," ").split()[2:]
    expected = [ASM,"kernel/entry/limine.inc","kernel/entry/requests.inc",
                *["kernel/metal/"+m[1] for m in MODULES[1:]],
                "kernel/metal/profiles.inc","kernel/metal/font.inc"]
    if survey:
        expected = expected[:4]+[SURVEY+"diagnostics/survey.inc",SURVEY+"topology/parked.inc",
                                "kernel/metal/display.inc","kernel/metal/font.inc"]
    if usb_b:
        expected.extend(B_FILES)
        if segment:
            expected.append("kernel/usb_b/segment14.inc")
    if ap:
        expected.insert(-2,SURVEY+"diagnostics/master_ap.inc")
    if ipi:
        expected[-2:-2] = [SURVEY+"ipi/"+part+".inc" for part in ("memory","local","rounds")]
    if retire:
        expected[-3] = SURVEY+"diagnostics/retire.inc"
    if fence:
        expected[-1:] = ["kernel/quarantine/"+m[1] for m in F_MODULES[1:]]
    if branch:
        expected.insert(-2,"kernel/usb_b/observe.inc")
    if active:
        expected.insert(-3,"kernel/usb_b/active.inc")
    require(deps==expected,"dependencias NASM")
    config = "kernel/boot/ryzen_retire.conf" if retire else IPI_CONFIG if ipi else AP_CONFIG if ap else SURVEY_CONFIG if survey else CONFIG
    if branch:
        config = "kernel/boot/ryzen_revoke.conf" if revoke else "kernel/boot/ryzen_owner.conf" if owner else "kernel/boot/ryzen_branch.conf"
    if active:
        config = "kernel/boot/ryzen_active.conf"
    if route:
        config = "kernel/boot/ryzen_route.conf"
    hashes = {f:sha256((ROOT/f).read_bytes()) for f in deps+[ld,config]}
    args = [LLVM/"ld.lld.exe","-T",ld,"-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        address,kind,name = line.split()
        if kind.lower()!="a":
            labels[name] = int(address,16)-H
    return (folder/"entry.elf").read_bytes(), labels, hashes


def audit_headers(image, labels, usb_b=False, fence=False):
    extra = int(usb_b)
    data_pages = 44 if usb_b and not fence else 8
    frame = data_pages+1
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,2+extra),"cabecera")
    size = labels["code_end"]
    used = labels["state_end"]-PAGE
    require(0<size<=PAGE and 0<used<=PAGE and labels["_start"]==0,"presupuesto")
    loads = [(5,0,size,size),(6,1,used,data_pages*PAGE)]
    if usb_b:
        aux = labels["aux_end"]-frame*PAGE
        require(0<aux<=PAGE and labels["record_member"]==frame*PAGE,"zona privada")
        if fence:
            require("dte_pool" not in labels and labels["quarantine"]<labels["recover_group"]
                    and labels["reset_count"]==labels["results"]+148,"perfil sin DTE")
        else:
            require(labels["dte_pool"]==9*PAGE,"DTE")
        loads.append((5,frame,aux,aux))
    for n,(flags,index,length,mem) in enumerate(loads):
        va = H+index*PAGE
        require(struct.unpack_from("<II6Q",image,64+56*n)==
                (1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),"segmento")
    shoff = struct.unpack_from("<Q",image,40)[0]
    stride,count = struct.unpack_from("<HH",image,58)
    require(stride==64 and shoff+count*64==len(image) and count==6+extra,"secciones")
    sections = [struct.unpack_from("<IIQQQQ",image,shoff+i*64) for i in range(1,count)]
    require([s[1:3] for s in sections]==[(1,6),(1,3),(1,3),(8,3)]+[(1,6)]*extra+[(3,0)],"seccion imprevista")
    require([labels[k] for k in ("gates","guard","stack","root","pdpt","pd","pt")]==
            [n*PAGE for n in range(2,9)] and labels["stack_top"]==5*PAGE,"reserva")
    def read(name,size):
        a = PAGE+labels[name]
        return image[a:a+size]
    require(read("gdtr",10)==struct.pack("<HQ",15,H+labels["gdt"]) and
            read("idtr",10)==struct.pack("<HQ",511,H+2*PAGE) and
            read("gdt",16)==struct.pack("<QQ",0,0x00af9b000000ffff),"descriptores")
    result_bytes = 120+extra*32
    require(read("results",result_bytes)==b"\1"+bytes(result_bytes-1) and read("pending",32)==bytes(32)
            and read("candidates",8)==bytes([32,33,34,35,37,38,39,36]),"estado inicial")
    if fence:
        require(read("commands",18)==bytes(18) and read("acs_values",36)==bytes(36),"estado Q35")
    elif usb_b:
        require(read("segment_pages",8)==bytes([7,23,1,1,1,1,1,1]) and
                struct.unpack("<5H",read("target_rids",10))==(65,11008,11009,11011,11012)
                and read("commands",18)==bytes(18) and read("segment_pa",64)==bytes(64)
                and read("acs_values",36)==bytes(36) and read("target_offsets",20)==bytes(20),
                "reserva de grupo B")
    cells = (19+extra*4)*32
    require(labels["glyphs"]-labels["panel"]==cells and labels["complete"]-labels["glyphs"]==64*5
            and all(32<=c<=95 for c in read("panel",cells)+read("complete",64)),"panel")
    for name,widths,unit,base in (("q35_tables",(164,84,24),0xfed80000,0xe0000000),
                                  ("zen_tables",(172,314,24),0xfd500000,0xf0000000)):
        off = PAGE+labels[name]
        blobs = []
        for width in widths:
            require(struct.unpack_from("<H",image,off)[0]==width,"longitud de tabla")
            blobs.append(image[off+2:off+2+width])
            off += 2+width
        ivrs,apic,mcfg = blobs
        require(struct.unpack_from("<Q",ivrs,20)[0]==unit and struct.unpack_from("<Q",mcfg,8)[0]==base
                and struct.pack("<I",0xfec00000) in apic,"aperturas de firmware")
    return size,used


def analyze(image, labels, hashes, usb_b=False, fence=False):
    size,used = audit_headers(image,labels,usb_b,fence)
    frame = 45 if usb_b and not fence else 9
    end = (frame+int(usb_b))*PAGE
    site_file = "kernel/usb_b/sites.json" if usb_b else SITES
    report = "Reports/usb-b.json" if usb_b else REPORT
    gsi = "read_routes.recheck" in labels
    if gsi:
        require(not usb_b and not fence,"perfil 18")
        site_file = "kernel/metal/gsi18-sites.json"
        report = "Reports/gsi18.json"
    if fence:
        site_file = "kernel/quarantine/sites.json"
        report = "Reports/quarantine.json"
    if "segment14" in labels:
        require(usb_b and not fence,"perfil 14")
        site_file = "kernel/usb_b/segment14-sites.json"
        report = "Reports/usb14.json"
    rx = image[PAGE:PAGE+size]
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = list(cpu.disasm(rx,0))
    aux = b""
    if usb_b:
        aux = image[3*PAGE:3*PAGE+labels["aux_end"]-frame*PAGE]
        ops.extend(cpu.disasm(aux,frame*PAGE))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==size+len(aux) and labels["trap"] in starts,"RX")
    writes, special, edges, refs = [], [], [], []
    calls = {labels[k] for k in ("draw","span","checksum","aperture","map_read","map_page")}
    if usb_b:
        calls.add(labels["record_member"])
    allowed = set(("add and bt bts call cld cli cmovb cmp cpuid dec div hlt imul inc invlpg ja jae jb "
                   "jbe je jmp jne lea lgdt lidt lodsd loop mov movabs movsxd movzx not or out rdmsr "
                   "rep_movsb repe_cmpsb ret rol shl shr stosd stosq sub test xor").split())
    if usb_b:
        allowed.update(("adc","rep stosq"))
    if "segment14" in labels:
        targets = {labels[k]+delta for k in ("io_version","limits") for delta in (0,4)}
        targets.update((labels["stage"],labels["routes"]+8,labels["routes"]+12))
        for op in ops:
            if op.address<labels["segment14"]:
                continue
            if op.mnemonic=="call":
                require(op.operands[0].imm==labels["map_read"],"solo ventana RO")
            require(op.mnemonic in ("mov","lea","call","cmp","jne","je","ja","jae","jb","jmp",
                                    "and","shl","shr","bts","xor","inc","test","add"),"instruccion 14")
            for arg in op.operands:
                if arg.type==cs.CS_OP_MEM and arg.access&cs.CS_AC_WRITE:
                    require(arg.mem.base==cs.x86.X86_REG_RIP and op.address+op.size+op.disp in targets,
                            "escritura fuera del panel 14")
    for i in ops:
        mn = i.mnemonic
        site = f"{i.address} {mn} {i.op_str}".strip()
        require(mn in allowed or mn.replace(" ","_") in allowed,site)
        if i.group(cs.CS_GRP_JUMP) or mn in ("call","loop"):
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts,"destino "+site)
            if mn=="call":
                require(arg.imm in calls and i.address+i.size in starts,"llamada "+site)
            edges.append(f"{i.address}>{arg.imm}")
        for arg in i.operands:
            if arg.type==cs.CS_OP_MEM and arg.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+i.disp
                require(0<=dst<=end and (mn=="lea" or PAGE<=dst<=(frame*PAGE)-arg.size),"direccion "+site)
                refs.append(f"{i.address}>{dst}")
        if mn in ("call","rep movsb","stosd","stosq") or any(
                a.type==cs.CS_OP_MEM and a.access&cs.CS_AC_WRITE for a in i.operands):
            writes.append(site)
        if mn in ("cli","cld","out","hlt","cpuid","rdmsr","invlpg","lgdt","lidt","ret") or "cr" in i.op_str:
            require(i.address<PAGE or mn=="ret","sitio privilegiado auxiliar")
            special.append(site)
    require([i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"],"salida")
    io = [i.op_str for i in ops if i.mnemonic=="mov" and i.operands[0].type==cs.CS_OP_MEM
          and i.operands[0].mem.base==cs.x86.X86_REG_RBX]
    expected_io = ["dword ptr [rbx], "+v for v in ("0","1","edx","ecx","ecx","ecx","edx")]
    if gsi:
        expected_io.extend("dword ptr [rbx], "+v for v in ("ecx","ecx","ecx","edx"))
        for op in ops:
            if not labels["read_routes.recheck"]<=op.address<labels["finish"]:
                continue
            if op.mnemonic=="call":
                require(op.operands[0].imm in (labels["map_read"],labels["map_page"]),"ventana 18")
            for arg in op.operands:
                if arg.type==cs.CS_OP_MEM and arg.access&cs.CS_AC_WRITE:
                    require(op.mnemonic=="mov" and not arg.mem.index and (
                        (arg.mem.base==cs.x86.X86_REG_RBX and not arg.mem.disp and arg.size==4
                         and op.address>=labels["read_routes.select"]) or
                        (arg.mem.base==cs.x86.X86_REG_RIP and op.address+op.size+op.disp==labels["stage"]
                         and arg.size==1)),"escritura fuera de selector o fase")
    if fence:
        # No autorizar ni siquiera una escritura PCI de otro ancho o
        # un cambio del destino a los registros Status adyacentes.
        pci = [(i.address,i.bytes.hex()) for i in ops if i.address>=labels["quarantine"]
               and i.operands and i.operands[0].type==cs.x86.X86_OP_MEM
               and i.operands[0].mem.base==cs.x86.X86_REG_RBX
               and i.operands[0].access&cs.CS_AC_WRITE]
        pulse = labels["recover_group.assert_reset"]
        require(len(pci)==3 and labels["quarantine.close"]<pci[0][0]<labels["quarantine.locked"]
                and pci[0][1]=="66c743040004" and pci[1:]==[(pulse,"66c7433e4000"),
                (pulse+10,"66c7433e0000")],"bytes PCI")
        expected_io.extend(["word ptr [rbx + 4], 0x400","word ptr [rbx + 0x3e], 0x40",
                            "word ptr [rbx + 0x3e], 0"])
        for i in ops:
            if i.address<labels["quarantine"]:
                continue
            for a in i.operands:
                if a.type==cs.CS_OP_MEM and a.access&cs.CS_AC_WRITE:
                    require(i.mnemonic in ("mov","inc") and a.mem.index==0 and
                            a.mem.base in (cs.x86.X86_REG_RBX,cs.x86.X86_REG_RIP),"escritura de grupo")
                    if a.mem.base==cs.x86.X86_REG_RIP:
                        require(i.address+i.size+i.disp in [labels[n] for n in
                                ("stage","sealed_mask","reset_count")],"estado de grupo")
    require(io==expected_io,"escrituras IOAPIC o PCI")
    require([i.op_str for i in ops if i.op_str.startswith("cr")]==["cr3, rax"]*3,"CR")
    sites = json.dumps(dict(writes=writes,special=special,edges=edges,references=refs),indent=2)+"\n"
    bounds = [labels[m[0]] for m in MODULES]+[size]
    modules = {}
    regions = [(m,a,b,"metal",rx[a:b]) for m,a,b in zip(MODULES,bounds,bounds[1:])]
    if usb_b:
        parts = F_MODULES if fence else B_MODULES
        if "segment14" in labels:
            parts = parts+[("segment14","segment14.inc","Comprobar segmentos y permisos estables","usb_b_command")]
        boundaries = [labels[m[0]] for m in parts]+[labels["aux_end"]]
        for m,a,b in zip(parts,boundaries,boundaries[1:]):
            folder = "quarantine" if fence and m!=B_MODULES[0] else "usb_b"
            regions.append((m,a,b,folder,aux[a-frame*PAGE:b-frame*PAGE]))
    for (name,src,purpose,negative),a,b,folder,code in regions:
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"modulo "+name)
        if usb_b and name=="read_routes":
            negative = "usb_b_bad_index"
        if gsi and name=="read_routes":
            purpose,negative = "Releer pin, indice y ambas mitades de RTE enmascarada","changed_low"
        if fence:
            negative = {"wrong_efr":"usb_b_fence_unmarked","shared_group":"usb_b_fence_missing",
                        "usb_b_bad_index":"usb_b_fence_bad_index","usb_b_extra":"usb_b_fence_extra"}.get(negative,negative)
        modules[name] = dict(source=f"kernel/{folder}/"+src,binary="entry.elf",offset=a,bytes=b-a,
                             sha256=sha256(code),purpose=purpose,negative=negative,evidence=report,
                             allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size+len(aux),critical_bytes=size,data_bytes=(frame-1)*PAGE,state_bytes=used,sha256=sha256(image),
                dependencies=hashes,modules=modules,sites=site_file,sites_sha256=sha256(sites.encode())),sites
