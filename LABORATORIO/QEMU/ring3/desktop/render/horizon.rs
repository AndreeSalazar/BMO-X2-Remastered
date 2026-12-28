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

    #[inline(never)]
    fn landscape(&mut self, p: i32, y: i32) {
        #[cfg(apps)]
        if !(48..491).contains(&y) {
            self.line.fill(INK);
            return;
        }
        let sky = 0x101031 + (y as u32/4)*0x020101;
        let sun = 0xfff895 - (y as u32/2)*0x100;
        for (i, pixel) in self.line.iter_mut().enumerate() {
            let x = i as i32;
            let u = x - 400 + (p-4)*19;
            let dy = y-259;
            let mut c = sky;
            if (y*391 + x*113 + (x*y)%599) % 1931 == 0 { c = ICE; }
            if u*u + dy*dy < 109*109 && (dy < 0 || dy%16 > dy/16) { c = sun; }
            let z = x + p*73;
            let far = ((z&255)-128).abs()/2 + ((z&63)-32).abs()/2;
            if y > 267 + far { c = 0x613f89; }
            if y > 320 + (((z+121)&255)-128).abs()/2 { c = 0x342961; }
            if y > 375 {
                c = 0x251d50 - ((y-375) as u32/8)*0x010101;
                let ripple = ((y*21)&63)-32;
                if (u+ripple).abs() < 120-(y-375)/4 && y%8<2 { c = 0xba678c; }
            }
            if y > 422 - (x-400).abs()/4 + ((z&63)-32).abs()/2 { c = 0x141331; }
            if y > 490 - (x-400).abs()/4 { c = INK; }
            *pixel = c;
        }
        // Pinos en tres planos. El perfil depende de la pagina y permanece
        // inmovil entre pulsaciones. Ningun bucle continuo de animacion.
        if (300..490).contains(&y) {
            for n in 0..64 {
                let x = ((n*79+p*33) as u32%800) as i32;
                let base = 487-(x-400i32).abs()/4;
                let h = 18+((x*37)&63);
                let d = y-base+h;
                if d >= 0 && d<h+4 {
                    let r = (d%16)/4+d/8;
                    self.rect(x-r,y,2*r+1,1,INK);
                }
            }
        }
    }

    #[inline(never)]
    pub fn draw(&mut self, view: &Spaces) {
        #[cfg(app_doom_preview)]
        if view.page == 0 && view.active() {
            crate::instances::doom_full(self.line, self.y);
            return;
        }
        let seat = view.seat();
        let y = self.y;
        let p = view.page as i32;
        let accent = [MINT,0xffaa74,0xc29cff,0x77cdff,0xff84be,0xd6ef78,0xefa2ff,0x83ffba,0xffda72];
        let color = accent.get(p as usize).copied().unwrap_or(MINT);
        self.landscape(p,y);
        self.rect(0,0,800,48,INK);
        self.rect(20,15,17,17,MINT);
        self.rect(24,19,9,9,INK);
        #[cfg(apps)]
        {
            #[cfg(not(app_doom_preview))]
            self.label(165,20,1,"F4 PIXEL / F5 BARRAS / F6 CERRAR",MINT);
            #[cfg(app_doom_preview)]
            self.label(165,20,1,"SUPER 1 DOOM / ESC VOLVER",MINT);
            if view.active() {
                self.rect(304,168,192,220,INK);
                self.rect(304,168,192,3,color);
                self.label(320,357,2,"F6 / CERRAR",ICE);
                crate::instances::surface(self.line,y);
            }
        }
        self.label(50,17,2,"BMO-X2_R",ICE);
        #[cfg(not(app_doom_preview))]
        self.label(522,17,2,"F2 CABINA",if seat.panel==1 { MINT } else { ICE });
        #[cfg(not(app_doom_preview))]
        self.label(662,17,2,"F3 SISTEMA",if seat.panel==2 { MINT } else { ICE });
        self.label(359,497,2,"ESPACIO",color);
        for n in 0..9 {
            let label = "123456789".get(n..n+1).unwrap_or("");
            let x = 177 + n as i32*50;
            let on = p == n as i32;
            self.rect(x,529,44,40,if on { color } else { 0x222240 });
            self.label(x+17,542,2,label,if on { INK } else { ICE });
        }
        #[cfg(not(app_doom_preview))]
        if seat.panel != 0 {
            self.rect(166,167,468,208,INK);
            self.rect(166,167,468,4,color);
            if seat.panel == 1 {
                self.label(200,204,4,"CABINA",color);
                self.label(200,271,2,"SUPER / NUM 1-9",ICE);
                self.label(200,310,2,"ESC / VOLVER",ICE);
            } else {
                self.label(200,204,4,"SISTEMA",color);
                self.label(200,271,2,"Q35 / USB XHCI / AMD-VI",ICE);
                self.label(200,310,2,"RUST CPL3 / 800 X 600",ICE);
            }
        }
        // Punta en el pixel de seleccion. Borde oscuro incluso sobre el sol.
        let dy = y - seat.y as i32;
        if (0..16).contains(&dy) {
            let x = seat.x as i32 + if dy < 11 { 0 } else { (dy >> 1)-1 };
            let width = if dy < 11 { dy+1 } else { 5 };
            self.rect(x,y,width,1,MINT);
            self.rect(x+1,y,width-2,1,INK);
        }
    }
}
