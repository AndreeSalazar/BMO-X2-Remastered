//! Reparto de bandas pendientes. No es el planificador global de CPU.
#![forbid(unsafe_code)]

const MAX_LANES: usize = 3;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Ticket {
    pub epoch: u16,
    pub band: u16,
    pub core: u8,
}

pub struct Batch {
    epoch: u16,
    total: u16,
    next: u16,
    done: u16,
    lanes: u8,
    cores: [u8; MAX_LANES],
    running: [Option<Ticket>; MAX_LANES],
}

impl Batch {
    pub fn new(epoch: u16, total: u16, owner: u8) -> Option<Self> {
        if epoch == 0 || total == 0 { return None; }
        Some(Self { epoch, total, next: 0, done: 0, lanes: 1,
                    cores: [owner, 0, 0], running: [None; MAX_LANES] })
    }

    /// Un participante ya admitido reclama otra banda solo cuando se libera.
    pub fn claim(&mut self, core: u8) -> Option<Ticket> {
        let lane = self.cores[..self.lanes as usize].iter().position(|&v| v == core)?;
        self.take(lane)
    }

    /// El proveedor acredita que este nucleo fisico esta libre.
    /// Ayudar no mueve la banda de un participante que ya esta trabajando.
    pub fn share(&mut self, core: u8, available: bool) -> Option<Ticket> {
        let lane = self.lanes as usize;
        if !available || self.next == self.total || lane == MAX_LANES
            || self.cores[..lane].contains(&core)
            || self.running[..lane].iter().any(Option::is_none)
        {
            return None;
        }
        self.cores[lane] = core;
        self.lanes += 1;
        self.take(lane)
    }

    fn take(&mut self, lane: usize) -> Option<Ticket> {
        if self.next == self.total || self.running[lane].is_some() { return None; }
        let ticket = Ticket { epoch: self.epoch, band: self.next, core: self.cores[lane] };
        self.next += 1;
        self.running[lane] = Some(ticket);
        Some(ticket)
    }

    /// Un acuse solo libera su propio turno; antiguos y duplicados no avanzan.
    pub fn complete(&mut self, received: Ticket) -> bool {
        let Some(slot) = self.running.iter_mut().find(|v| **v == Some(received)) else {
            return false;
        };
        *slot = None;
        self.done += 1;
        true
    }

    pub fn complete_frame(&self) -> bool { self.done == self.total }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn no_helper_without_pending_or_without_local_work() {
        assert!(Batch::new(1,0,0).is_none());
        assert!(Batch::new(0,1,0).is_none());
        let mut b = Batch::new(1,1,0).unwrap();
        assert_eq!(b.share(2,true),None);
        let local = b.claim(0).unwrap();
        assert_eq!(b.share(2,true),None);
        assert!(b.complete(local) && b.complete_frame());
    }

    #[test]
    fn only_two_if_one_band_remains() {
        let mut b = Batch::new(1,2,0).unwrap();
        let local = b.claim(0).unwrap();
        assert_eq!(b.share(0,true),None);
        assert_eq!(b.share(2,false),None);
        let remote = b.share(2,true).unwrap();
        assert_eq!((local.band,remote.band),(0,1));
        assert_eq!(b.share(3,true),None);
        assert!(b.complete(remote) && !b.complete_frame());
        assert!(b.complete(local) && b.complete_frame());
    }

    #[test]
    fn three_max_per_batch_and_never_move_assigned_work() {
        let mut b = Batch::new(5,4,0).unwrap();
        let a = b.claim(0).unwrap();
        let c = b.share(1,true).unwrap();
        let d = b.share(2,true).unwrap();
        assert_eq!(b.share(3,true),None);
        assert_eq!(b.claim(1),None);
        assert!(b.complete(c));
        assert_eq!(b.share(3,true),None);
        let last = b.claim(1).unwrap();
        assert_eq!((a.band,c.band,d.band,last.band),(0,1,2,3));
        for v in [a,d,last] { assert!(b.complete(v)); }
        assert!(b.complete_frame());
    }

    #[test]
    fn free_existing_worker_takes_precedence_over_adding_one() {
        let mut b = Batch::new(1,4,0).unwrap();
        let a = b.claim(0).unwrap();
        let c = b.share(1,true).unwrap();
        assert!(b.complete(c));
        assert_eq!(b.share(2,true),None);
        assert_eq!(b.claim(1).unwrap().band,2);
        assert!(b.complete(a));
    }

    #[test]
    fn incomplete_old_wrong_owner_replayed_cannot_publish() {
        let mut b = Batch::new(4,2,0).unwrap();
        let a = b.claim(0).unwrap();
        let c = b.share(1,true).unwrap();
        assert!(!b.complete(Ticket { epoch: 3, ..c }));
        assert!(!b.complete(Ticket { core: 0, ..c }));
        assert!(b.complete(c));
        assert!(!b.complete(c) && !b.complete_frame());
        assert!(b.complete(a) && b.complete_frame());
    }
}
