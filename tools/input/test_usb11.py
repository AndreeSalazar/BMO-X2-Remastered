"""Controles del informe de USB 11 sin arrancar equipos."""
import unittest
from tools.input.usb11 import commands, expected_writes, DENY, CHANGED, H


class Usb11Test(unittest.TestCase):
    def test_pci_trace(self):
        pre = "pci_cfg_write firmware\n"
        start = f"Trace 0: [0/{H:x}/0]\n"
        command = "pci_cfg_write qemu-xhci 00:05.0 @0x4 <- 0x400\n"
        self.assertEqual(commands(pre+start+command),[("00:05.0",1024)])
        for trace in (start+command,pre+command,pre+start*2,
                      pre+start+command.replace("05.0","05.1"),pre+start+command.replace("@0x4","@0x10")):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                commands(trace)

    def test_no_reopen(self):
        for name in DENY:
            self.assertEqual(expected_writes(name),[])
        for name in CHANGED:
            self.assertEqual(expected_writes(name),[0x402,6,0x400,0x400])
        self.assertEqual(expected_writes("restart"),[0x402,6,0x400,0x402,6])
