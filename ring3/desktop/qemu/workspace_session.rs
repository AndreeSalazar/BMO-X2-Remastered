//! Banco de escritorio integrado. Un turno por app y una superficie prestada.
#![no_std]
#[path="../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[path="../../input/text/src/keyboard.rs"]
#[allow(dead_code)]
mod keyboard;
#[path="../../input/text/src/field.rs"]
mod field;
mod text_glyph;
const CAPTIONS:[[u32;14];2]=include!(env!("BMO_WORKSPACE_FONT"));

use call::{request, Reply};
use field::{Field,SIZE};
use keyboard::{Edit,Layout,TextEvent,TextInput};

const TAG:u32=0x8000_0000;
const TILE:usize=0x404000;
const STATE:usize=0x402000;
const BASE:u32=0x11141b;
const BAR:u32=0x191d27;
const CARD:u32=0x202633;
const FOCUS:u32=0x52f2ed;
const INK:u32=0xd8e3eb;
const EDIT:u64=0x50000;
const LINES:usize=6;

#[repr(C)]
struct TextLine {
    len:u8, at:u8, anchor:u8, kind:u8, cells:[u16;SIZE],
}

#[repr(C)]
struct TextTile {
    lines:[TextLine;LINES], active:u8, last:u8,
}

#[repr(C)]
struct Editor {
    input:TextInput,
    lines:[Field;LINES],
}

fn stop()->! {
    unsafe { core::arch::asm!("ud2",options(noreturn)) }
}

fn note(i:usize,v:u64) {
    unsafe {(STATE as *mut u64).add(i).write_volatile(v)}
}

fn bar(x:usize,y:usize,h:usize)->u32 {
    if x%4==3 || y+h<32 {0x1b1c3e}
    else if x/4%2==0 {0x66f2cb} else {0xbca4ff}
}

#[inline(never)]
#[unsafe(export_name="app_worker")]
pub extern "C" fn worker(reply:u64,cmd:u64)->! {
    let k=STATE as *mut u64;
    let editor=(STATE+8) as *mut Editor;
    let mut changed=0;
    unsafe {
        if cmd==1 || cmd==2 {
            if k.read_volatile()!=0 { stop(); }
            k.write_volatile(cmd);
            if cmd==1 {
                // La instancia recien concedida tiene datos y superficie en cero.
                core::ptr::addr_of_mut!((*editor).input).write(TextInput::new(Layout::LatinAmerican));
            } else {
                let tile=&mut *(TILE as *mut [u32;1024]);
                for (i,p) in tile.iter_mut().enumerate() {*p=bar(i%32,i/32,4+(i%32/4*7)%23);}
            }
        } else if k.read_volatile()==1 && (cmd==3 || cmd>>9==EDIT>>9) {
            // El kernel mantiene el estado de cada app en su propia pagina RW/NX.
            let e=&mut *editor;
            if cmd==3 {
                e.input.reset_session();
            } else {
                let tile=&mut *(TILE as *mut TextTile);
                e.input.focus(true);
                e.input.word_latin(0x10000 | (cmd&0x1ff), |event| {
                    let id=tile.active as usize;
                    let Some(r)=tile.lines.get_mut(id) else {return};
                    let Some(f)=e.lines.get_mut(id) else {return};
                    match event {
                        TextEvent::Edit{key:Edit::Enter,..} => {
                            if id+1<LINES {
                                tile.active+=1;
                                if tile.active>tile.last {
                                    tile.last=tile.active;
                                    let kind=if r.kind==2 {3} else {0};
                                    if let Some(next)=tile.lines.get_mut(id+1){next.kind=kind;}
                                }
                            }
                        }
                        TextEvent::Edit{key:Edit::Up,..} => tile.active=tile.active.saturating_sub(1),
                        TextEvent::Edit{key:Edit::Down,..} => tile.active=(tile.active+1).min(tile.last),
                        TextEvent::Edit{key:Edit::Tab,..} => r.kind=(r.kind+1)&3,
                        _=>{
                            f.event(event);
                            r.len=f.len;
                            r.at=f.at;
                            r.anchor=f.anchor;
                            for (dst,&src) in r.cells.iter_mut().zip(&f.cells) {core::ptr::write_volatile(dst,src);}
                        }
                    }
                    changed=1;
                });
            }
        } else if k.read_volatile()==2 && cmd>>16==1 {
            let x=(cmd as usize&31)/4;
            let h=32-((cmd as usize>>8)&31);
            for (y,row) in (&mut *(TILE as *mut [u32;1024])).chunks_exact_mut(32).enumerate() {
                for (i,p) in row.iter_mut().enumerate().skip(x*4).take(4) {*p=bar(i,y,h);}
            }
            changed=1;
        }
    }
    let _=request(reply,1,changed,1);
    stop()
}

#[derive(Clone,Copy)]
struct Seat {x:i16,y:i16}
const MID:Seat=Seat{x:400,y:300};

struct Desk {
    page:usize, seats:[Seat;9], tokens:[u32;9], meta:u8, left:bool,
}

impl Desk {
    fn token(&self)->u32 {self.tokens.get(self.page).copied().unwrap_or(0)}
    fn seat(&self)->Seat {self.seats.get(self.page).copied().unwrap_or(MID)}

    fn turn(&mut self,cmd:u64)->bool {
        let token=self.token()&!TAG;
        if token==0 {return false;}
        let Reply(status,out)=request(token as u64,1,cmd,1);
        if status!=0 {
            if let Some(slot)=self.tokens.get_mut(self.page){*slot=0;}
            note(7,status as u64);
        }
        status!=0 || out!=0
    }

    fn close(&mut self) {
        if let Some(slot)=self.tokens.get_mut(self.page) {
            let prev=*slot&!TAG;
            if prev!=0 {
                let _=request(prev as u64,2,0,1);
                if request(prev as u64,1,0,1).0!=-2 { stop(); }
                note(6,prev as u64);
            }
            *slot=0;
        }
    }

    #[inline(never)]
    fn input(&mut self,word:u64,rx:u64)->(usize,usize) {
        let seat=self.seat();
        let token=self.token();
        if word==0x10003 || word==0x20003 {
            self.tokens=[0;9];
            self.meta=0;
            self.left=false;
            return (0,600);
        }
        if word==0x40000 {
            self.meta=0;
            if token&TAG!=0 {self.turn(3);}
            return (170,389);
        }
        if word>>16==3 {
            let x=(seat.x+word as i8 as i16).clamp(0,799);
            let y=(seat.y+(word>>8) as i8 as i16).clamp(0,599);
            if let Some(pos)=self.seats.get_mut(self.page){*pos=Seat{x,y};}
            return (seat.y.min(y) as usize,(seat.y.max(y) as usize+16).min(600));
        }
        let usb=word>>9==0x80;
        let code=word as u8;
        let down=word&256!=0;
        if usb && (code==0xe3 || code==0xe7) {
            let key=if code==0xe3 {1} else {2};
            if down {
                if self.meta==0 && token&TAG!=0 {self.turn(3);}
                self.meta|=key;
            } else {
                self.meta&=!key;
            }
            return (0,0);
        }
        let hit=word==0x20100 && !self.left;
        if word>>16==2 && code==0 {self.left=down;}
        let mut next=self.page;
        if usb && self.meta!=0 && down && (0x59..=0x61).contains(&code) {
            next=(code-0x59) as usize;
        } else if hit && (529..569).contains(&seat.y) && (177..621).contains(&seat.x) {
            let d=(seat.x-177) as usize;
            if d%50<44 {next=d/50;}
        }
        if next!=self.page {
            if token&TAG!=0 {self.turn(3);}
            self.page=next;
            self.turn(0);
            return (0,600);
        }
        let action=if hit && (8..40).contains(&seat.y) {
            if (160..270).contains(&seat.x) {0x3d}
            else if (278..391).contains(&seat.x) {0x3e}
            else if (650..787).contains(&seat.x) {0x3f} else {0}
        } else if usb && down && self.meta==0 {code} else {0};
        if (0x3d..=0x3f).contains(&action) {
            if action==0x3f {self.close();}
            else if token==0 {
                let Reply(ok,id)=request(rx+43+self.page as u64,1,0,1);
                if ok==0 {
                    if let Some(slot)=self.tokens.get_mut(self.page){
                        *slot=id as u32 | if action==0x3d {TAG} else {0};
                    }
                    self.turn((action-0x3c) as u64);
                }
            }
            return (0,600);
        }
        if token&TAG!=0 && usb && self.meta==0 && self.turn(EDIT|(word&0x1ff)) {
            return (170,389);
        }
        if token!=0 && token&TAG==0 && hit && (320..480).contains(&seat.x) && (184..344).contains(&seat.y) {
            let x=(seat.x-320) as u64/5;
            let y=(seat.y-184) as u64/5;
            if self.turn(0x10000 | y<<8 | x) {return (170,389);}
        }
        (0,0)
    }
}

struct Canvas<'a>{line:&'a mut [u32;800],y:i32}

impl Canvas<'_>{
    fn rect(&mut self,x:i32,w:i32,c:u32) {
        for n in x..x+w {if let Some(p)=self.line.get_mut(n as usize){*p=c;}}
    }

    #[inline(never)]
    fn letters(&mut self,x:i32,y:i32,word:&[u16],scale:i32,color:u32){
        if (self.y-y) as u32>=(7*scale) as u32 {return;}
        let row=((self.y-y)/scale) as usize;
        for (i,c) in word.iter().copied().enumerate(){
            let bits=text_glyph::row(c,row);
            for j in 0..5 {
                if bits&(16>>j)!=0 {self.rect(x+(i as i32*6+j)*scale,scale,color);}
            }
        }
    }

    #[inline(never)]
    fn title(&mut self,bar:bool,mut x:i32,y:i32) {
        let Some(&bits)=CAPTIONS[bar as usize].get((self.y-y) as usize) else {return};
        let mut bits=bits;
        while bits!=0 {
            if bits&1!=0 {self.rect(x,1,INK);}
            x+=1;
            bits>>=1;
        }
    }

    #[inline(never)]
    fn draw(&mut self,desk:&Desk) {
        let y=self.y;
        let token=desk.token();
        self.line.fill(BASE);
        if y<48 {
            self.line.fill(BAR);
            if (18..30).contains(&y) {self.rect(35,12,FOCUS);}
            self.title(false,172,16);
            self.title(true,290,16);
            let d=y-18;
            if token!=0 && (0..10).contains(&d) {
                self.rect(664+d,1,INK);
                self.rect(673-d,1,INK);
            }
        }
        if (520..578).contains(&y) {
            self.rect(163,472,BAR);
            for i in 0..9 {
                let x=177+i as i32*50;
                if i==desk.page && (529..569).contains(&y) {self.rect(x,44,0x243c44);}
                self.letters(x+18,537,&[49+i as u16],2,INK);
                if (558..561).contains(&y) && desk.tokens.get(i).copied().unwrap_or(0)!=0 {
                    self.rect(x+18,8,if i==desk.page {FOCUS} else {0xc29cff});
                }
            }
        }
        if token&TAG!=0 && (170..389).contains(&y) {
            self.rect(138,524,CARD);
            self.title(false,166,183);
            if y==177 {self.rect(155,4,FOCUS);}
            self.script();
        } else if token!=0 && (170..389).contains(&y) {
            self.rect(304,192,CARD);
            self.title(true,321,168);
            if (184..344).contains(&y) {
                let pixels=unsafe {&*(TILE as *const [u32;1024])};
                let start=((y-184)/5) as usize*32;
                for (i,pixel) in self.line[320..480].iter_mut().enumerate() {
                    *pixel=pixels.get(start+i/5).copied().unwrap_or(0)&0xffffff;
                }
            }
        }
        let seat=desk.seat();
        self.pointer(seat);
    }

    #[inline(never)]
    fn script(&mut self) {
        if !(215..371).contains(&self.y) {return;}
        let row=(self.y-215)/26;
        let top=215+row*26;
        let tile=unsafe {&*(TILE as *const TextTile)};
        if row>tile.last as i32 {return;}
        let Some(line)=tile.lines.get(row as usize) else {return;};
        let total=(line.len as usize).min(SIZE);
        let at=(line.at as usize).min(total) as i32;
        let mark=(line.anchor as usize).min(total) as i32;
        let x=match line.kind {2=>216,3=>190,_=>164};
        let focus=row==tile.active as i32;
        if focus {
            self.rect(158,484,BAR);
            self.rect(x+12*at.min(mark),12*(at-mark).abs(),0x345061);
        }
        let color=if line.kind==1 {FOCUS}else{INK};
        self.rect(150,3,match line.kind {1=>FOCUS,2=>0xc29cff,3=>0x9abeeb,_=>CARD});
        if let Some(text)=line.cells.get(..total){self.letters(x+2,top+4,text,2,color);}
        if focus {self.rect(x+12*at,1,FOCUS);}
    }

    #[inline(never)]
    fn pointer(&mut self,seat:Seat) {
        // Mascara de dos tonos: la punta coincide con el clic.
        #[cfg(workspace_breeze)]
        const ROWS:[u16;13]=include!(env!("BMO_WORKSPACE_CURSOR"));
        #[cfg(not(workspace_breeze))]
        const ROWS:[u16;13]=[2,10,38,150,598,2390,9558,38230,43670,614,2442,2434,640];
        let Some(&mask)=ROWS.get((self.y-seat.y as i32) as usize) else {return};
        let mut bits=mask;
        let mut x=seat.x as i32;
        while bits!=0 {
            let tone=bits&3;
            if tone!=0 {
                let color=if cfg!(workspace_breeze) {
                    if tone==1 {0x454545}else{0xf4f4f4}
                } else if tone==1 {BASE}else{FOCUS};
                self.rect(x,1,color);
            }
            bits>>=2;
            x+=1;
        }
    }

}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(reply:u64,cmd:u64)->!{
    if reply!=0 {worker(reply,cmd);}
    let mut desk=Desk{page:0,seats:[MID;9],tokens:[0;9],meta:0,left:false};
    let mut rx=if unsafe{(0x402008 as *const u32).read_volatile()}==0x20005 {0x20005} else {0x10005};
    let (mut count,mut frame)=(0u64,0u64);
    loop{
        match request(rx,1,0,0){
            Reply(0,word)=>{
                let (lo,hi)=desk.input(word,rx);
                if lo!=hi{
                    for y in lo..hi{
                        let line=unsafe{&mut *(0x402040 as *mut [u32;800])};
                        Canvas{line,y:y as i32}.draw(&desk);
                        if request(rx+4,8,y as u64,1).0!=0 {stop();}
                    }
                    frame+=1;
                    note(4,(hi-lo) as u64);
                }
                note(2,(frame<<32)|desk.page as u64);
                let p=desk.seat();
                note(3,p.x as u64 | (p.y as u64)<<16);
                note(5,(desk.token()&!TAG) as u64);
                count+=1;
                note(0,count);
            }
            Reply(-5|-6,0)=>{}
            Reply(-2,0) if rx==0x10005=>{desk.meta=0;desk.left=false;desk.tokens=[0;9];rx=0x20005;}
            _=>stop(),
        }
    }
}
