//! Horizonte nocturno generado por filas, sin heap ni imagen precargada.
#![forbid(unsafe_code)]
use super::{Canvas, Spaces};

const INK: u32 = 0x0b0c20;
const ICE: u32 = 0xe6eaff;
const MINT: u32 = 0x5ef6dc;

impl Canvas<'_> {
    fn label(&mut self, x: i32, y: i32, k: i32, text: &str, color: u32) {
        if ((self.y - y) as u32) < (7*k) as u32 {
            self.text(x, y, k, text, color);
        }
    }

    pub fn draw(&mut self, view: &Spaces) {
        let y = self.y;
        let p = view.page as i32;
        let accent = [MINT,0xffaa74,0xc29cff,0x77cdff,0xff84be,0xd6ef78,0xefa2ff,0x83ffba,0xffda72];
        let color = accent.get(p as usize).copied().unwrap_or(MINT);
        let sky = 0x101031 + (y as u32/4)*0x020101;
        let sun = 0xffde95 - (y.saturating_sub(100).max(0) as u32/2)*0x100;
        for (i, pixel) in self.line.iter_mut().enumerate() {
            let x = i as i32;
            let u = x - 400 + (p-4)*19;
            let dy = y-259;
            let mut c = sky;
            if (y*391 + x*113 + (x*y)%599) % 1931 == 0 { c = ICE; }
            if u*u + dy*dy < 109*109 && (dy < 0 || dy%13 > dy/14) { c = sun; }
            let z = x + p*73;
            let far = ((z%244)-122).abs()/2 + ((z%86)-43).abs()/3;
            if y > 267 + far { c = 0x613f89; }
            if y > 320 + ((z%316)-158).abs()/2 { c = 0x342961; }
            if y > 375 {
                c = 0x251d50 - ((y-375) as u32/10)*0x010101;
                let ripple = (y*73%47)-24;
                if (u+ripple).abs() < 120-(y-375)/3 && y%7<2 { c = 0xba678c; }
            }
            if y > 422 - (x-400).abs()/3 + ((z%76)-38).abs()/3 { c = 0x141331; }
            if y > 490 - (x-400).abs()/4 { c = INK; }
            *pixel = c;
        }
        // Pinos en tres planos. El perfil depende de la pagina y permanece
        // inmovil entre pulsaciones. Ningun bucle continuo de animacion.
        if (300..490).contains(&y) {
            for n in 0..64 {
                let x = (n*79+p*33)%800;
                let base = 487-(x-400i32).abs()/4;
                let h = 18+(x*37)%64;
                let d = y-base+h;
                if d >= 0 && d<h+4 {
                    let r = (d%19)/3+d/10;
                    self.rect(x-r,y,2*r+1,1,INK);
                }
            }
        }
        self.rect(0,0,800,48,INK);
        self.rect(20,15,17,17,MINT);
        self.rect(24,19,9,9,INK);
        self.label(50,17,2,"BMO-X2_R",ICE);
        self.label(522,17,2,"F2 CABINA",if view.panel==1 { MINT } else { ICE });
        self.label(662,17,2,"F3 SISTEMA",if view.panel==2 { MINT } else { ICE });
        self.label(359,497,2,"ESPACIO",color);
        for (n,label) in ["1","2","3","4","5","6","7","8","9"].iter().enumerate() {
            let x = 177 + n as i32*50;
            let on = p == n as i32;
            self.rect(x,529,44,40,if on { color } else { 0x222240 });
            self.label(x+17,542,2,label,if on { INK } else { ICE });
        }
        if view.panel != 0 {
            self.rect(166,167,468,208,INK);
            self.rect(166,167,468,4,color);
            if view.panel == 1 {
                self.label(200,204,4,"CABINA",color);
                self.label(200,271,2,"SUPER / NUM 1-9",ICE);
                self.label(200,310,2,"ESC / VOLVER",ICE);
            } else {
                self.label(200,204,4,"SISTEMA",color);
                self.label(200,271,2,"Q35 / USB XHCI / AMD-VI",ICE);
                self.label(200,310,2,"RUST CPL3 / 800 X 600",ICE);
            }
        }
    }
}
