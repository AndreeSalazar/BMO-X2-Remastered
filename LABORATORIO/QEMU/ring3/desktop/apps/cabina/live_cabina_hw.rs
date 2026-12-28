//! Inventario visible del perfil Q35. Solo salida por la puerta conocida.
#![no_std]
#[path="../../../input/call.rs"]
#[allow(dead_code)]
mod call;
mod cabina_theme;
#[path = "../../render/typeface.rs"]
mod typeface;
use call::{request, expect, Reply};
use cabina_theme::{BG,CARD,DIM,INK,LIVE,PANEL,WAIT};

#[cfg(cabina_tabs)]
mod cabina_journal;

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
    fn paint(&mut self,open:bool,page:u8,#[cfg(cabina_tabs)] tab:u8,#[cfg(cabina_tabs)] log:&cabina_journal::Journal){
        self.line.fill(BG);
        self.label(24,20,2,"BMO-X2_R / CABINA",INK);
        #[cfg(not(cabina_tabs))]
        self.label(358,20,2,"HARDWARE",LIVE);
        self.label(635,20,1,"FUENTE / QEMU",DIM);
        self.rect(24,53,752,2,LIVE);
        if !open{
            self.label(64,185,3,"F2 ABRIR CABINA",INK);
            return;
        }
        #[cfg(cabina_tabs)]
        {
            for (i,name) in ["RESUMEN","HARDWARE","EVENTOS"].iter().enumerate(){
                self.label(356+80*i as i32,24,1,name,if i==usize::from(tab){LIVE}else{DIM});
            }
            self.label(32,556,1,"F7 VISTA / F8 DETALLE O FILTRO / ESC",DIM);
            if tab!=1 {
                self.overview(tab,log);
                return;
            }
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
        #[cfg(cabina_tabs)]
        {
            let title=if page==0 {"1 VCPU"} else if page==1 {"128 MIB"}
                else if page==2 {"Q35"} else if page==3 {"TECLADO"}
                else if page==4 {"VGA VIRTUAL"} else {"NO MEDIDO"};
            self.label(244,125,3,title,INK);
            self.label(244,205,1,"FUENTE QEMU / NO ES METAL",DIM);
            if page==1 {
                self.label(244,284,2,"92 KIB / IMAGEN BMO",LIVE);
                self.label(244,319,1,"VGA APARTE / RAM FISICA NO PROBADA",WAIT);
            }
        }
        #[cfg(not(cabina_tabs))]
        {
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

    #[cfg(cabina_tabs)]
    #[inline(never)]
    fn overview(&mut self,tab:u8,log:&cabina_journal::Journal){
        self.rect(24,76,752,448,PANEL);
        if tab==0 {
            self.label(48,112,2,"RESUMEN",DIM);
            self.label(48,177,3,"BMO EN QEMU",INK);
            self.label(48,258,1,"USB Y VGA / ESTA SESION",LIVE);
            return;
        }
        self.label(48,112,2,if log.quiet {"EVENTOS / SIN PUNTERO"}else{"EVENTOS / TODOS"},DIM);
        if log.notice {self.label(48,177,2,"INVOKE -2 / AVISO FIJO",WAIT);}
        if log.evicted { self.label(48,214,1,"HAY EVENTOS FUERA DE VENTANA",WAIT); }
        let mut entries=log.entries;
        let mut y=257;
        while entries!=0 {
            let code=entries&3;
            if code!=1 || !log.quiet {
                let text=if code==1 {"PUNTERO AGRUPADO"}
                         else if code==2 {"VISTA O DISPOSITIVO"}
                         else {"RECHAZO DE PRUEBA"};
                self.label(48,y,1,text,INK);
                y+=25;
            }
            entries>>=2;
        }
        #[cfg(cabina_delegate)]
        {
            self.rect(48,372,704,1,LIVE);
            self.label(48,386,2,"DELEGACION / QEMU ANTERIOR",LIVE);
            self.label(48,413,1,env!("BMO_CABINA_READY"),INK);
            self.label(48,436,1,env!("BMO_CABINA_PROGRESS"),INK);
            self.label(48,459,1,env!("BMO_CABINA_DONE"),INK);
            self.label(48,488,1,"SIN MEDIR / ESPERA, IRQ, METAL",DIM);
        }
        #[cfg(cabina_audio)]
        {
            self.rect(48,372,704,1,LIVE);
            self.label(48,386,2,"AUDIO / BANCO QEMU ANTERIOR",LIVE);
            self.label(48,419,1,env!("BMO_CABINA_DOOM"),INK);
            self.label(48,445,1,env!("BMO_CABINA_MIXER"),INK);
            self.label(48,480,1,"RECIBO IMPORTADO / NO ES AUDIO EN VIVO",DIM);
        }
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
    #[cfg(cabina_tabs)]
    let mut tab=0u8;
    #[cfg(cabina_tabs)]
    let mut log=cabina_journal::Journal::default();
    loop {
        match request(rx,1,0,0) {
            Reply(0,word)=>{
                let change=if word==0x10003 || word==0x20003 {
                    held=0;
                    #[cfg(cabina_tabs)]
                    {
                        let reply=request((rx+4)^0x30000,8,0,1);
                        note(1,reply.0 as u64);
                        expect(reply,-2);
                        log.add(3);
                    }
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
                        else {
                            #[cfg(not(cabina_tabs))]
                            {
                                if bit==2 {page=if page==5 {0}else{page+1};}
                                else {page=if page==0 {5}else{page-1};}
                                true
                            }
                            #[cfg(cabina_tabs)]
                            {
                                if bit==2 {
                                    tab=if tab==2 {0}else{tab+1};
                                    log.add(2);
                                    true
                                } else if tab==1 {
                                    page=if page==5 {0}else{page+1};
                                    log.add(2);
                                    true
                                } else if tab==2 { log.quiet=!log.quiet;true }
                                else {false}
                            }
                        }
                    }
                } else {
                    #[cfg(cabina_tabs)]
                    { word>>16==3 && log.add(1) && open && tab==2 && !log.quiet }
                    #[cfg(not(cabina_tabs))]
                    { false }
                };
                if change {
                    for y in 0..600{
                        let line=unsafe{&mut *(0x402040 as *mut [u32;800])};
                        Canvas{line,y}.paint(open,page,#[cfg(cabina_tabs)] tab,#[cfg(cabina_tabs)] &log);
                        expect(request(rx+4,8,y as u64,1),0);
                    }
                    frame+=1;
                    let stamp=frame<<32|u64::from(open)<<8|u64::from(page);
                    #[cfg(cabina_tabs)]
                    let stamp=stamp|u64::from(tab)<<16;
                    note(2,stamp);
                }
                #[cfg(cabina_tabs)]
                note(3,u64::from(log.entries)|u64::from(log.evicted)<<8|u64::from(log.quiet)<<9);
                seen+=1;
                note(0,seen);
            }
            Reply(-5 | -6,0)=>{}
            Reply(-2,0) if rx==0x10005=>{held=0;rx=0x20005;}
            _=>unsafe{core::arch::asm!("ud2",options(noreturn))},
        }
    }
}
