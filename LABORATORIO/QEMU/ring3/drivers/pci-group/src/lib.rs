//! Politica Ring 3 de reserva de grupos PCI. No produce handles ni DMA.
#![no_std]
#![forbid(unsafe_code)]

pub const CPU_MASK: u16 = 0x0fff;
pub const GROUP_MAX: usize = 16;
pub const SUPERVISOR_ONLY: u16 = 1 << 0;
pub const FLR_BLOCKED: u16 = 1 << 1;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Device {
    pub rid: u16,
    pub vendor: u16,
    pub device: u16,
    pub class: u32,
}

impl Device {
    pub const fn restrictions(self) -> u16 {
        // No inferir que una funcion de seguridad se puede entregar al USB.
        let mut flags =
            if self.class == 0x108000 || (self.vendor == 0x1022 && self.device == 0x1486) {
                SUPERVISOR_ONLY
            } else {
                0
            };
        // Linux PCI quirks documenta bloqueos FLR en estos IDs AMD.
        if self.vendor == 0x1022 && matches!(self.device, 0x149c | 0x1487 | 0x148c) {
            flags |= FLR_BLOCKED;
        }
        flags
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Evidence {
    Unknown,
    Bad,
    Good,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scope {
    PhysicalObservation,
    Fixture,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Member {
    pub device: Device,
    pub bme_closed: Evidence,
    pub decode_closed: Evidence,
    pub irq_closed: Evidence,
    pub pending_zero: Evidence,
    pub drained: Evidence,
    pub unowned: Evidence,
    pub acs_verified: Evidence,
}

#[derive(Clone, Copy)]
pub struct Snapshot<'a> {
    pub scope: Scope,
    pub boot: u64,
    pub epoch: u64,
    pub pass: u8,
    pub members: &'a [Member],
    pub topology_closed: Evidence,
    pub ownership_boundary: Evidence,
}

#[derive(Clone, Copy)]
pub struct CpuReceipt {
    pub boot: u64,
    pub epoch: u64,
    pub ready: u16,
    pub retired: u16,
    pub same_driver_image: bool,
    pub ids: [u8; 12],
    pub ack_epoch: [u64; 12],
}

#[derive(Default, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Blockers {
    pub invalid_identity: bool,
    pub stale: bool,
    pub changed: bool,
    pub unverified_boundary: bool,
    pub cpu_incomplete: bool,
    pub observation_only: bool,
    pub bme: u16,
    pub decode: u16,
    pub irq: u16,
    pub pending: u16,
    pub drain: u16,
    pub owner: u16,
    pub acs_gap: u16,
    pub protected: u16,
    pub no_flr: u16,
}

impl Blockers {
    pub fn permits_fixture(&self) -> bool {
        !(self.invalid_identity
            || self.stale
            || self.changed
            || self.unverified_boundary
            || self.cpu_incomplete
            || self.observation_only)
            && (self.bme
                | self.decode
                | self.irq
                | self.pending
                | self.drain
                | self.owner
                | self.protected)
                == 0
        // ACS dentro de la rama no es obligatorio si la frontera completa
        // esta acreditada. Nunca inferir frontera a partir del grupo listado.
    }

    pub const fn reset_allowed(&self) -> bool {
        false
    }
}

fn cpu_matches(cpu: CpuReceipt, boot: u64, epoch: u64) -> bool {
    cpu.boot == boot
        && cpu.epoch == epoch
        && cpu.same_driver_image
        && cpu.ready == CPU_MASK
        && cpu.retired == CPU_MASK
        && cpu
            .ids
            .iter()
            .enumerate()
            .all(|(i, id)| usize::from(*id) == i)
        && cpu.ack_epoch.iter().all(|ack| *ack == epoch)
}

fn valid_devices(expected: &[Device]) -> bool {
    !expected.is_empty()
        && expected.len() <= GROUP_MAX
        && expected.iter().all(|x| {
            x.vendor != 0 && x.vendor != 0xffff && x.device != 0xffff && x.class <= 0xffffff
        })
        && expected.windows(2).all(|w| w[0].rid < w[1].rid)
}

pub fn evaluate(
    expected: &[Device],
    target: u16,
    boot: u64,
    epoch: u64,
    first: Snapshot<'_>,
    second: Snapshot<'_>,
    cpu: CpuReceipt,
) -> Blockers {
    let mut b = Blockers::default();
    if !valid_devices(expected)
        || !expected
            .iter()
            .any(|d| d.rid == target && d.class == 0x0c0330)
        || first.members.len() != expected.len()
        || second.members.len() != expected.len()
    {
        b.invalid_identity = true;
        return b;
    }
    b.observation_only = first.scope != Scope::Fixture || second.scope != Scope::Fixture;
    b.stale = boot == 0
        || epoch == 0
        || first.boot != boot
        || second.boot != boot
        || first.epoch != epoch
        || second.epoch != epoch
        || first.pass != 1
        || second.pass != 2
        || cpu.boot != boot
        || cpu.epoch != epoch;
    b.cpu_incomplete = !cpu_matches(cpu, boot, epoch);
    b.unverified_boundary = first.topology_closed != Evidence::Good
        || second.topology_closed != Evidence::Good
        || first.ownership_boundary != Evidence::Good
        || second.ownership_boundary != Evidence::Good;
    for (i, (want, (a, z))) in expected
        .iter()
        .zip(first.members.iter().zip(second.members))
        .enumerate()
    {
        let bit = 1u16 << i;
        if a.device != *want || z.device != *want {
            b.invalid_identity = true;
        }
        if a != z {
            b.changed = true;
        }
        if want.restrictions() & SUPERVISOR_ONLY != 0 {
            b.protected |= bit;
        }
        if want.restrictions() & FLR_BLOCKED != 0 {
            b.no_flr |= bit;
        }
        for (mask, ev1, ev2) in [
            (&mut b.bme, a.bme_closed, z.bme_closed),
            (&mut b.decode, a.decode_closed, z.decode_closed),
            (&mut b.irq, a.irq_closed, z.irq_closed),
            (&mut b.pending, a.pending_zero, z.pending_zero),
            (&mut b.drain, a.drained, z.drained),
            (&mut b.owner, a.unowned, z.unowned),
            (&mut b.acs_gap, a.acs_verified, z.acs_verified),
        ] {
            if ev1 != Evidence::Good || ev2 != Evidence::Good {
                *mask |= bit;
            }
        }
    }
    b
}

// Solo el laboratorio puede ejercitar una reserva logica. El futuro
// supervisor debe volver a comprobar hardware y emitir su propio handle.
#[derive(Debug, PartialEq, Eq)]
pub struct SimulationTicket {
    boot: u64,
    epoch: u64,
    owner: u64,
}

pub struct Ledger {
    boot: u64,
    epoch: u64,
    owner: Option<u64>,
    quarantined: bool,
}

impl Ledger {
    pub fn new_simulation(boot: u64, epoch: u64) -> Option<Self> {
        if boot == 0 || epoch == 0 {
            return None;
        }
        Some(Self {
            boot,
            epoch,
            owner: None,
            quarantined: false,
        })
    }
    pub fn reserve(
        &mut self,
        owner: u64,
        expected: &[Device],
        target: u16,
        first: Snapshot<'_>,
        second: Snapshot<'_>,
        cpu: CpuReceipt,
    ) -> Option<SimulationTicket> {
        if owner == 0
            || self.owner.is_some()
            || self.quarantined
            || !evaluate(expected, target, self.boot, self.epoch, first, second, cpu)
                .permits_fixture()
        {
            return None;
        }
        self.owner = Some(owner);
        Some(SimulationTicket {
            boot: self.boot,
            epoch: self.epoch,
            owner,
        })
    }
    pub fn retire(
        &mut self,
        ticket: SimulationTicket,
        cpu: CpuReceipt,
        handles_revoked: Evidence,
        mappings_cleared: Evidence,
        drained: Evidence,
    ) -> bool {
        if self.owner != Some(ticket.owner)
            || ticket.boot != self.boot
            || ticket.epoch != self.epoch
        {
            return false;
        }
        let valid = cpu_matches(cpu, self.boot, self.epoch)
            && handles_revoked == Evidence::Good
            && mappings_cleared == Evidence::Good
            && drained == Evidence::Good;
        if !valid || self.epoch == u64::MAX {
            self.quarantined = true;
            return false;
        }
        self.owner = None;
        self.epoch += 1;
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const DEV: [Device; 5] = [
        Device {
            rid: 48,
            vendor: 0x1b36,
            device: 12,
            class: 0x060400,
        },
        Device {
            rid: 256,
            vendor: 0x1b36,
            device: 5,
            class: 0xff0000,
        },
        Device {
            rid: 257,
            vendor: 0x1b36,
            device: 5,
            class: 0xff0000,
        },
        Device {
            rid: 259,
            vendor: 0x1b36,
            device: 13,
            class: 0x0c0330,
        },
        Device {
            rid: 260,
            vendor: 0x1b36,
            device: 5,
            class: 0xff0000,
        },
    ];
    fn clean(d: Device) -> Member {
        Member {
            device: d,
            bme_closed: Evidence::Good,
            decode_closed: Evidence::Good,
            irq_closed: Evidence::Good,
            pending_zero: Evidence::Good,
            drained: Evidence::Good,
            unowned: Evidence::Good,
            acs_verified: Evidence::Good,
        }
    }
    fn snap(m: &[Member], pass: u8) -> Snapshot<'_> {
        Snapshot {
            scope: Scope::Fixture,
            boot: 7,
            epoch: 1,
            pass,
            members: m,
            topology_closed: Evidence::Good,
            ownership_boundary: Evidence::Good,
        }
    }
    fn cpu() -> CpuReceipt {
        CpuReceipt {
            boot: 7,
            epoch: 1,
            ready: CPU_MASK,
            retired: CPU_MASK,
            same_driver_image: true,
            ids: core::array::from_fn(|i| i as u8),
            ack_epoch: [1; 12],
        }
    }
    #[test]
    fn incomplete_cpu_masks() {
        let m = DEV.map(clean);
        for mask in 0..CPU_MASK {
            for c in [
                CpuReceipt {
                    ready: mask,
                    ..cpu()
                },
                CpuReceipt {
                    retired: mask,
                    ..cpu()
                },
            ] {
                assert!(!evaluate(&DEV, 259, 7, 1, snap(&m, 1), snap(&m, 2), c).permits_fixture());
            }
        }
        assert!(
            !evaluate(
                &DEV,
                259,
                7,
                1,
                snap(&m, 1),
                snap(&m, 2),
                CpuReceipt {
                    same_driver_image: false,
                    ..cpu()
                }
            )
            .permits_fixture()
        );
    }
    #[test]
    fn each_cpu_identity_and_epoch() {
        let m = DEV.map(clean);
        for i in 0..12 {
            let mut c = cpu();
            c.ids[i] = (i as u8 + 1) % 12;
            assert!(!evaluate(&DEV, 259, 7, 1, snap(&m, 1), snap(&m, 2), c).permits_fixture());
            let mut c = cpu();
            c.ack_epoch[i] = 0;
            assert!(!evaluate(&DEV, 259, 7, 1, snap(&m, 1), snap(&m, 2), c).permits_fixture());
        }
    }
    #[test]
    fn each_member_must_close() {
        let m = DEV.map(clean);
        for i in 0..m.len() {
            for ev in [Evidence::Unknown, Evidence::Bad] {
                for field in 0..6 {
                    let mut bad = m;
                    match field {
                        0 => bad[i].bme_closed = ev,
                        1 => bad[i].decode_closed = ev,
                        2 => bad[i].irq_closed = ev,
                        3 => bad[i].pending_zero = ev,
                        4 => bad[i].drained = ev,
                        _ => bad[i].unowned = ev,
                    }
                    assert!(
                        !evaluate(&DEV, 259, 7, 1, snap(&bad, 1), snap(&bad, 2), cpu())
                            .permits_fixture()
                    );
                    assert!(
                        !evaluate(&DEV, 259, 7, 1, snap(&m, 1), snap(&bad, 2), cpu())
                            .permits_fixture()
                    );
                }
            }
        }
    }
    #[test]
    fn no_alias_or_scope_shortcuts() {
        let m = DEV.map(clean);
        let mut bad = DEV;
        bad[1] = bad[0];
        assert!(!evaluate(&bad, 259, 7, 1, snap(&m, 1), snap(&m, 2), cpu()).permits_fixture());
        assert!(
            !evaluate(&DEV, 259, 7, 1, snap(&m[..4], 1), snap(&m[..4], 2), cpu()).permits_fixture()
        );
        for second in [
            Snapshot {
                boot: 8,
                ..snap(&m, 2)
            },
            Snapshot {
                epoch: 2,
                ..snap(&m, 2)
            },
            Snapshot {
                pass: 1,
                ..snap(&m, 2)
            },
            Snapshot {
                ownership_boundary: Evidence::Unknown,
                ..snap(&m, 2)
            },
            Snapshot {
                scope: Scope::PhysicalObservation,
                ..snap(&m, 2)
            },
        ] {
            assert!(!evaluate(&DEV, 259, 7, 1, snap(&m, 1), second, cpu()).permits_fixture());
        }
    }
    #[test]
    fn amd_security_function_is_not_owned_by_usb() {
        let mut dev = DEV;
        dev[1] = Device {
            rid: 256,
            vendor: 0x1022,
            device: 0x1486,
            class: 0x108000,
        };
        dev[3] = Device {
            rid: 259,
            vendor: 0x1022,
            device: 0x149c,
            class: 0x0c0330,
        };
        dev[4] = Device {
            rid: 260,
            vendor: 0x1022,
            device: 0x1487,
            class: 0x040300,
        };
        let m = dev.map(clean);
        let b = evaluate(&dev, 259, 7, 1, snap(&m, 1), snap(&m, 2), cpu());
        assert_eq!(b.protected, 2);
        assert_eq!(b.no_flr, 24);
        assert!(!b.permits_fixture());
        assert!(!b.reset_allowed());
    }
    #[test]
    fn one_ticket_then_quarantine_or_advance() {
        let m = DEV.map(clean);
        let mut l = Ledger::new_simulation(7, 1).unwrap();
        let t = l
            .reserve(10, &DEV, 259, snap(&m, 1), snap(&m, 2), cpu())
            .unwrap();
        assert!(
            l.reserve(11, &DEV, 259, snap(&m, 1), snap(&m, 2), cpu())
                .is_none()
        );
        assert!(l.retire(t, cpu(), Evidence::Good, Evidence::Good, Evidence::Good));
        assert!(
            l.reserve(10, &DEV, 259, snap(&m, 1), snap(&m, 2), cpu())
                .is_none()
        );
        let mut l = Ledger::new_simulation(7, 1).unwrap();
        let t = l
            .reserve(10, &DEV, 259, snap(&m, 1), snap(&m, 2), cpu())
            .unwrap();
        assert!(!l.retire(t, cpu(), Evidence::Good, Evidence::Good, Evidence::Unknown));
        assert!(
            l.reserve(10, &DEV, 259, snap(&m, 1), snap(&m, 2), cpu())
                .is_none()
        );
    }
}
