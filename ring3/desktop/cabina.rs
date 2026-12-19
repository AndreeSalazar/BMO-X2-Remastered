//! Vista previa del compositor. Solo cuenta decisiones que observo Ring 3.
#![forbid(unsafe_code)]
use super::Canvas;

const BG:u32=0x101729;
const CARD:u32=0x1a2740;
const INK:u32=0xe9f1ff;
const DIM:u32=0x9aaecb;
const LIVE:u32=0x5ef6dc;
const WAIT:u32=0xffc580;

impl Canvas<'_> {
    #[inline(never)]
    pub(super) fn cabin(&mut self, count:u16, last:u8) {
        self.rect(164,155,478,228,0x080c17);
        self.rect(166,151,468,224,BG);
        self.rect(166,151,468,3,LIVE);
        self.label(186,169,3,"CABINA",INK);
        self.rect(480,169,132,25,CARD);
        self.label(491,177,1,"RING 3 / Q35",LIVE);
        self.label(186,204,1,"OBSERVADOR DEL ESCRITORIO",DIM);

        self.rect(186,222,205,57,CARD);
        self.rect(399,222,213,57,CARD);
        self.label(198,232,1,"CAMBIOS OBSERVADOS",DIM);
        self.label(410,232,1,"ULTIMO CAMBIO",DIM);
        if ((self.y-250) as u32) < 14 {
            let digits=["0","1","2","3","4","5","6","7","8","9"];
            let mut n=count;
            for x in (0..5).rev() {
                self.label(198+x*12,250,2,digits[(n%10) as usize],INK);
                n/=10;
            }
        }
        let cause=if last==1 {"PUNTERO"}
            else if last==2 {"ESPACIO"}
            else if last==3 {"PANEL"}
            else if last==4 {"INICIO USB"}
            else {"SIN CAMBIOS"};
        self.label(410,250,2,cause,INK);
        self.label(186,298,1,"RING 0 / SIN FUENTE CONECTADA",WAIT);
        self.label(186,319,1,"AUDIO Y GPU / FUERA DE ESTA VISTA",DIM);
        self.rect(186,337,426,1,CARD);
        self.label(186,349,1,"F2 / ESC VOLVER",DIM);
    }
}
