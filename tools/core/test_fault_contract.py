"""Pruebas de host del lector de marcos. Sin credito de ejecucion de CPU."""
import unittest

from tools.core import fault_contract as faults


class Frame:
    def __init__(self, trap):
        self.top = 0x4000
        self.values = {
            30: trap.vector,
            self.top - 48: trap.error,
            self.top - 40: 0x400210 + trap.rip_offset,
            self.top - 32: 0x23,
            self.top - 24: 0x40202 if trap.vector == 17 else 0x202,
            self.top - 16: 0x402ff8,
            self.top - 8: 0x1b,
        }

    def memory(self, address, width="g"):
        return self.values[address]

    def capture(self, name, controls="CR0=80050031 CR4=00000620"):
        return faults.observe(self, name, 0, self.top + 1536, controls)


class FaultContract(unittest.TestCase):
    def test_frame_and_controls(self):
        for name, trap in faults.BY_NAME.items():
            frame = Frame(trap)
            self.assertTrue(frame.capture(name)["observed"])
            for address, value in frame.values.items():
                if value is None:
                    continue
                with self.subTest(name=name, address=address):
                    bad = Frame(trap)
                    bad.values[address] ^= 0x200 if address == frame.top - 24 else 1
                    with self.assertRaises(ValueError):
                        bad.capture(name)
            for controls in ("CR0=80010031 CR4=00000620", "CR0=80050011 CR4=00000620",
                             "CR0=80050031 CR4=00000220"):
                with self.subTest(name=name, controls=controls), self.assertRaises(ValueError):
                    frame.capture(name, controls)

    def test_control_ud_never_counts_as_target(self):
        for name, rip in (("sender_ac", 0x40021a), ("sender_xm", 0x40021e)):
            frame = Frame(faults.BY_NAME[name])
            frame.values[30] = 6
            frame.values[frame.top - 40] = rip
            self.assertFalse(frame.capture(name)["observed"])
            frame.values[frame.top - 40] += 1
            with self.assertRaises(ValueError):
                frame.capture(name)

    def test_zero_is_a_vector(self):
        frame = Frame(faults.BY_NAME["sender_de"])
        with self.assertRaises(ValueError):
            frame.capture("first_client")
        frame.values[30] = faults.EMPTY
        self.assertIsNone(frame.capture("first_client"))
        with self.assertRaises(ValueError):
            frame.capture("sender_de")


if __name__ == "__main__":
    unittest.main()
