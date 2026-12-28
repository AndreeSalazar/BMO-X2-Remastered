//! HOST-only browser smoke test: Windows TCP, own HTTP+REDZ handler.
#![forbid(unsafe_code)]
use bmo_red_transport::service::LocalServer;
use bmo_redz::{self as rz, Key, MAX_IMAGE, compile, encode};
use std::{
    io::{Read, Write},
    net::{Ipv4Addr, Shutdown, TcpListener},
    time::{Duration, Instant},
};
const ALLOW: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\n";
const DENY: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 1 ms 20000\n";
const CEILING: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\n";
fn run() -> Result<(), String> {
    let arg = std::env::args().nth(1);
    let denied = match arg.as_deref() {
        Some("allow") => false,
        Some("deny-egress") => true,
        _ => return Err("allow or deny-egress".into()),
    };
    let p = compile(if denied { DENY } else { ALLOW }).map_err(|e| format!("{e:?}"))?;
    let ceiling = compile(CEILING).map_err(|e| format!("{e:?}"))?;
    let key = p
        .rules()
        .find(|r| r.key.direction == rz::Direction::Ingress)
        .ok_or("no ingress rule")?
        .key;
    let mut image = [0; MAX_IMAGE];
    let n = encode(&p, &mut image).map_err(|e| format!("{e:?}"))?;
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 8080)).map_err(|e| e.to_string())?;
    listener.set_nonblocking(true).map_err(|e| e.to_string())?;
    println!(
        "READY HOST 127.0.0.1:8080 mode={}",
        if denied { "deny-egress" } else { "allow" }
    );
    std::io::stdout().flush().map_err(|e| e.to_string())?;
    let start = Instant::now();
    let mut epoch = 0u64;
    while start.elapsed() < Duration::from_secs(45) && epoch < 16 {
        match listener.accept() {
            Ok((mut socket, peer)) => {
                epoch += 1;
                if !peer.ip().is_loopback() {
                    continue;
                }
                socket
                    .set_read_timeout(Some(Duration::from_secs(2)))
                    .map_err(|e| e.to_string())?;
                socket
                    .set_write_timeout(Some(Duration::from_secs(2)))
                    .map_err(|e| e.to_string())?;
                let now = start.elapsed().as_millis() as u64;
                // Dedicated loopback fixture, no real identity authentication.
                let mut service = LocalServer::load(
                    &image[..n],
                    &ceiling,
                    key,
                    Key {
                        direction: rz::Direction::Egress,
                        ..key
                    },
                    epoch,
                    now,
                )
                .map_err(|e| format!("{e:?}"))?;
                service.open(now).map_err(|e| format!("{e:?}"))?;
                let mut out = [0; 512];
                for _ in 0..64 {
                    let mut chunk = [0; 128];
                    let n = match socket.read(&mut chunk) {
                        Ok(n) if n > 0 => n,
                        _ => break,
                    };
                    let now = start.elapsed().as_millis() as u64;
                    match service.feed(key, &chunk[..n], now, &mut out) {
                        Ok(None) => {}
                        Ok(Some(n)) => {
                            socket.write_all(&out[..n]).map_err(|e| e.to_string())?;
                            println!("REDZ_AUTHORIZED response_bytes={n}");
                            break;
                        }
                        Err(e) => {
                            println!("REDZ_REJECTED {e:?} response_bytes=0");
                            break;
                        }
                    }
                }
                let _ = socket.shutdown(Shutdown::Both);
                std::io::stdout().flush().map_err(|e| e.to_string())?;
            }
            Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                std::thread::sleep(Duration::from_millis(10))
            }
            Err(e) => return Err(e.to_string()),
        }
    }
    Ok(())
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
