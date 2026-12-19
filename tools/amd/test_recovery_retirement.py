"""Controles del acta de retirada QEMU sin un nuevo arranque."""
import unittest

from tools.amd.recovery_checks import retirement_receipts
from tools.platform.platform_contract import PAGE


class RecoveryRetirementTest(unittest.TestCase):
    def setUp(self):
        self.slots = 2*PAGE+480
        self.ram = bytearray(28*PAGE)
        self.ram[self.slots+180] = 2
        for cpu in range(12):
            pos = self.slots+cpu*PAGE
            self.ram[pos+192] = cpu
            self.ram[pos+156] = 2

    def test_every_cpu_in_generation_two(self):
        self.assertEqual(retirement_receipts(self.ram,self.slots),[(i,2) for i in range(12)])

    def test_missing_or_old_receipt_including_bsp(self):
        for cpu in (0,1,11):
            for value in (0,1,3):
                with self.subTest(cpu=cpu,value=value):
                    sample = self.ram.copy()
                    sample[self.slots+cpu*PAGE+156] = value
                    with self.assertRaisesRegex(ValueError,"acuse LAPIC "+str(cpu)):
                        retirement_receipts(sample,self.slots)

    def test_duplicate_identity_even_with_all_receipts(self):
        self.ram[self.slots+11*PAGE+192] = 10
        with self.assertRaisesRegex(ValueError,"identidad LAPIC 11"):
            retirement_receipts(self.ram,self.slots)

    def test_old_global_generation_and_truncated_dump(self):
        with self.assertRaisesRegex(ValueError,"volcado incompleto"):
            retirement_receipts(self.ram[:-1],self.slots)
        self.ram[self.slots+180] = 1
        with self.assertRaisesRegex(ValueError,"generacion final distinta"):
            retirement_receipts(self.ram,self.slots)
