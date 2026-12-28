//! Adaptador de banco. Solo recibe una copia por stdin.
#[path = "../../ring3/probes/madt.rs"]
mod madt;
use std::io::{self, Read};

fn main() -> Result<(), &'static str> {
    let mut input = Vec::new();
    io::stdin()
        .take(65537)
        .read_to_end(&mut input)
        .map_err(|_| "lectura")?;
    let inv = madt::parse(&input)?;
    println!("lapic {}", inv.lapic);
    println!("enabled {}", inv.enabled);
    println!("disabled {}", inv.disabled);
    println!("unparsed {}", inv.unparsed);
    println!("inventory_bytes {}", size_of::<madt::Inventory>());
    for (lint, routing) in inv.all_cpu_nmi.iter().enumerate() {
        if let Some(flags) = routing {
            println!("nmi {} {}", lint, flags);
        }
    }
    for io in &inv.io[..inv.controllers] {
        println!("io {} {} {}", io.id, io.address, io.gsi);
    }
    for (irq, item) in inv.isa.iter().enumerate() {
        if let Some(r) = item {
            println!("isa {} {} {}", irq, r.gsi, r.flags);
        }
    }
    Ok(())
}
