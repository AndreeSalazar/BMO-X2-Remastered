//! HOST interactive demonstration, real monotonic timeout, no browser or network.
use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_navigation::Navigation;
use bmo_redz_profiles::{Actor, Data, Entry, Purpose, Request};
use std::{
    io::{self, BufRead, Read, Write},
    sync::mpsc,
    time::{Duration, Instant},
};
fn entry(host: &str, profile: u16, peer: u32, purpose: Purpose) -> Entry<'_> {
    Entry {
        profile,
        host,
        purpose,
        rule: Rule {
            key: Key {
                direction: Direction::Egress,
                transport: Transport::Tcp,
                zone: Zone::Internet,
                port: 443,
                service: 8,
                principal: 42,
                peer,
            },
            sessions: 1,
            bytes: 65536,
            ms: 60000,
        },
    }
}
fn main() {
    let entries = [
        entry("www.youtube.com", 1, 43, Purpose::Page),
        entry("i.ytimg.com", 1, 44, Purpose::Image),
        entry("example.com", 2, 45, Purpose::Page),
    ];
    let mut ceiling = Policy::deny_all();
    for entry in entries {
        ceiling.insert(entry.rule).unwrap();
    }
    let start = Instant::now();
    let now = || u64::try_from(start.elapsed().as_millis()).unwrap_or(u64::MAX);
    let owner = Actor::Owner(1);
    let browser = Actor::Browser(42);
    let mut nav = Navigation::new(1, 42, &entries, &ceiling, now()).unwrap();
    let (tx, rx) = mpsc::sync_channel::<Vec<u8>>(1);
    std::thread::spawn(move || {
        let input = io::stdin();
        let mut input = input.lock();
        loop {
            let mut line = Vec::new();
            match (&mut input).take(256).read_until(b'\n', &mut line) {
                Ok(0) | Err(_) => break,
                _ => {}
            }
            if line.len() == 256 && line.last() != Some(&b'\n') {
                break;
            }
            if tx.send(line).is_err() {
                break;
            }
        }
    });
    println!("REDZ navegacion HOST | SIMULACION SIN RED");
    println!(
        "redz entrar youtube [ms] | redz entrar ejemplo [ms] | redz estado | redz simular HOST pagina/imagen | redz cerrar | salir"
    );
    loop {
        let had = nav.active().is_some();
        let _ = nav.tick(now());
        if had && nav.active().is_none() {
            println!("CADUCADO: permisos temporales revocados");
        }
        print!("redz> ");
        let _ = io::stdout().flush();
        let line = if let Some(v) = nav.active() {
            match rx.recv_timeout(Duration::from_millis(v.deadline().saturating_sub(now()))) {
                Ok(line) => line,
                Err(mpsc::RecvTimeoutError::Timeout) => continue,
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
            }
        } else {
            match rx.recv() {
                Ok(line) => line,
                Err(_) => break,
            }
        };
        let Ok(text) = core::str::from_utf8(&line) else {
            println!("DENEGADO: sintaxis");
            continue;
        };
        let args: Vec<&str> = text.trim_end_matches(['\r', '\n']).split(' ').collect();
        let _ = nav.tick(now());
        match args.as_slice() {
            ["salir"] => break,
            ["redz", "entrar", site] | ["redz", "entrar", site, _] => {
                let profile = match *site {
                    "youtube" => 1,
                    "ejemplo" => 2,
                    _ => {
                        println!("DENEGADO: perfil desconocido");
                        continue;
                    }
                };
                let ttl = if let Some(t) = args.get(3) {
                    match t.parse::<u64>() {
                        Ok(t) => t,
                        Err(_) => {
                            println!("DENEGADO: plazo");
                            continue;
                        }
                    }
                } else {
                    60000
                };
                match nav.enter(owner, profile, now(), ttl) {
                    Ok(v) => println!(
                        "PERMISO TEMPORAL: perfil={} visita={} epoca={} plazo_ms={} RELAY PENDIENTE",
                        v.profile(),
                        v.serial(),
                        v.epoch(),
                        ttl
                    ),
                    Err(e) => println!("DENEGADO: {e:?}"),
                }
            }
            ["redz", "cerrar"] => {
                println!("CIERRE: {:?}", nav.revoke_all(owner, now()));
            }
            ["redz", "cerrar-pestana"] => {
                if let Some(v) = nav.active() {
                    println!("PESTANA: {:?}", nav.finish(browser, v, now()));
                }
            }
            ["redz", "estado"] => {}
            ["redz", "simular", host, kind] => {
                let Some(v) = nav.active() else {
                    println!("DENEGADO: sin visita");
                    continue;
                };
                let purpose = match *kind {
                    "pagina" => Purpose::Page,
                    "imagen" => Purpose::Image,
                    _ => {
                        println!("DENEGADO: clase");
                        continue;
                    }
                };
                let req = Request {
                    profile: v.profile(),
                    host,
                    purpose,
                    data: Data::PublicRead,
                    https: true,
                    port: 443,
                    transport: Transport::Tcp,
                    epoch: v.epoch(),
                };
                println!("SIMULACION: {:?}", nav.preflight(browser, v, req, now()));
            }
            _ => println!("DENEGADO: comando exacto requerido"),
        }
        println!(
            "ESTADO: {} | epoca={} | ultimo_cierre={:?}",
            if nav.active().is_some() {
                "TEMPORAL"
            } else {
                "BLOQUEADO"
            },
            nav.registry().epoch(),
            nav.last_close()
        );
        for (entry, approved) in nav.registry().entries() {
            println!(
                "{}: {}",
                entry.host,
                if approved {
                    "PENDIENTE RELAY"
                } else {
                    "BLOQUEADO"
                }
            );
        }
    }
    let _ = nav.revoke_all(owner, now());
    println!("SALIDA: permisos temporales retirados");
}
