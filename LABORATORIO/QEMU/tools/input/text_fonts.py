"""Prepare a small offline font atlas for the opt-in QEMU editor."""
import ast
import io
from urllib.request import urlopen

from tools.platform.platform_contract import ROOT, require, sha256

JB = "https://raw.githubusercontent.com/JetBrains/JetBrainsMono/v2.304/"
IBM = "https://raw.githubusercontent.com/IBM/plex/ba3013d72a8419a22c758cc51c44e04ac7ea565b/"
SOURCES = (
    ("JetBrainsMonoNL-Regular.ttf", JB+"fonts/ttf/JetBrainsMonoNL-Regular.ttf",
     "fb3b2575d7b0657359707993288f12a7360344d39387bb26050e276d61f6bd2a"),
    ("JetBrains-OFL.txt", JB+"OFL.txt",
     "30f0c136e3c88e422d0791acd97238870f9054a9729bc34cf2ff0d4ed8cac4ad"),
    ("IBMPlexSans-Regular.ttf", IBM+"packages/plex-sans/fonts/complete/ttf/IBMPlexSans-Regular.ttf",
     "b47ebd72b5ce53b60f909033ff84d6fc12358cc147e2981f8c321ad3f36246b6"),
    ("IBM-OFL.txt", IBM+"LICENSE.txt",
     "7e6b2818edbd8f6a01ae80641cc8f16a51080d08fb4e532be3a0b6f74adb07da"),
)
WIDTH, HEIGHT, LINE, STEP = 9, 19, 198, 12
TITLE_W, TITLE_H, TITLE_X, TITLE_Y = 48, 22, 80, 157
FONT_DIR = ROOT/"build/font-bmo"


def source(name,url,digest,fetch):
    path = FONT_DIR/name
    if not path.is_file():
        require(fetch,"Falta "+name+"; ejecuta text_live --fonts --fetch-fonts")
        with urlopen(url,timeout=20) as req:
            data=req.read(512*1024+1)
        require(sha256(data)==digest,"contenido inesperado de "+name)
        path.write_bytes(data)
    data=path.read_bytes()
    require(sha256(data)==digest,"fuente modificada: "+name)
    return data


def prepare(folder,fetch=False):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as e:
        raise ValueError("El generador de fuentes necesita Pillow en el anfitrion") from e
    FONT_DIR.mkdir(parents=True,exist_ok=True)
    mono,mono_license,sans,sans_license=(source(*row,fetch) for row in SOURCES)
    mono=ImageFont.truetype(io.BytesIO(mono),15)
    sans=ImageFont.truetype(io.BytesIO(sans),18)
    src=(ROOT/"ring3/desktop/qemu/text_glyph.rs").read_text("ascii")
    ext=ast.literal_eval(src.split("const EXT_CODES:",1)[1].split("=",1)[1].split(";",1)[0].strip()[1:])
    masks={}
    atlas=bytearray()
    for code in (*range(32,127),*ext):
        glyph=Image.new("L",(WIDTH,HEIGHT))
        ImageDraw.Draw(glyph).text((0,16),chr(code),font=mono,fill=255,anchor="ls")
        bits=[value>=112 for value in glyph.getdata()]
        require(code==32 or any(bits),"glifo sin tinta")
        masks[code]=tuple(bits)
        # Filas consecutivas de nueve bits, con padding solo al final de cada glifo.
        atlas.extend(sum(on<<n for n,on in enumerate(bits)).to_bytes(22,"little"))
    title=Image.new("L",(TITLE_W,TITLE_H))
    ImageDraw.Draw(title).text((0,17),"Texto",font=sans,fill=255,anchor="ls")
    coverage=tuple(min(3,(v+42)//85) for v in title.getdata())
    title_data=sum(v<<(i*2) for i,v in enumerate(coverage)).to_bytes(TITLE_W*TITLE_H//4,"little")
    out=folder/"font-atlas.bin"
    out.write_bytes(bytes(atlas)+title_data)
    (folder/"OFL-JetBrains.txt").write_bytes(mono_license)
    (folder/"OFL-IBM.txt").write_bytes(sans_license)
    return out,masks,coverage
