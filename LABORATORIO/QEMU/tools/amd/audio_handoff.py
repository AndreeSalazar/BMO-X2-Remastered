"""Verificar B con CR3 propio, marco saneado y control sin acuse."""
import re
import struct

from tools.platform.platform_contract import H, PAGE, require


def verify_handoff(m,case,metadata,raw,hold):
    s=metadata["symbols"]
    base=(m.memory(s["wait_root"])&~0xfff)-(s["wait_u_pdpt"]-H)
    require(0x100000<=base<128*1024*1024 and base%PAGE==0,"base fisica")
    phys=lambda name:base+s[name]-H
    def page(name):
        m.command("pmemsave",val=phys(name),size=PAGE,filename=name+".proof")
        data=(case/(name+".proof")).read_bytes()
        require(len(data)==PAGE,"pagina fisica incompleta")
        return data
    fields=m.memory(s["handoff_read"])&0xffffff
    ack=m.memory(s["audio_dma_ack"])
    regs=m.command("human-monitor-command",**{"command-line":"info registers"})
    cr3=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)
    total=sum(v for v, in struct.iter_unpack("<Q",raw[:PAGE]))&((1<<64)-1)
    require(any(raw[:PAGE]) and metadata["peer_sha256"]!=metadata["client_sha256"],
            "se necesitan datos y un servicio realmente distintos")
    require((m.memory(s["wait_u_pt"]+32),m.memory(s["handoff_sum"]))==(0,total),
            "A no leyo la pagina o su PTE sigue abierto")
    require(not any(page("audio_dma_pt")),"AMD-Vi conserva hojas")
    if hold:
        require((case/"debug.log").read_bytes()==b"X" and fields==0x0101 and ack==0x210 and
                cr3==phys("wait_root") and not any(page("handoff_pt"))
                and page("pcm")==raw[:PAGE],"el control reciclo sin el acuse")
        trace=(case/"trace").read_text()
        require(len(re.findall(r"amdvi_pages_inval .*?domain 0x1\b",trace))==60,
                "no se ejecuto la revocacion sin Store")
        return dict(page_bytes=PAGE,old_cpu_unmapped=True,iommu_leaves_zero=True,
                    final_ack_received=False,memory_preserved=True,recipient_ran=False)
    require((case/"debug.log").read_bytes()==b"A" and fields==0x010301 and ack==0x400
            and cr3==phys("handoff_root") and phys("handoff_root")!=phys("wait_root"),
            "sin acuse final o receptor con CR3 ajeno")
    tables={
        "handoff_root":{0:phys("handoff_pdpt")|7,511:phys("wait_h_pdpt")|3},
        "handoff_pdpt":{0:phys("handoff_pd")|7},
        "handoff_pd":{2:phys("handoff_pt")|7},
        "handoff_pt":{0:phys("handoff_peer_code")|5,2:phys("handoff_stack")|7|(1<<63),
                      4:phys("pcm")|7|(1<<63)},
    }
    for name,expected in tables.items():
        items=struct.unpack("<512Q",page(name))
        require(all((v&~0x60 if i in expected else v)==expected.get(i,0)
                    for i,v in enumerate(items)),"mapa receptor distinto: "+name)
    require(page("pcm")==bytes(PAGE-8)+struct.pack("<Q",0x4c4f414e5f424d4f),
            "B no escribio en la misma pagina limpia")
    return dict(page_bytes=PAGE,old_cpu_unmapped=True,iommu_leaves_zero=True,
                final_ack_received=True,clean_page_verified_in_cpl3=True,
                distinct_cr3=True,distinct_client_code=metadata["peer_sha256"]!=metadata["client_sha256"],
                recipient_ran=True,recipient_wrote_same_frame=True,stale_handle_rejected_by_recipient=True)
