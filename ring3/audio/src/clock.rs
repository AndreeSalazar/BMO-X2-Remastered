//! Reloj del servicio PCM. Tick HPET de 10 ns, sin reloj del anfitrion.

const TICKS_PER_MS: u64 = 100_000;

#[derive(Clone, Copy)]
pub enum Cadence {
    OneMs,
    TwoMs,
    ThreeMs,
    FourMs,
    FiveMs,
}

impl Cadence {
    const fn ticks(self) -> u64 {
        match self {
            Self::OneMs => TICKS_PER_MS,
            Self::TwoMs => 2 * TICKS_PER_MS,
            Self::ThreeMs => 3 * TICKS_PER_MS,
            Self::FourMs => 4 * TICKS_PER_MS,
            Self::FiveMs => 5 * TICKS_PER_MS,
        }
    }
}
const CATCHUP_TICKS: u64 = 40 * TICKS_PER_MS;

#[repr(C)]
#[derive(Default)]
pub struct AudioClock {
    next: u64,
    max_late_ticks: u64,
    over_budget_calls: u64,
    period: u64,
}

impl AudioClock {
    /// Devuelve bloques pendientes, acotados a 40 ms de PCM por llamada.
    /// Para cambiar el periodo se debe abrir un reloj nuevo.
    pub fn due(&mut self, now: u64, cadence: Cadence) -> u32 {
        let period = cadence.ticks();
        if self.period == 0 {
            self.period = period;
            self.next = now.saturating_add(period);
            return 0;
        }
        if period != self.period || now < self.next {
            return 0;
        }
        let late = now - self.next;
        self.max_late_ticks = self.max_late_ticks.max(late);
        let due = late / period + 1;
        let limit = CATCHUP_TICKS / period;
        if due > limit {
            self.over_budget_calls = self.over_budget_calls.saturating_add(1);
        }
        let batch = due.min(limit);
        self.next = self.next.saturating_add(batch * period);
        batch as u32
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn both_periods_have_no_drift() {
        for cadence in [
            Cadence::OneMs,
            Cadence::TwoMs,
            Cadence::ThreeMs,
            Cadence::FourMs,
            Cadence::FiveMs,
        ] {
            let period = cadence.ticks();
            let mut c = AudioClock::default();
            assert_eq!(c.due(17, cadence), 0);
            assert_eq!(c.due(period + 16, cadence), 0);
            assert_eq!(c.due(period + 57, cadence), 1);
            assert_eq!(c.due(2 * period + 17, cadence), 1);
            assert_eq!(c.max_late_ticks, 40);
        }
    }

    #[test]
    fn pause_exposes_lateness_and_caps_catchup() {
        let cadence = Cadence::OneMs;
        let period = cadence.ticks();
        let mut c = AudioClock::default();
        c.due(17, cadence);
        let after_pause = 95 * period + 17;
        assert_eq!(c.due(after_pause, cadence), 40);
        assert_eq!(c.due(after_pause, cadence), 40);
        assert_eq!(c.due(after_pause, cadence), 15);
        assert_eq!(c.due(after_pause, cadence), 0);
        assert_eq!(c.max_late_ticks, 94 * period);
        assert_eq!(c.over_budget_calls, 2);
        assert_eq!(c.due(after_pause + period, cadence), 1);
    }

    #[test]
    fn rejects_period_switch_in_place() {
        let mut c = AudioClock::default();
        assert_eq!(c.due(0, Cadence::FiveMs), 0);
        assert_eq!(c.due(500_000, Cadence::OneMs), 0);
        assert_eq!(c.due(500_000, Cadence::FiveMs), 1);
        assert_eq!(c.max_late_ticks, 0);
    }
}
