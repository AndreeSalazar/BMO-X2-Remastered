//! Cliente del banco SMP; no forma parte de la imagen normal ni de Doom.
#![no_std]
#[allow(dead_code)]
#[path = "../audio/src/mixer.rs"]
mod mixer;
use mixer::Mixer;
#[cfg(voice_bank)]
#[allow(dead_code)]
#[path="../audio/src/order.rs"]
mod order;
#[cfg(not(voice_bank))]
use mixer::Track;

#[repr(C)]
struct Reply(i64,u64);

#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section=".call")]
extern "C" fn gate(_: u64, _: u64, _: u64, _: u64) -> Reply {
    core::arch::naked_asm!("mov rax,rcx","syscall","ret");
}

#[unsafe(naked)]
#[unsafe(no_mangle)]
unsafe extern "C" fn memset(_: *mut core::ffi::c_void, _: i32, _: usize) -> *mut core::ffi::c_void {
    core::arch::naked_asm!("mov r8,rdi","mov eax,esi","mov rcx,rdx","rep stosb","mov rax,r8","ret");
}

unsafe extern "C" {
    fn timed(handle:u64, op:u64, data:u64, selector:u64)->Reply;
}
core::arch::global_asm!(
    ".global timed",
    "timed:",
    "push r12",
    "mov r12,rsp",
    "mov esp,0x402400",
    "call gate",
    "mov rsp,r12",
    "pop r12",
    "ret",
);

#[cfg(not(voice_bank))]
const fn clip() -> [u8;512] {
    let mut d=[255;512];
    d[0]=3; d[1]=0; d[2]=64; d[3]=31;
    d[4]=248; d[5]=1; d[6]=0; d[7]=0;
    d
}
#[cfg(not(voice_bank))]
static BANK:[u8;512]=clip();

fn call(h:u64,o:u64,d:u64,s:u64)->Reply {
    unsafe { timed(h,o,d,s) }
}

#[cfg(not(restart_voice))]
fn witness(index:usize, value:u64) {
    unsafe { (0x402000 as *mut u64).add(index).write_volatile(value); }
}

fn fail() -> ! {
    unsafe { core::arch::asm!("ud2",options(noreturn)); }
}

#[cfg(not(restart_voice))]
fn parked() -> ! {
    // Banco finito: el watchdog de 500 ms termina estos contextos.
    loop { core::hint::spin_loop(); }
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(channel:u64,_finish:u64) -> ! {
    #[cfg(restart_voice)]
    restarted(channel,_finish);
    #[cfg(live_doom)]
    live_game(channel);
    #[cfg(all(voice_bank,not(restart_voice),not(live_doom)))]
    isolated(channel);
    #[cfg(not(voice_bank))]
    two_tracks(channel)
}

#[cfg(not(voice_bank))]
fn two_tracks(channel:u64)->! {
    let tag=channel&0xff;
    if call(channel,1,tag,1).0!=0 || call(channel,25_000_000,0,0).0!=0 {
        fail();
    }
    let peer=call(channel,2,0,1);
    if peer.0!=0 || peer.1!=tag^6 { fail(); }
    if tag==2 {
        witness(0,0x50524f44);
        // No publica otra generacion ni produce PCM.
        parked();
    }
    let mut m=Mixer::default();
    if !m.play(0,&BANK,0,BANK.len(),127,0) || !m.play(1,&BANK,0,BANK.len(),127,254) {
        fail();
    }
    m.route(1,Track::Secondary);
    let mut pcm=[0i16;480];
    let next=channel+256;
    if call(next,1,0,1).0!=0 { fail(); }
    for block in 0..8 {
        if call(next,500_000,0,0).0 != -4 { fail(); }
        if block==2 && !m.track_gain(Track::Effects,0) { fail(); }
        m.render(&BANK,&mut pcm);
        let [l,r,..]=pcm;
        let peaks=u64::from(m.track_peak(Track::Effects))|
                  (u64::from(m.track_peak(Track::Secondary))<<32);
        witness(2+block*2,peaks);
        witness(3+block*2,(l as u16 as u64)|((r as u16 as u64)<<16));
        witness(0,(block+1) as u64);
    }
    parked();
}

#[cfg(voice_bank)]
const BANK_BYTES:usize=11034;
#[cfg(voice_bank)]
const VALID:u64=u64::from_le_bytes(*include_bytes!(env!("BMO_PAIR_ORDER")));

#[cfg(all(voice_bank,not(live_doom)))]
fn exchange(channel:u64, outbound:u64)->u64 {
    if call(channel,1,outbound,1).0!=0 || call(channel,25_000_000,0,0).0!=0 {
        fail();
    }
    let reply=call(channel,2,0,1);
    if reply.0!=0 { fail(); }
    reply.1
}

#[cfg(voice_bank)]
fn admit(m:&mut Mixer, bank:&[u8], word:u64,generation:u16)->bool {
    let Some(order)=order::VoiceOrder::read(word,generation) else { return false; };
    if order.asset!=VALID as u16 { return false; }
    order.play(m,bank,0,BANK_BYTES)
}

#[cfg(all(voice_bank,not(restart_voice),not(live_doom)))]
fn isolated(channel:u64)->! {
    if channel&0xff==2 {
        if exchange(channel,VALID^(3<<16))!=0 ||
           exchange(channel+256,VALID|0xffff)!=0 ||
           exchange(channel+512,VALID)!=0 {
            fail();
        }
        witness(0,0x50524f44);
        parked();
    }
    // Esta hoja R/NX se presta solo al consumidor, no al productor.
    let bank=unsafe { core::slice::from_raw_parts(0x404000 as *const u8,BANK_BYTES) };
    let mut m=Mixer::default();
    if admit(&mut m,bank,exchange(channel,0),1) ||
       admit(&mut m,bank,exchange(channel+256,0),1) ||
       !admit(&mut m,bank,exchange(channel+512,0),1) {
        fail();
    }
    witness(2,2);
    let next=channel+768;
    if call(next,1,0,1).0!=0 { fail(); }
    let mut pcm=[0i16;480];
    let mut proof=0xcbf29ce484222325u64;
    for block in 0..104 {
        if call(next,500_000,0,0).0 != -4 { fail(); }
        m.render(bank,&mut pcm);
        for &value in &pcm {
            proof=(proof^u64::from(value as u16)).wrapping_mul(0x100000001b3);
        }
        witness(1,proof);
        if block==83 { witness(5,proof); }
        witness(0,block+1);
    }
    witness(3,m.voice(((VALID>>32)&0xff) as usize).is_none() as u64);
    witness(4,VALID);
    parked();
}

#[cfg(restart_voice)]
fn restarted(channel:u64,finish:u64)->! {
    let later=channel&0x40000!=0;
    let generation=if later {2} else {1};
    let volume=(VALID>>40)&127;
    let requested=if later { ((VALID^(3<<16))&!(127<<40))|((volume/2)<<40) } else { VALID };
    let stale=if later { VALID } else { VALID^(3<<16) };
    let producer=channel&0xff==2;
    let report;
    if producer {
        if later && call(channel-0x40000,1,VALID,1).0!=-2 { fail(); }
        if exchange(channel,stale)!=0 ||
           exchange(channel+256,requested|0xffff)!=0 ||
           exchange(channel+512,requested)!=0 { fail(); }
        report=requested;
    } else {
        let bank=unsafe { core::slice::from_raw_parts(0x404000 as *const u8,BANK_BYTES) };
        let mut m=Mixer::default();
        let mut pcm=[0i16;480];
        if admit(&mut m,bank,exchange(channel,0),generation) ||
           admit(&mut m,bank,exchange(channel+256,0),generation) { fail(); }
        m.render(bank,&mut pcm);
        if pcm.iter().any(|&s|s!=0) { fail(); }
        if !admit(&mut m,bank,exchange(channel+512,0),generation) { fail(); }
        let mut digest=0xcbf29ce484222325u64;
        for _ in 0..104 {
            m.render(bank,&mut pcm);
            for &s in &pcm {
                digest=(digest^u64::from(s as u16)).wrapping_mul(0x100000001b3);
            }
        }
        if m.voice(((requested>>32)&0xff) as usize).is_some() { fail(); }
        report=digest;
    }
    // Completar el cierre normal del canal, no falsear una salida del kernel.
    for i in 3..64 {
        if exchange(channel+i*256,0)!=0 { fail(); }
    }
    call(finish,3,report,1);
    fail()
}

#[cfg(live_doom)]
fn live_game(channel:u64)->! {
    #[cfg(dma_restart)]
    let later=channel==0x10104;
    #[cfg(not(dma_restart))]
    let later=false;
    if !later && (channel!=0x10004 || call(channel,1,0,1).0!=0) { fail(); }
    #[cfg(dma_restart)]
    if later {
        // El supervisor limpio la pila anterior antes de recrear el marco.
        let cleared=(0..5).all(|i| unsafe {(0x402000 as *const u64).add(i).read_volatile()}==0);
        if !cleared || call(0x10104,4,0,1).0!=-2 { fail(); }
    }
    let mut ready=false;
    for _ in 0..8 {
        match call(channel,25_000_000,0,0).0 {
            0 => { ready=true; break; }
            -4 => {}
            _ => fail(),
        }
    }
    if !ready { fail(); }
    let received=call(channel,2,0,1);
    if received.0!=0 { fail(); }
    let bank=unsafe { core::slice::from_raw_parts(0x404000 as *const u8,BANK_BYTES) };
    let mut m=Mixer::default();
    if !admit(&mut m,bank,received.1,if later {2} else {1}) { fail(); }
    witness(4,received.1);
    let next=channel+256;
    if call(next,1,0,1).0!=0 { fail(); }
    let mut out=[0i16;480];
    let mut proof=0xcbf29ce484222325u64;
    for block in 0..104 {
        if call(next,500_000,0,0).0!=-4 { fail(); }
        m.render(bank,&mut out);
        // Ventana privada del banco, 104 bloques de 480 muestras S16.
        let dst=(0x410000 as *mut i16).wrapping_add(block*480);
        for (i,&value) in out.iter().enumerate() {
            unsafe { dst.add(i).write_volatile(value); }
            proof=(proof^u64::from(value as u16)).wrapping_mul(0x100000001b3);
        }
        witness(0,(block+1) as u64);
    }
    witness(1,proof);
    witness(3,m.voice(((received.1>>32)&255) as usize).is_none() as u64);
    #[cfg(dma_output)]
    if call(next,4,0,1).0!=0 { fail(); }
    parked()
}
