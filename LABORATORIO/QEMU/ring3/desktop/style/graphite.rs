//! Grafito: superficies lisas, texto suavizado y un acento de foco.
#![forbid(unsafe_code)]
use super::{Canvas,Spaces};
use crate::chrome_geometry::{TOP,hover};
use crate::palette::{INK,FOCUS,OCCUPIED};
include!(env!("BMO_GRAPHITE_FONT"));

const BASE:u32=0x11141b;
const BAR:u32=0x191d27;
const CARD:u32=0x202633;
const HOVER:u32=0x303a4b;
const ON:u32=0x243c44;

fn mix(bg:u32,fg:u32,a:u32)->u32 {
    let n=4-a;
    let rb=(((bg&0xff00ff)*n+(fg&0xff00ff)*a)>>2)&0xff00ff;
    let g=(((bg&0x00ff00)*n+(fg&0x00ff00)*a)>>2)&0x00ff00;
    rb|g
}

impl Canvas<'_> {
    #[inline(never)]
    fn word(&mut self, label:usize, mut x:i32, y:i32, bg:u32) {
        let row=self.y-y;
        if !(0..14).contains(&row) { return; }
        let Some([start,end])=ENDS.get(label..label+2) else { return; };
        let Some(letters)=LETTERS.get(*start as usize..*end as usize) else { return; };
        for &id in letters {
            let Some(&bits)=GLYPHS.get(id as usize) else { return; };
            let offset=(bits&1023) as usize;
            let w=((bits>>10)&31) as i32;
            let top=((bits>>15)&15) as i32;
            let end=(bits>>19) as i32;
            if (top..end).contains(&row) {
                let pitch=(w+3)/4;
                for col in 0..w {
                    let i=offset+((row-top)*pitch+col/4) as usize;
                    let mask=DATA.get(i).copied().unwrap_or(0) as u32;
                    let shade=(mask>>((col&3)*2))&3;
                    if shade!=0 {
                        self.rect(x+col,self.y,1,1,mix(bg,INK,if shade==3 {4} else {shade}));
                    }
                }
            }
            x+=w;
        }
    }

    #[inline(never)]
    fn card(&mut self,x:i32,y:i32,w:i32,h:i32,color:u32) {
        let d=self.y-y;
        if (d as u32) < h as u32 {
            let round=(3-d.min(h-1-d)).max(0);
            self.rect(x+round,self.y,w-2*round,1,color);
        }
    }

    #[inline(never)]
    pub(super) fn standard(&mut self, view:&Spaces) {
        let seat=view.seat();
        let under=hover(seat.x,seat.y,seat.panel,view.active());
        let y=self.y;
        self.line.fill(BASE);
        if y<48 {
            self.rect(0,0,800,48,BAR);
            self.rect(0,47,800,1,CARD);
            self.card(22,16,14,16,FOCUS);
            self.word(0,46,16,BAR);
            for (i,&(a,b)) in TOP.iter().enumerate() {
                if i<2 && seat.panel!=0 { continue; }
                let active=i>=2 && seat.panel==i as u8-1;
                let bg=if active {ON} else if under==10+i as u8 {HOVER} else {BAR};
                self.card(a as i32,8,(b-a) as i32,32,bg);
                self.word(i+1,a as i32+14,16,bg);
            }
        }
        if y>=491 {
            self.word(5,375,503,BASE);
            self.card(163,520,472,58,BAR);
            for i in 0..9 {
                let x=177+i as i32*50;
                let active=view.page as usize==i;
                let bg=if active {ON} else if under==i as u8+1 {HOVER} else {BAR};
                self.card(x,529,44,40,bg);
                self.word(10+i,x+18,537,bg);
                let dot=if active {FOCUS} else {OCCUPIED};
                if view.tokens.get(i).copied().unwrap_or(0)!=0 {
                    self.rect(x+18,558,8,3,dot);
                }
            }
        }
        if seat.panel!=0 {
            self.card(166,167,468,208,CARD);
            self.card(184,181,4,18,FOCUS);
            self.word(if seat.panel==1 {3} else {4},198,183,CARD);
            self.word(if seat.panel==1 {6} else {7},190,248,CARD);
            self.word(8,190,292,CARD);
        } else if view.active() {
            self.card(304,168,192,220,CARD);
            self.rect(314,176,3,6,FOCUS);
            self.word(9,324,170,CARD);
            self.card(465,169,29,15,if under==14 {HOVER} else {CARD});
            let d=y-173;
            if (0..7).contains(&d) {
                self.rect(476+d,y,1,1,INK);
                self.rect(482-d,y,1,1,INK);
            }
            crate::instances::surface(self.line,y);
        }
    }
}
