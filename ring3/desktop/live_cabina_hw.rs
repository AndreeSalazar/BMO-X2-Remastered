//! Inventario visible del perfil Q35. Solo salida por la puerta conocida.
#![no_std]
#[path="../input/call.rs"]
#[allow(dead_code)]
mod call;
mod cabina_theme;
mod typeface;
use call::{request, expect, Reply};
use cabina_theme::{BG,CARD,DIM,INK,LIVE,PANEL,WAIT};

const SECTIONS:[&str;6]=["CPU","RAM","PCI","USB","GPU","DESCONOCIDO"];

pub struct Canvas<'a>{line:&'a mut [u32;800],y:i32}

impl Canvas<'_>{
    fn rect(&mut self,x:i32,y:i32,w:i32,h:i32,c:u32){
        if (self.y-y) as u32>=h as u32 {return}
        for i in x..x+w {
            if let Some(p)=self.line.get_mut(i as usize){*p=c;}
        }
    }

    fn label(&mut self,x:i32,y:i32,k:i32,s:&str,c:u32){
        if ((self.y-y) as u32)<(7*k) as u32{self.text(x,y,k,s,c);}
    }

    #[inline(never)]
    fn paint(&mut self,open:bool,page:u8){
        self.line.fill(BG);
        self.label(24,20,2,"BMO-X2_R / CABINA",INK);
        self.label(358,20,2,"HARDWARE",LIVE);
        self.label(635,20,1,"FUENTE / QEMU",DIM);
        self.rect(24,53,752,2,LIVE);
        if !open{
            self.label(64,185,3,"F2 / HARDWARE",INK);
            return;
        }
        self.rect(24,76,178,448,PANEL);
        self.rect(218,76,558,448,PANEL);
        self.label(38,98,1,"DISPOSITIVOS",DIM);
        for (n,name) in SECTIONS.iter().enumerate(){
            let y=128+(n as i32)*51;
            if n==usize::from(page) {
                self.rect(32,y,161,32,CARD);
                self.rect(32,y,3,32,LIVE);
            }
            self.label(44,y+10,1,name,if n==usize::from(page){LIVE}else{INK});
        }
        let detail=if page==0 {
            ["CPU / PERFIL","1 VCPU","CONFIGURADO","TOPOLOGIA FISICA / NO MEDIDA"]
        } else if page==1 {
            ["MEMORIA RAM","128 MIB","CONFIGURADA EN QEMU","PRUEBA DE CELDAS / NO EJECUTADA"]
        } else if page==2 {
            ["BUS PCI","Q35","PERFIL DE LA VM","CENSO COMPLETO / PENDIENTE"]
        } else if page==3 {
            ["ENTRADA USB","TECLADO","EVENTO RECIBIDO EN BMO","DISPOSITIVOS FISICOS / NO MEDIDOS"]
        } else if page==4 {
            ["GRAFICOS","VGA VIRTUAL","SALIDA DEL PANEL","GPU FISICA / DESCONOCIDA"]
        } else {
            ["FUENTES FALTANTES","NO MEDIDO","RAM FISICA / SENSORES / GPU","ALMACENAMIENTO / RED / AUDIO"]
        };
        self.label(244,104,2,detail[0],INK);
        self.label(244,170,4,detail[1],INK);
        self.label(244,230,1,detail[2],LIVE);
        self.rect(244,276,506,1,CARD);
        self.label(244,311,1,"ESTADO DE VERIFICACION",DIM);
        self.label(244,347,2,detail[3],WAIT);
        if page==1 {
            self.label(244,389,1,"RESERVA DE IMAGEN BMO / 92 KIB",INK);
            self.label(244,410,1,"APERTURA VGA / FUERA DE LA RAM BMO",DIM);
        }
        self.label(244,470,1,"INVENTARIO DEL INVITADO / NO ES METAL",DIM);
        self.label(32,556,1,"F2 ABRIR / F7 SIGUIENTE / F8 ANTERIOR / ESC VOLVER",DIM);
    }
}

fn note(n:usize,value:u64){
    unsafe {(0x402000 as *mut u64).add(n).write_volatile(value);}
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start()->! {
    let (mut seen,mut frame,mut page,mut held,mut open)=(0u64,0u64,1u8,0u8,false);
    let mut rx=0x10005;
    loop {
        match request(rx,1,0,0) {
            Reply(0,word)=>{
                let change=if word==0x10003 || word==0x20003 {
                    held=0;
                    true
                } else if word>>9==0x80 {
                    let code=word as u8;
                    let bit=if code==0x3b {1}
                        else if code==0x40 {2}
                        else if code==0x41 {4}
                        else if code==0x29 {8}
                        else {0};
                    if bit==0 {false}
                    else if word&256==0 {held&=!bit;false}
                    else if held&bit!=0 {false}
                    else {
                        held|=bit;
                        if bit==1 {open=!open;true}
                        else if !open {false}
                        else if bit==8 {open=false;true}
                        else if bit==2 {page=if page==5 {0}else{page+1};true}
                        else {page=if page==0 {5}else{page-1};true}
                    }
                } else {false};
                if change {
                    for y in 0..600{
                        let line=unsafe{&mut *(0x402040 as *mut [u32;800])};
                        Canvas{line,y}.paint(open,page);
                        expect(request(rx+4,8,y as u64,1),0);
                    }
                    frame+=1;
                    note(2,frame<<32|u64::from(open)<<8|u64::from(page));
                }
                seen+=1;
                note(0,seen);
            }
            Reply(-5 | -6,0)=>{}
            Reply(-2,0) if rx==0x10005=>{held=0;rx=0x20005;}
            _=>unsafe{core::arch::asm!("ud2",options(noreturn))},
        }
    }
}
