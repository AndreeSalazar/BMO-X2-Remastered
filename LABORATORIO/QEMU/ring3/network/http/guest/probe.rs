#![no_std]
#![forbid(unsafe_op_in_unsafe_fn)]
use bmo_red_http::{h1,redz::{HttpIngress,Reject,Route}};
use bmo_redz::{self as rz,compile,encode,Policy,Key,MAX_IMAGE};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>)->! {loop{core::hint::spin_loop();}}
const REQ:&str="redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 1 bytes 200 ms 20\n";
const CEILING:&str="redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 2 bytes 400 ms 30\n";
const GET:&[u8]=b"GET /health HTTP/1.1\r\nHost: bmo.test\r\n\r\n";
const ROUTE:Route<'static>=Route{service:7,method:b"GET",host:b"bmo.test",target:b"/health",max_body:0};
fn run(mode:u64)->Option<u64>{
    let p=compile(REQ).ok()?;
    let ceiling=compile(CEILING).ok()?;
    let key=p.rules().next()?.key;
    let mut image=[0u8;MAX_IMAGE];let n=encode(&p,&mut image).ok()?;
    if mode==2 {
        return matches!(HttpIngress::load(&image[..n],&Policy::deny_all(),1,0,ROUTE),Err(Reject::Policy(rz::Error::Denied))).then_some(0x200);
    }
    if mode==3 {
        image[4]=2;
        return matches!(HttpIngress::load(&image[..n],&ceiling,1,0,ROUTE),Err(Reject::Policy(rz::Error::Version))).then_some(0x300);
    }
    if mode!=1{return Some(0x400);}
    let mut b=HttpIngress::load(&image[..n],&ceiling,1,0,ROUTE).ok()?;
    let session=b.open(key,0).ok()?;
    let mut mask=0u64;
    let result=b.receive(&session,key,GET,1,|request|{
        if request.target!=b"/health"||request.body!=h1::Body::Empty{return false;}
        let mut out=[0u8;128];
        h1::write::response(&mut out,200,b"OK").ok().and_then(|n|h1::response(&out[..n],h1::RequestContext::Ordinary,false).ok()).is_some_and(|r|r.status==200&&r.body==h1::Body::Fixed(b"OK"))
    }).ok()?;
    if result{mask|=1;}
    if b.receive(&session,Key{peer:9,..key},GET,2,|_|true)==Err(Reject::Policy(rz::Error::Ticket)){mask|=2;}
    if b.receive(&session,key,b"x",2,|_|true)==Err(Reject::Wire(bmo_red_http::Error::NeedMore)){mask|=4;}
    if b.receive(&session,key,GET,2,|_|true)==Err(Reject::Policy(rz::Error::Ticket)){mask|=8;}
    let s=b.open(key,3).ok()?;
    if b.receive(&s,key,b"GET /other HTTP/1.1\r\nHost: bmo.test\r\n\r\n",3,|_|true)==Err(Reject::Route){mask|=16;}
    let s=b.open(key,4).ok()?;b.revoke(2).ok()?;
    if b.receive(&s,key,GET,4,|_|true)==Err(Reject::Policy(rz::Error::Epoch)){mask|=32;}
    Some(0x100|mask)
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode:u64)->u64 {run(mode).unwrap_or(0xdead)}
