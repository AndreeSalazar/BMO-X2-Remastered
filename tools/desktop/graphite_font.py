"""Create a bounded UI atlas from the same IBM Plex Sans used by Texto."""
import io

from tools.input.text_fonts import FONT_DIR,SOURCES,source
from tools.platform.platform_contract import require,sha256

# Label numbers are a local build contract with style/graphite.rs.
LABELS = ("BMO","Pixel","Barras","Cabina","Sistema","Espacios","Vista r\u00e1pida",
          "Q35","Esc: volver","Aplicaci\u00f3n","1","2","3","4","5","6","7","8","9")
HEIGHT=14


def prepare(folder,fetch=False,labels=LABELS):
    try:
        from PIL import Image,ImageDraw,ImageFont
    except ImportError as e:
        raise ValueError("Grafito necesita Pillow para preparar las fuentes en el anfitrion") from e
    FONT_DIR.mkdir(parents=True,exist_ok=True)
    raw,license=(source(*entry,fetch) for entry in SOURCES[2:])
    font=ImageFont.truetype(io.BytesIO(raw),14)
    texts=sorted(set("".join(labels)))
    records=[]
    data=bytearray()
    for c in texts:
        advance=round(font.getlength(c))
        require(0<advance<=16,"ancho de glifo Plex")
        raster=Image.new("L",(advance,HEIGHT))
        ImageDraw.Draw(raster).text((0,12),c,font=font,fill=255,anchor="ls")
        values=[min(3,(v+42)//85) for v in raster.getdata()]
        if any(values):
            top=min(i//advance for i,v in enumerate(values) if v)
            end=max(i//advance for i,v in enumerate(values) if v)+1
        else:
            top=end=0
        pitch=(advance+3)//4
        require(len(data)<1024,"atlas fuera del offset de glifo")
        records.append(len(data)|(advance<<10)|(top<<15)|(end<<19))
        for y in range(top,end):
            row=values[y*advance:(y+1)*advance]
            data.extend(sum(n<<(i*2) for i,n in enumerate(row)).to_bytes(pitch,"little"))
    out=folder/"graphite-font.rs"
    ends=[0]
    letters=[]
    for label in labels:
        letters.extend(texts.index(c) for c in label)
        ends.append(len(letters))
    require(ends[-1]<256,"indices de etiquetas")
    out.write_text(
        f"const GLYPHS: &[u32] = &{records};\n"+
        f"const DATA: &[u8] = &{list(data)};\n"+
        f"const LETTERS: &[u8] = &{letters};\n"+
        f"const ENDS: &[u8] = &{ends};\n",
        "ascii",newline="\n"
    )
    (folder/"OFL-IBM.txt").write_bytes(license)
    return out,sha256(out.read_bytes())

def prepare_script_labels(folder,fetch=False):
    """Two compact IBM Plex masks for the integrated screenwriting guest."""
    from PIL import Image,ImageDraw,ImageFont
    FONT_DIR.mkdir(parents=True,exist_ok=True)
    raw,license=(source(*entry,fetch) for entry in SOURCES[2:])
    font=ImageFont.truetype(io.BytesIO(raw),11)
    words=[]
    for label in ("Guion","Barras"):
        require(font.getbbox(label,anchor="ls")[2]<=32,"titulo de Guion fuera del atlas")
        image=Image.new("L",(32,HEIGHT))
        ImageDraw.Draw(image).text((0,12),label,font=font,fill=255,anchor="ls")
        words.append([sum((image.getpixel((x,y))>=96)<<x for x in range(32)) for y in range(HEIGHT)])
    path=folder/"script-labels.rs"
    path.write_text(str(words),"ascii")
    (folder/"OFL-IBM.txt").write_bytes(license)
    return path,sha256(path.read_bytes())
