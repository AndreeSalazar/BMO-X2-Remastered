//! Marco, botones y nueve espacios para el perfil Noche.
#![forbid(unsafe_code)]
use super::{Canvas,Spaces};
use crate::chrome_geometry::{TOP,hover};
use crate::palette::{BASE,BAR,SURFACE,HOVER,BORDER,INK,FOCUS,OCCUPIED};

impl Canvas<'_> {
    #[inline(never)]
    fn control(&mut self,x:i32,y:i32,w:i32,h:i32,flags:u8) {
        if (self.y-y) as u32 >= h as u32 { return; }
        let edge = if flags&2!=0 { FOCUS } else { BORDER };
        self.rect(x,self.y,w,1,edge);
        if self.y!=y && self.y!=y+h-1 {
            self.rect(x+1,self.y,w-2,1,if flags&1!=0 {HOVER} else {SURFACE});
        }
    }

    #[inline(never)]
    pub(super) fn standard(&mut self, view: &Spaces) {
        let seat=view.seat();
        let under=hover(seat.x,seat.y,seat.panel,view.active());
        let y=self.y;
        self.line.fill(BASE);
        if (48..491).contains(&y) {
            let center=400+(view.page as i32-4)*28;
            let wide=240-(y-270).abs();
            self.rect(center-wide,y,wide*2,1,SURFACE);
        }
        if y<48 {
            self.rect(0,0,800,48,BAR);
            self.rect(0,47,800,1,BORDER);
            self.label(22,17,2,"BMO-X2_R",INK);
            for (i,(&(a,b),name)) in TOP.iter().zip(["F4 PIXEL","F5 BARRAS","F2 CABINA","F3 SISTEMA"].iter()).enumerate() {
                if i<2 && seat.panel!=0 { continue; }
                self.control(a as i32,8,(b-a) as i32,32,
                    u8::from(under==10+i as u8) | (u8::from(i>=2 && seat.panel==i as u8-1)<<1));
                self.label(a as i32+8,17,2,name,INK);
            }
        }
        if (491..600).contains(&y) {
            self.rect(0,491,800,109,BASE);
            self.label(360,505,2,"ESPACIOS",INK);
            for (i,name) in ["1","2","3","4","5","6","7","8","9"].iter().enumerate() {
                let x=177+i as i32*50;
                let active=view.page as usize==i;
                self.control(x,529,44,40,u8::from(under==i as u8+1)|(u8::from(active)<<1));
                self.label(x+17,538,2,name,if active {FOCUS} else {INK});
                if view.tokens.get(i).copied().unwrap_or(0)!=0 {
                    self.rect(x+18,558,8,4,OCCUPIED);
                }
            }
            self.label(320,580,1,"SUPER + NUM 1-9",INK);
        }
        if seat.panel!=0 {
            self.rect(166,167,468,208,SURFACE);
            self.rect(166,167,468,2,FOCUS);
            self.rect(167,169,466,43,BAR);
            self.label(188,185,2,if seat.panel==1 {"CABINA"} else {"SISTEMA"},INK);
            self.label(188,248,2,if seat.panel==1 {"VISTA RAPIDA"} else {"Q35 / USB XHCI / AMD-VI"},INK);
            self.label(188,292,2,"ESC / VOLVER",FOCUS);
        } else if view.active() {
            self.rect(304,168,192,220,SURFACE);
            self.rect(304,168,192,1,FOCUS);
            self.rect(305,169,190,15,BAR);
            self.label(312,173,1,"APLICACION",INK);
            self.control(465,169,30,15,u8::from(under==14));
            self.label(478,173,1,"X",INK);
            crate::instances::surface(self.line,y);
        }
    }
}
