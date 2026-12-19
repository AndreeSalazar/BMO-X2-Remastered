//! Ventana de cuatro hechos. Sin coordenadas ni teclas.
#![forbid(unsafe_code)]

#[derive(Default)]
pub(super) struct Journal {
    pub entries:u8,
    pub evicted:bool,
    pub quiet:bool,
    pub notice:bool,
}
impl Journal {
    pub fn add(&mut self,code:u8)->bool {
        if code==1 && self.entries&3==1 {return false}
        self.notice|=code==3;
        self.evicted|=self.entries>=64;
        self.entries=(self.entries<<2)|code;
        true
    }
}
