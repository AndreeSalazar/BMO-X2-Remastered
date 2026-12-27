//! HOST console adapter: no network access or persistent policy modification.
#![forbid(unsafe_code)]
use bmo_redz_console::{Console, Origin, Status, parse};
use std::io::{self, BufRead, Read, Write};
fn display(c: &Console) {
    let text = match c.status() {
        Status::Blocked => "BLOQUEADO",
        Status::WaitingRelay => "PERMISO LOCAL / PENDIENTE RELAY REMOTO",
        Status::Ready => "RELAY VERIFICADO / ESPERA TLS",
        Status::Handshake => "NEGOCIACION TLS",
        Status::Verified => "TLS VALIDADO",
    };
    println!(
        "REDZ youtube | https://www.youtube.com:443 | {text} | epoca {}",
        c.epoch()
    );
}
fn main() {
    let mut c = Console::new(1, 2, 3).expect("local fixture IDs");
    println!("REDZ consola HOST (modelo sin sockets). redz ver/estado/permitir/bloquear youtube");
    let stdin = io::stdin();
    let mut input = stdin.lock();
    loop {
        print!("REDZ> ");
        let _ = io::stdout().flush();
        let mut line = Vec::with_capacity(97);
        let result = (&mut input).take(97).read_until(b'\n', &mut line);
        match result {
            Ok(0) | Err(_) => break,
            _ => {}
        }
        if line.len() == 97 && line.last() != Some(&b'\n') {
            println!("DENEGADO: comando excede limite");
            break;
        }
        while line.last().is_some_and(|b| *b == b'\r' || *b == b'\n') {
            line.pop();
        }
        if line == b"salir" {
            break;
        }
        match parse(&line).and_then(|cmd| c.execute(Origin::Owner(1), cmd).map(|_| ())) {
            Ok(()) => display(&c),
            Err(e) => println!("DENEGADO: {e:?}"),
        }
    }
}
