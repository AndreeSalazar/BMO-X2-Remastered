//! HOST console adapter: no network access or persistent policy modification.
#![forbid(unsafe_code)]
use bmo_redz_console::{Command, Console, Origin, Status, parse};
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
    println!(
        "REDZ consola HOST (modelo sin sockets). redz red/permisos/verificar/revocar; redz ver/estado/permitir/bloquear youtube"
    );
    let (mut accepted, mut denied) = (0u64, 0u64);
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
        match parse(&line).and_then(|cmd| c.execute(Origin::Owner(1), cmd).map(|_| cmd)) {
            Ok(cmd) => {
                accepted = accepted.saturating_add(1);
                display(&c);
                match cmd {
                    Command::Network => println!(
                        "RED: HOST sin sockets; NIC/IP/DNS no verificados; salida directa denegada."
                    ),
                    Command::Permissions => println!(
                        "DESTINO REGISTRADO: youtube (HTTPS:443, relay remoto obligatorio); otros denegados."
                    ),
                    Command::Verify => println!(
                        "VERIFICACION LOGICA: estado {:?}; no prueba TLS fisico ni Internet.",
                        c.status()
                    ),
                    Command::Block => {
                        println!("REVOCACION: permiso local retirado, ruta y lease invalidados.")
                    }
                    _ => {}
                }
            }
            Err(e) => {
                denied = denied.saturating_add(1);
                println!("DENEGADO: {e:?}");
            }
        }
        println!(
            "AUDITORIA: aceptados={accepted} denegados={denied} epoca={}",
            c.epoch()
        );
    }
}
