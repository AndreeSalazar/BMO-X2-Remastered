//! Reloj del servicio PCM. Tick HPET de 10 ns, sin reloj del anfitrion.

const PERIOD: u64 = 100_000;
const LIMIT: u64 = 8;

#[repr(C)]
#[derive(Default)]
pub struct AudioClock {
    next: u64,
    max_late_ticks: u64,
    over_budget_calls: u64,
}

impl AudioClock {
    /// Devuelve de cero a ocho bloques de 1 ms pendientes.
    /// El llamador proporciona un contador monotono con ticks de 10 ns.
    pub fn due(&mut self, now: u64) -> u32 {
        if self.next == 0 {
            self.next = now.saturating_add(PERIOD);
            return 0;
        }
        if now < self.next {
            return 0;
        }
        let late = now - self.next;
        self.max_late_ticks = self.max_late_ticks.max(late);
        let due = late / PERIOD + 1;
        if due > LIMIT {
            self.over_budget_calls = self.over_budget_calls.saturating_add(1);
        }
        let batch = due.min(LIMIT);
        self.next = self.next.saturating_add(batch * PERIOD);
        batch as u32
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn deadline_and_no_drift() {
        let mut c = AudioClock::default();
        assert_eq!(c.due(17), 0);
        assert_eq!(c.due(PERIOD + 16), 0);
        assert_eq!(c.due(PERIOD + 57), 1);
        assert_eq!(c.due(2 * PERIOD + 17), 1);
        assert_eq!(c.max_late_ticks, 40);
    }

    #[test]
    fn pause_exposes_lateness_and_caps_catchup() {
        let mut c = AudioClock::default();
        c.due(17);
        let after_pause = 22 * PERIOD + 17;
        assert_eq!(c.due(after_pause), 8);
        assert_eq!(c.due(after_pause), 8);
        assert_eq!(c.due(after_pause), 6);
        assert_eq!(c.due(after_pause), 0);
        assert_eq!(c.max_late_ticks, 21 * PERIOD);
        assert_eq!(c.over_budget_calls, 2);
        assert_eq!(c.due(after_pause + PERIOD), 1);
    }
}
