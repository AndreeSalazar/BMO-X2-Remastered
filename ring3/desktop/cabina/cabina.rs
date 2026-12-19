//! Vista de Cabina y ventana acotada de hechos del escritorio.
#![forbid(unsafe_code)]
use super::Canvas;

// Neon por defecto. Alternativas eligen el mismo layout al compilar.
#[cfg(not(any(cabina_grafito,cabina_menta)))]
const PALETTE:[u32;7]=[0x100c1b,0x261936,0xd5cde4,0xae9ebf,0x65edf2,0x1a112a,0x344065];
#[cfg(cabina_grafito)]
const PALETTE:[u32;7]=[0x16161a,0x24242b,0xd3d0d8,0xadaab4,0xc4b6e8,0x16161a,0xc4b6e8];
#[cfg(cabina_menta)]
const PALETTE:[u32;7]=[0x0b1020,0x1a2740,0xe9f1ff,0x9aaecb,0x5ef6dc,0x0b1020,0x5ef6dc];

pub(super) const BG:u32=PALETTE[0];
const CARD:u32=PALETTE[1];
const INK:u32=PALETTE[2];
const DIM:u32=PALETTE[3];
pub(super) const LIVE:u32=PALETTE[4];
const PANEL:u32=PALETTE[5];
const EDGE:u32=PALETTE[6];
const WAIT:u32=0xe9b86e;

// Un codigo por hecho admitido. No se guardan teclas ni coordenadas.
#[derive(Default)]
pub(super) struct Journal {
    pub total:u16,
    pub recent:[u8;4],
    pub events:bool,
    pub filter:bool,
}
impl Journal {
    pub fn record(&mut self,kind:u8) {
        // Una rafaga del puntero es un hecho, no n entradas competidoras.
        if kind==1 && self.recent[0]==1 { return; }
        self.total=self.total.saturating_add(1);
        let [a,b,c,_]=self.recent;
        self.recent=[kind,a,b,c];
    }

    pub fn lost(&self)->u16 { self.total.saturating_sub(4) }
    pub fn visible(&self,kind:u8)->bool { kind!=0 && (!self.filter || kind!=1) }
}

fn caption(kind:u8)->&'static str {
    if kind==1 {"PUNTERO EN LOTE"}
    else if kind==2 {"ESPACIO"}
    else if kind==3 {"PANEL"}
    else if kind==4 {"INVOKE -2"}
    else {"SIN CAMBIOS"}
}

impl Canvas<'_> {
    #[inline(never)]
    fn value(&mut self,x:i32,y:i32,k:i32,mut n:u16) {
        if ((self.y-y) as u32)>=(7*k) as u32 {return;}
        let digits="0123456789";
        for i in (0..5).rev() {
            let digit=(n%10) as usize;
            if let Some(text)=digits.get(digit..digit+1) { self.label(x+i*6*k,y,k,text,INK); }
            n/=10;
        }
    }

    #[inline(never)]
    pub(super) fn cabin(&mut self,j:&Journal) {
        self.rect(166,151,468,224,PANEL);
        self.rect(166,151,468,3,if self.y==153 {EDGE} else {LIVE});
        self.label(186,167,3,"CABINA",INK);
        self.label(186,201,1,"RESUMEN",if j.events {DIM} else {LIVE});
        self.label(260,201,1,"EVENTOS",if j.events {LIVE} else {DIM});
        self.rect(if j.events {260} else {186},212,42,2,LIVE);

        if j.events {
            self.label(186,225,1,if j.filter {"F8 SIN PUNTERO"} else {"F8 TODOS"},DIM);
            self.label(452,225,1,"FUERA DE VENTANA",if j.lost()!=0 {WAIT} else {DIM});
            self.value(558,225,1,j.lost());
            let mut y=241;
            let mut seq=j.total;
            for kind in j.recent {
                if j.visible(kind) {

                    self.value(198,y+5,1,seq);
                    self.label(252,y+5,1,caption(kind),if kind==4 {WAIT} else {INK});
                    y+=20;
                }
                seq=seq.saturating_sub(1);
            }
        } else {
            self.rect(186,222,426,57,CARD);
            self.label(198,232,1,"CAMBIOS OBSERVADOS",DIM);
            self.label(410,232,1,"ULTIMO CAMBIO",DIM);
            self.value(198,250,2,j.total);
            self.label(410,250,2,caption(j.recent[0]),if j.recent[0]==4 {WAIT} else {INK});
            self.label(186,298,1,"RING 0 / RECIBO DE PRUEBA",WAIT);

        }

        self.label(186,349,1,"F7 VISTA / ESC / HOST CABINA_HW",DIM);
    }
}
