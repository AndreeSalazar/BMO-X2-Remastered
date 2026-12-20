"""Descarga fijada y conversor de una sola imagen Xcursor para Q35."""
import os
import re
import struct
import tarfile
from urllib.request import urlopen

from tools.platform.platform_contract import ROOT, require, sha256

VERSION = "v2.0.1"
HOME = ROOT/"build/cursor-themes"/f"BreezeX-{VERSION}"
RELEASE = f"https://github.com/ful1e5/BreezeX_Cursor/releases/download/{VERSION}/BreezeX-Dark.tar.xz"
SOURCE = f"https://codeload.github.com/ful1e5/BreezeX_Cursor/tar.gz/refs/tags/{VERSION}"
ASSETS = {
    "BreezeX-Dark.tar.xz": (RELEASE,902444,"8cdf743466b0f1565fe5f290dd48ef4c02d91778458d0d3cc56437515255b653"),
    "BreezeX-source.tar.gz": (SOURCE,2097152,"097b4df96127437c29bbfb68dc2cb08d6001c048cb7509ea7e391ba308dcf8f1"),
}


def cache():
    HOME.mkdir(parents=True,exist_ok=True)
    for name,(url,limit,digest) in ASSETS.items():
        dst=HOME/name
        if not dst.exists():
            with urlopen(url,timeout=30) as response:
                blob=response.read(limit+1)
            require(len(blob)<=limit and sha256(blob)==digest,"descarga alterada: "+name)
            dst.write_bytes(blob)
        require(dst.stat().st_size<=limit and sha256(dst.read_bytes())==digest,"cache alterada: "+name)
    with tarfile.open(HOME/"BreezeX-source.tar.gz") as source:
        raw=source.extractfile("BreezeX_Cursor-2.0.1/LICENSE").read()
    require(b"GNU GENERAL PUBLIC LICENSE" in raw,"licencia upstream")
    (HOME/"LICENSE").write_bytes(raw)
    return HOME


def cursor_rows(path):
    with tarfile.open(path) as package:
        name="BreezeX-Dark/cursors/left_ptr"
        member=package.getmember(name)
        require(member.isfile() and member.size<192*1024,"recurso Xcursor")
        blob=package.extractfile(member).read()
    magic,header,version,count=struct.unpack_from("<4I",blob)
    require(blob[:4]==b"Xcur" and header==16 and count<=64,"cabecera Xcursor")
    matches=[pos for kind,size,pos in struct.iter_unpack("<3I",blob[16:16+12*count])
             if kind==0xfffd0002 and size==16]
    require(len(matches)==1,"tamano Xcursor")
    pos=matches[0]
    require(pos+36+1024<=len(blob),"imagen Xcursor truncada")
    chunk,typ,nominal,ver,w,h,x,y,delay=struct.unpack_from("<9I",blob,pos)
    require((chunk,typ,nominal,w,h,x,y)==(36,0xfffd0002,16,16,16,4,1),"ancla Xcursor no esperada")
    raw=struct.unpack_from("<256I",blob,pos+36)
    rows=[]
    for start in range(0,256,16):
        row=0
        for i,p in enumerate(raw[start:start+16]):
            alpha=p>>24
            rgb=(p&255)+(p>>8&255)+(p>>16&255)
            if alpha>=96:
                shade=2 if rgb*255>=432*alpha else 1
                row|=shade<<(2*i)
        rows.append(row)
    # Conservar x=4. La fila original y=1 pasa a coincidir con el clic.
    require(rows[0]==rows[14]==rows[15]==0 and any(rows[1:14]),"recorte perderia pixeles")
    return rows[1:14]


DRAW = '''
        self.breeze(seat.x as i32,y-seat.y as i32);
    }

    #[inline(never)]
    fn breeze(&mut self,x:i32,row:i32) {
        static ROWS: [u32;13] = include!("cursor.rs");
        let Some(&bits)=ROWS.get(row as usize) else { return };
        let mut left=x-4;
        let mut pixels=bits;
        while pixels!=0 {
            let shade=pixels&3;
            if shade!=0 {
                if let Some(pixel)=self.line.get_mut(left as usize) {
                    *pixel=if shade==1 {0x454545} else {0xf4f4f4};
                }
            }
            left+=1;
            pixels>>=2;
        }
    }
}
'''


def overlay(folder, rows):
    require(len(rows)==13 and all(0<=v<2**32 for v in rows),"mascara de puntero")
    stage=folder/"breeze"
    stage.mkdir()
    (stage/"cursor.rs").write_text(repr(list(rows)),"ascii")
    base=ROOT/"ring3/desktop"

    def copy(path, relative, swaps):
        origin=base/path
        raw=origin.read_text("ascii")
        def bind(match):
            value=match[1]
            chosen=swaps.get(value)
            if not chosen:
                chosen=os.path.relpath(origin.parent/value,stage).replace("\\","/")
            return f'path = "{chosen}"'
        out=re.sub(r'path\s*=\s*"([^"]+)"',bind,raw)
        (stage/relative).write_text(out,"ascii",newline="\n")

    copy("qemu/live.rs","reader.rs",{"../render/compositor.rs":"compositor.rs"})
    copy("render/compositor.rs","compositor.rs",{"horizon.rs":"horizon.rs"})
    source=(base/"render/horizon.rs").read_text("ascii")
    marker="        // Punta en el pixel de seleccion."
    require(source.count(marker)==1,"punto de sustitucion no unico")
    (stage/"horizon.rs").write_text(source.split(marker,1)[0]+DRAW,"ascii",newline="\n")
    return (stage/"reader.rs").relative_to(ROOT).as_posix()
