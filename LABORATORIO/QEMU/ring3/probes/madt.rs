//! Inventario ACPI x86. Recibe bytes prestados, nunca direcciones de firmware.
#![cfg_attr(target_os = "none", no_std)]
#![forbid(unsafe_code)]

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Io {
    pub id: u8,
    pub address: u32,
    pub gsi: u32,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Route {
    pub gsi: u32,
    pub flags: u16,
}

#[derive(Debug, Default)]
pub struct Inventory {
    pub lapic: u64,
    pub enabled: usize,
    pub disabled: usize,
    pub io: [Io; 8],
    pub controllers: usize,
    pub isa: [Option<Route>; 16],
    pub all_cpu_nmi: [Option<u16>; 2],
    pub unparsed: usize,
}

fn word(data: &[u8], at: usize) -> u32 {
    // Todos los llamadores validan el tamano de la estructura primero.
    u32::from_le_bytes([data[at], data[at + 1], data[at + 2], data[at + 3]])
}

fn valid_flags(flags: u16) -> bool {
    flags & !15 == 0 && flags & 3 != 2 && flags & 12 != 8
}

fn page(address: u64) -> bool {
    address != 0 && address & 4095 == 0 && address.checked_add(4096).is_some()
}

pub fn parse(data: &[u8]) -> Result<Inventory, &'static str> {
    if !(44..=65536).contains(&data.len())
        || &data[..4] != b"APIC"
        || word(data, 4) as usize != data.len()
        || data[8] == 0
    {
        return Err("cabecera");
    }
    if data.iter().fold(0u8, |a, b| a.wrapping_add(*b)) != 0 {
        return Err("checksum");
    }
    let mut out = Inventory {
        lapic: u64::from(word(data, 36)),
        ..Inventory::default()
    };
    let mut override_seen = false;
    let mut ids = [0u32; 64];
    let mut tail = &data[44..];
    while !tail.is_empty() {
        let size = *tail.get(1).ok_or("truncada")? as usize;
        if size < 2 || size > tail.len() {
            return Err("longitud");
        }
        let (rec, next) = tail.split_at(size);
        tail = next;
        match (rec[0], size) {
            (0, 8) | (9, 16) => {
                let (id, flags) = if rec[0] == 0 {
                    (u32::from(rec[3]), word(rec, 4))
                } else {
                    (word(rec, 4), word(rec, 8))
                };
                if flags & 1 == 0 {
                    out.disabled += 1;
                } else {
                    if ids[..out.enabled].contains(&id) {
                        return Err("APIC duplicado");
                    }
                    *ids.get_mut(out.enabled).ok_or("cupo CPU")? = id;
                    out.enabled += 1;
                }
            }
            (1, 12) => {
                let io = Io {
                    id: rec[2],
                    address: word(rec, 4),
                    gsi: word(rec, 8),
                };
                if !page(io.address.into())
                    || out.io[..out.controllers]
                        .iter()
                        .any(|p| p.id == io.id || p.address == io.address || p.gsi == io.gsi)
                {
                    return Err("IOAPIC");
                }
                *out.io.get_mut(out.controllers).ok_or("cupo IOAPIC")? = io;
                out.controllers += 1;
            }
            (2, 10) => {
                let flags = u16::from_le_bytes([rec[8], rec[9]]);
                if rec[2] != 0 || !valid_flags(flags) {
                    return Err("bus o flags");
                }
                let slot = out.isa.get_mut(rec[3] as usize).ok_or("IRQ")?;
                if slot.is_some() {
                    return Err("IRQ duplicada");
                }
                *slot = Some(Route {
                    gsi: word(rec, 4),
                    flags,
                });
            }
            (4, 6) => {
                let flags = u16::from_le_bytes([rec[3], rec[4]]);
                if !valid_flags(flags) || rec[5] > 1 {
                    return Err("NMI");
                }
                // Solo describir rutas universales. Las especificas quedan pendientes.
                if rec[2] != 0xff {
                    out.unparsed += 1;
                } else if out.all_cpu_nmi[rec[5] as usize].replace(flags).is_some() {
                    return Err("NMI duplicada");
                }
            }
            (5, 12) if !override_seen => {
                out.lapic = u64::from(word(rec, 4)) | (u64::from(word(rec, 8)) << 32);
                override_seen = true;
            }
            (0 | 1 | 2 | 4 | 5 | 9, _) => return Err("registro incompatible"),
            _ => out.unparsed += 1,
        }
    }
    if out.enabled == 0
        || out.controllers == 0
        || !page(out.lapic)
        || out.io[..out.controllers]
            .iter()
            .any(|p| u64::from(p.address) == out.lapic)
    {
        return Err("mapa incompleto o solapado");
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    const CPU: [u8; 8] = [0, 8, 0, 3, 1, 0, 0, 0];
    const IO: [u8; 12] = [1, 12, 5, 0, 0, 0, 192, 254, 0, 0, 0, 0];
    const IRQ: [u8; 10] = [2, 10, 0, 0, 2, 0, 0, 0, 0, 0];

    fn table(extra: &[u8]) -> Vec<u8> {
        let mut v = vec![0; 44];
        v[..4].copy_from_slice(b"APIC");
        v[8] = 5;
        v[36..40].copy_from_slice(&0xfee00000u32.to_le_bytes());
        v.extend(CPU);
        v.extend(IO);
        v.extend(extra);
        let len = v.len() as u32;
        v[4..8].copy_from_slice(&len.to_le_bytes());
        v[9] = v.iter().fold(0u8, |a, b| a.wrapping_sub(*b));
        v
    }

    #[test]
    fn valid_and_disabled() {
        let mut data = IRQ.to_vec();
        data.extend([0, 8, 0, 3, 0, 0, 0, 0]);
        data.extend([9, 16, 0, 0, 1, 1, 0, 0, 1, 0, 0, 0, 1, 1, 0, 0]);
        data.extend([0xfe, 2]);
        let r = parse(&table(&data)).unwrap();
        assert_eq!(
            (r.enabled, r.disabled, r.controllers, r.unparsed),
            (2, 1, 1, 1)
        );
        assert_eq!(r.isa[0].unwrap().gsi, 2);
    }

    #[test]
    fn invalid_size_and_checksum() {
        let mut data = table(&IRQ);
        for n in 0..data.len() {
            assert!(parse(&data[..n]).is_err());
        }
        data[10] ^= 1;
        assert_eq!(parse(&data).unwrap_err(), "checksum");
        for chunk in [&[0][..], &[1, 0], &[2, 1], &[9, 16], &[2, 2]] {
            assert!(parse(&table(chunk)).is_err());
        }
    }

    #[test]
    fn collisions() {
        for record in [
            &CPU[..],
            &IO,
            &[IRQ, IRQ].concat(),
            &[5, 12, 0, 0, 0, 0, 192, 254, 0, 0, 0, 0],
        ] {
            assert!(parse(&table(record)).is_err());
        }
    }

    #[test]
    fn invalid_routes() {
        for (at, value) in [(2, 1), (3, 16), (8, 2), (8, 8), (9, 1)] {
            let mut irq = IRQ;
            irq[at] = value;
            assert!(parse(&table(&irq)).is_err());
        }
    }

    #[test]
    fn nmi_route() {
        let nmi = [4, 6, 255, 5, 0, 1];
        assert_eq!(parse(&table(&nmi)).unwrap().all_cpu_nmi, [None, Some(5)]);
        assert!(parse(&table(&[nmi, nmi].concat())).is_err());
        assert!(parse(&table(&[4, 6, 255, 5, 0, 2])).is_err());
    }

    #[test]
    fn bounded() {
        let mut extra = Vec::new();
        for n in 0..65 {
            let mut cpu = CPU;
            cpu[3] = n + 4;
            extra.extend(cpu);
        }
        assert_eq!(parse(&table(&extra)).unwrap_err(), "cupo CPU");
    }
}
