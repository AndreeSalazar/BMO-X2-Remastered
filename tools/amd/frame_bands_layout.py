"""Geometria del ensayo de cuadro completo, sin tablas de paginas adicionales."""
from tools.platform.platform_contract import PAGE

INPUT_PAGES = 250
BAND_BYTES = 300 * 800 * 4
BAND_PAGES = (BAND_BYTES + PAGE - 1) // PAGE
OLD_PAGES = 2 * BAND_PAGES
INPUT_FIRST = 30
DRAFT_FIRST = INPUT_FIRST + INPUT_PAGES
OLD_FIRST = DRAFT_FIRST + 2 * BAND_PAGES
LIMIT = OLD_FIRST + OLD_PAGES
SOURCE_INDEX = 8
DRAFT_INDEX = 264
assert SOURCE_INDEX + INPUT_PAGES <= DRAFT_INDEX
assert DRAFT_INDEX + BAND_PAGES <= 512


def ptes(leaf):
    half = 0 if leaf == 19 else 1
    return ({SOURCE_INDEX+j:(INPUT_FIRST+j,5) for j in range(INPUT_PAGES)}
            | {DRAFT_INDEX+j:(DRAFT_FIRST+half*BAND_PAGES+j,7) for j in range(BAND_PAGES)})


def map_code():
    lines=[]
    for which,side in enumerate(("low_a","low_b")):
        for tag,index,first,count,rights in (
                ("src",SOURCE_INDEX,INPUT_FIRST,INPUT_PAGES,5),
                ("dst",DRAFT_INDEX,DRAFT_FIRST+which*BAND_PAGES,BAND_PAGES,7)):
            label=f".{side}_{tag}"
            lines.extend((f"    lea rdi, [{side}+2*PAGE+{index*8}]",
                          f"    lea rax, [rbx+{first}*PAGE+{rights}]","    bts rax, 63",
                          f"    mov ecx, {count}",label+":","    stosq","    add rax, PAGE",
                          f"    loop {label}"))
    return lines


def unmap_code():
    # RDI apunta a la hoja del cliente retirado. RAX ya es cero.
    return [f"    lea rdi, [rdi+{SOURCE_INDEX*8}]",f"    mov ecx, {INPUT_PAGES}","    rep stosq",
            f"    add rdi, {(DRAFT_INDEX-SOURCE_INDEX-INPUT_PAGES)*8}",
            f"    mov ecx, {BAND_PAGES}","    rep stosq"]
