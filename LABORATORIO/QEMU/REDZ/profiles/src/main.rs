//! Interactive HOST laboratory; every request is a local simulation.
use bmo_redz::{Direction, Key, Rule, Transport, Zone};
use bmo_redz_profiles::{Actor, Data, Entry, Purpose, Registry, Request};
use std::io::{self, BufRead, Read, Write};
fn entry(host: &str, peer: u32, purpose: Purpose) -> Entry<'_> {
    Entry {
        profile: 1,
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
            ms: 5000,
        },
    }
}
fn main() {
    let entries = [
        entry("www.youtube.com", 43, Purpose::Page),
        entry("i.ytimg.com", 44, Purpose::Image),
        entry("www.youtube-nocookie.com", 45, Purpose::Page),
    ];
    let owner = Actor::Owner(1);
    let mut registry = Registry::new(1, &entries).unwrap();
    println!("REDZ perfiles HOST | SIMULACION, SIN RED | youtube, imagenes y embed candidatos");
    println!(
        "listar | permitir HOST | bloquear HOST | simular HOST pagina/imagen/video/api | auditoria | revocar | salir"
    );
    let input = io::stdin();
    let mut input = input.lock();
    loop {
        print!("redz-perfiles> ");
        let _ = io::stdout().flush();
        let mut line = Vec::new();
        match (&mut input).take(512).read_until(b'\n', &mut line) {
            Ok(0) | Err(_) => break,
            _ => {}
        }
        if line.len() == 512 && line.last() != Some(&b'\n') {
            println!("DENEGADO: limite");
            break;
        }
        let Ok(text) = core::str::from_utf8(&line) else {
            println!("DENEGADO: sintaxis");
            continue;
        };
        let args: Vec<&str> = text.trim_end_matches(['\r', '\n']).split(' ').collect();
        match args.as_slice() {
            ["salir"] => break,
            ["listar"] => {
                for (entry, allowed) in registry.entries() {
                    println!(
                        "{} {:?}: {}",
                        entry.host,
                        entry.purpose,
                        if allowed {
                            "PERMISO LOCAL / RELAY PENDIENTE"
                        } else {
                            "BLOQUEADO"
                        }
                    );
                }
            }
            ["permitir", host] => println!("{:?}", registry.set(owner, 1, host, true)),
            ["bloquear", host] => println!("{:?}", registry.set(owner, 1, host, false)),
            ["revocar"] => println!("{:?}", registry.revoke_all(owner)),
            ["simular", host, purpose] => {
                let purpose = match *purpose {
                    "pagina" => Purpose::Page,
                    "imagen" => Purpose::Image,
                    "video" => Purpose::Media,
                    "api" => Purpose::Api,
                    _ => {
                        println!("DENEGADO: clase");
                        continue;
                    }
                };
                let request = Request {
                    profile: 1,
                    host,
                    purpose,
                    data: Data::PublicRead,
                    https: true,
                    port: 443,
                    transport: Transport::Tcp,
                    epoch: registry.epoch(),
                };
                println!(
                    "SIMULACION: {:?}",
                    registry.preflight(Actor::Browser(42), request)
                );
            }
            ["auditoria"] => {
                for event in registry.events() {
                    println!(
                        "#{} epoca={} perfil={} host={} motivo={:?}",
                        event.sequence,
                        event.epoch,
                        event.profile,
                        event.host(),
                        event.reason
                    );
                }
            }
            _ => println!("DENEGADO: comando exacto requerido"),
        }
        let c = registry.counters();
        println!(
            "epoca={} pendientes={} denegados={} cambios={} auditoria_rotada={}",
            registry.epoch(),
            c.pending,
            c.denied,
            c.changes,
            c.overwritten
        );
    }
}
