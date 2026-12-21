"""Pruebas de capacidad, configuracion y menu sin acceso a la placa."""
import unittest

from tools.amd.retire_media import expected, CONF, SEGMENT_ELF, SEGMENT_PIN
from tools.metal.usb14 import decode


class SegmentTests(unittest.TestCase):
    def test_previous(self):
        self.assertEqual(decode(0x058f77ef22294a5a,0x220000000400),(8,1,0))

    def test_fields(self):
        for support in range(4):
            for selected in range(8):
                for enabled in range(2):
                    args = (support<<38,(selected<<34)|enabled)
                    if selected>support:
                        with self.assertRaises(ValueError):
                            decode(*args)
                    else:
                        self.assertEqual(decode(*args),(1<<support,1<<selected,enabled))
        for v in (-1,True,1<<64):
            with self.assertRaises(ValueError):
                decode(v,0)
            with self.assertRaises(ValueError):
                decode(0,v)

    def test_menu(self):
        old = expected(True,True,True,True)
        new = expected(True,True,True,True,True)
        self.assertEqual(new.pop(SEGMENT_ELF),SEGMENT_PIN)
        self.assertNotEqual(new.pop(CONF),old.pop(CONF))
        self.assertEqual(old,new)
        with self.assertRaises(ValueError):
            expected(segment=True)
