"""Controles de alcance y coherencia del inventario de Cabina."""
import unittest
from tools.platform.cabina_hw import host_report, sample_qemu

class HardwareInventory(unittest.TestCase):
    def test_groups_pnp_and_does_not_claim_memory_test(self):
        node=dict(Bus="PCI",Id="1022:149C",Class="USB")
        raw=dict(cpu=[dict(Name="fixture",NumberOfCores=6,NumberOfLogicalProcessors=12)],
                 ram=[dict(Capacity=4<<30)],
                 os=dict(TotalVisibleMemorySize=3<<20,FreePhysicalMemory=1<<20),
                 pnp=[node,node,dict(Bus="USB",Id=None,Class=None)])
        r=host_report(raw)
        self.assertEqual(r["cpu"]["threads"],12)
        self.assertEqual(r["pci"][0]["nodes"],2)
        self.assertEqual(r["usb"][0]["id"],"DESCONOCIDO")
        self.assertEqual(r["ram"]["state"],"coherente")
        self.assertFalse(r["ram"]["memory_test"])

    def test_missing_ram_is_not_replaced_by_zero_installed(self):
        r=host_report(dict(cpu=[],ram=[],os={},pnp=[]))
        self.assertIsNone(r["ram"]["installed_bytes"])
        self.assertEqual(r["ram"]["state"],"sin_contraste")
        self.assertGreaterEqual(len(r["desconocidos"]),3)

    def test_impossible_ram_totals_are_not_green(self):
        raw=dict(cpu=[],ram=[dict(Capacity=1<<30)],
                 os=dict(TotalVisibleMemorySize=2<<20,FreePhysicalMemory=0),pnp=[])
        self.assertEqual(host_report(raw)["ram"]["state"],"sin_contraste")

    def test_qemu_is_not_reported_as_metal(self):
        r=sample_qemu()
        self.assertEqual(r["source"],"qemu")
        self.assertFalse(r["pci"]["inventory_complete"])
        self.assertFalse(r["ram"]["memory_test"])
        self.assertGreater(r["usb"]["events_delivered"],0)
