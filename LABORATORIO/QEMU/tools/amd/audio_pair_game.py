"""Solo banco AMD QEMU: carga un ELF Doom en el espacio del productor."""
import json
import struct

from tools.amd.pair_contract import DIR, PAIR
from tools.doom.doom_iwad import WAD
from tools.doom.doom_launch import launch
from tools.platform.platform_contract import H, PAGE, ROOT, require, run, sha256

RAM=256*1024*1024
NX=1<<63
PT_FIRST=64
PT_COUNT=49
PCM_VA=0x410000
PCM_BLOCKS=104
PCM_FRAMES=PCM_BLOCKS*240
PCM_BYTES=PCM_FRAMES*4
PCM_PAGES=(PCM_BYTES+PAGE-1)//PAGE
TAGS=("game_code","game_const","game_data","game_stack","game_wad")
FLAGS=(5,NX|5,NX|7,NX|7,NX|5)


def payload(work,flow=False,output=False,restart=False):
    folder=work/"doom"
    folder.mkdir()
    launch(folder.resolve(),audio=5,paired=True,pair_flow=flow,pair_restart=restart)
    plan=json.loads((folder/"loader.json").read_bytes())
    wad=WAD.read_bytes()
    require(len(wad)==plan["iwad"]["bytes"] and sha256(wad)==plan["iwad"]["sha256"],"IWAD de sonda")
    bank=work/"doom.wad"
    bank.write_bytes(wad)
    segments=plan["segments"]
    commands=[
        "bits 64",
        "section .game_tables nobits alloc noexec write align=4096",
        f"global game_pts\ngame_pts: resb {PT_COUNT*PAGE}",
        "section .game_ro progbits alloc noexec nowrite align=4096",
    ]
    for i,tag in ((0,"game_code"),(1,"game_const")):
        commands.extend(("align 4096",f"global {tag}\n{tag}:",
                         f'incbin "doom/{segments[i]["payload"]}"'))
    commands.extend(("align 4096","global game_wad\ngame_wad:",'incbin "doom.wad"',
                     "section .game_data progbits alloc noexec write align=4096",
                     "global game_data\ngame_data:",f'incbin "doom/{segments[2]["payload"]}"',
                     "section .game_bss nobits alloc noexec write align=1",
                     f'resb {segments[2]["pages"]*PAGE-segments[2]["file_bytes"]}',
                     "section .game_stack nobits alloc noexec write align=4096","global game_stack\ngame_stack:",
                     f'resb {segments[3]["pages"]*PAGE}'))
    commands.extend(("section .game_pcm nobits alloc noexec write align=4096",
                     "global game_pcm",f"game_pcm: resb {PCM_PAGES*PAGE}"))
    if output:
        commands.extend(("section .game_output nobits alloc noexec write align=4096",
                         "global pair_out, pair_out_end",
                         "pair_out: resb 7*4096",
                         "pair_out_end:"))
    source=work/"game.asm"
    source.write_text("\n".join(commands)+"\n","ascii",newline="\n")
    obj=work/"game.o"
    run("nasm","-f","elf64","-I",work.as_posix()+"/","-o",obj,source)
    return obj,plan


def configure(work,script,plan,patch,output=False):
    lo=plan["segments"][0]["va"]
    hi=lo+plan["segments"][0]["file_bytes"]
    stack=plan["segments"][3]["va"]
    stacktop=plan["stack_top"]
    patch(DIR+"local/map.inc",("128*1024*1024-33*PAGE","256*1024*1024-33*PAGE"))
    patch(PAIR+"memory.inc",("    lea rdi, [root]\n    lea rsi, [low_a]",
          "    call game_map\n    lea rdi, [root]\n    lea rsi, [low_a]"),
          ("    jmp release_second",'    jmp release_second\n\nsection .policy progbits alloc exec nowrite align=4096\n%include "game_map.inc"\nsection .text'))
    patch(PAIR+"context.inc",
          ("    push 0x402ff8\n    push 0x202\n    push 0x33\n    push 0x400010",
           f"""    cmp r8d, 2
    jne .audio_frame
    push {stacktop:#x}
    push 0x202
    push 0x33
    push {plan['entry']:#x}
    mov edi, {plan['iwad']['va']:#x}
    mov esi, {plan['iwad']['bytes']}
    jmp .entered
.audio_frame:
    push 0x402ff8
    push 0x202
    push 0x33
    push 0x400010
.entered:"""),
          ("    sub rax, 0x400000\n    cmp rax, user_end-user_image",
           """    cmp rax, 0x800000
    jae verify_game_ip
    sub rax, 0x400000
    cmp rax, user_end-user_image"""),
          ("    jae bad_frame\n    mov rax, [rbp+16]",
           "    jae bad_frame\n.ip_ok:\n    mov rax, [rbp+16]"),
          ("    sub rax, CALL_SP\n    cmp rax, USER_DEPTH",
           f"    cmp rax, {stack:#x}\n    jae verify_game_sp\n    sub rax, CALL_SP\n    cmp rax, USER_DEPTH"))
    patch(PAIR+"gate.inc",
          ("    mov [rdi+48], rax\n%ifdef AMD_SURFACE",
           f"""    mov [rdi+48], rax
    add rdi, {(PCM_VA-0x400000)//PAGE*8}
    mov ecx, {PCM_PAGES}
    rep stosq
%ifdef AMD_SURFACE"""))
    script_text=script.read_text("ascii")
    script_text=script_text.replace("    voice PT_LOAD FLAGS(4);",
        """    voice PT_LOAD FLAGS(4);
    game_tables PT_LOAD FLAGS(6);
    game_ro PT_LOAD FLAGS(4);
    game_data PT_LOAD FLAGS(6);""")
    script_text=script_text.replace("    /DISCARD/",f"""    . = _start + {PT_FIRST}*4096;
    .game_tables (NOLOAD) : {{ *(.game_tables) }} :game_tables
    .game_ro ALIGN(4096) : {{ *(.game_ro) }} :game_ro
    .game_data ALIGN(4096) : {{ *(.game_data) }} :game_data
    .game_bss (NOLOAD) : {{ *(.game_bss) }} :game_data
    .game_stack (NOLOAD) : {{ *(.game_stack) }} :game_data
    .game_pcm (NOLOAD) : {{ *(.game_pcm) }} :game_data
    game_end = .;
    /DISCARD/""")
    if output:
        require(script_text.count("    game_end = .;")==1,"layout de salida")
        script_text=script_text.replace("    game_end = .;",
            "    .game_output ALIGN(4096) (NOLOAD) : { *(.game_output) } :game_data\n    game_end = .;")
        patch(PAIR+"gate.inc",("    jmp channel","    jmp pair_out_dispatch"))
    new=work/"game.ld"
    new.write_text(script_text,"ascii",newline="\n")
    maps=plan["segments"]+[dict(va=plan["iwad"]["va"],pages=(plan["iwad"]["bytes"]+PAGE-1)//PAGE)]
    fills="\n".join(f"    map_game {tag}, {area['va']//PAGE}, {area['pages']}, {flag:#x}"
                    for tag,area,flag in zip(TAGS,maps,FLAGS))
    mapper=f"""extern game_pts, game_end, game_pcm, {", ".join(TAGS)}
%macro map_game 4
    lea rdx, [%1]
    sub rdx, H
    add rdx, rbx
    mov esi, %2
    mov ecx, %3
    mov r13, %4
    call game_segment
%endmacro
game_map:
    lea rax, [game_end]
    sub rax, H
    add rax, rbx
    cmp rax, 256*1024*1024
    ja unexpected
    lea rdi, [pt+{PT_FIRST}*8]
    lea rax, [rbx+{PT_FIRST}*PAGE+3]
    bts rax, 63
    mov ecx, {PT_COUNT}
.alias:
    stosq
    add rax, PAGE
    loop .alias
    lea r12, [game_pts]
{fills}
    lea rax, [game_pcm]
    sub rax, H
    add rax, rbx
    or rax, 7
    bts rax, 63
    lea rdi, [low_b+2*PAGE+{(PCM_VA-0x400000)//PAGE*8}]
    mov ecx, {PCM_PAGES}
.pcm:
    stosq
    add rax, PAGE
    loop .pcm
    ret
game_segment:
    lea r11, [low_a+PAGE]
    or rdx, r13
.next:
    mov rax, rsi
    shr rax, 9
    mov rdi, rax
    shl rdi, 12
    lea rdi, [rbx+rdi+{PT_FIRST}*PAGE+7]
    mov [r11+rax*8], rdi
    mov [r12+rsi*8], rdx
    add rdx, PAGE
    inc rsi
    loop .next
    ret
verify_game_ip:
    cmp dword [r9+TAG], 2
    jne bad_frame
    cmp rax, {lo:#x}
    jb bad_frame
    cmp rax, {hi:#x}
    jae bad_frame
    jmp user_frame.ip_ok
verify_game_sp:
    cmp dword [r9+TAG], 2
    jne bad_frame
    cmp rax, {stacktop:#x}
    ja bad_frame
    jmp local_irq.stack
"""
    if output:
        anchor="    loop .pcm\n    ret"
        require(mapper.count(anchor)==1,"mapeo de salida ausente")
        mapper=mapper.replace(anchor,"    loop .pcm\n    jmp pair_out_map")
        mapper+='\n%include "cpu/amd/ryzen_5_5600x/pair/audio_output.inc"\n'
    (work/"game_map.inc").write_text(mapper,"ascii",newline="\n")
    return new


def verify_tables(raw,base,labels,plan,table):
    clean=bytearray(raw)
    expected={}
    pdes=set()
    areas=plan["segments"]+[dict(va=plan["iwad"]["va"],pages=(plan["iwad"]["bytes"]+PAGE-1)//PAGE)]
    for tag,area,flags in zip(TAGS,areas,FLAGS):
        for i in range(area["pages"]):
            idx=area["va"]//PAGE+i
            expected[idx]=(base+labels[tag]+i*PAGE)|flags
            pdes.add(idx//512)
    for i in pdes:
        off=labels["low_a"]+PAGE+i*8
        want=base+labels["game_pts"]+i*PAGE+7
        require(struct.unpack_from("<Q",raw,off)[0]&~0x20==want,"PDE privada de Doom")
        struct.pack_into("<Q",clean,off,0)
    for i in range(PT_COUNT):
        off=labels["pt"]+(PT_FIRST+i)*8
        want=(base+labels["game_pts"]+i*PAGE+3)|NX
        require(struct.unpack_from("<Q",raw,off)[0]&~0x60==want,"alias supervisor de PT")
        struct.pack_into("<Q",clean,off,0)
    require(len(table)==PT_COUNT*PAGE,"extension de tablas")
    for i,(pte,) in enumerate(struct.iter_unpack("<Q",table)):
        require(pte&~0x60==expected.get(i,0),"PTE de Doom distinta del ELF")
    end=labels.get("pair_out",labels["game_end"])
    require(labels["game_pcm"]%PAGE==0 and labels["game_pcm"]+PCM_PAGES*PAGE==end,
            "reserva PCM privada")
    require(all(not ((base+labels["game_pcm"]) <= (pte&0x000ffffffffff000) <
                     (base+labels["game_end"])) for pte in expected.values()),
            "Doom tiene un alias al PCM")
    return clean

def verify_pcm_leaves(raw,clean,base,labels):
    index=(PCM_VA-0x400000)//PAGE
    for i in range(PCM_PAGES):
        offset=labels["low_b"]+2*PAGE+8*(index+i)
        leaf,=struct.unpack_from("<Q",raw,offset)
        require(leaf&~0x60==((base+labels["game_pcm"]+i*PAGE)|NX|7),"PCM no es RW/NX exclusivo")
        struct.pack_into("<Q",clean,offset,0)
    return labels["low_b"]+2*PAGE+8*index
