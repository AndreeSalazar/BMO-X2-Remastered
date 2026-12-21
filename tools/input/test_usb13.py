"""Cuota y denegacion del perfil Ryzen en la sonda 13."""
import json
import struct
import unittest

from tools.input.usb13 import ROOT, PAGE, DENIED, check_pool, reservation


class ReserveTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
        self.base = 0x800000
        self.data = bytearray(DENIED*4608)
        struct.pack_into("<QQ",self.data,40*32,(self.base+52*PAGE)|0x6000000000000203,1)

    def test_reservation(self):
        model = reservation(self.manifest)
        self.assertFalse(model["segments_programmed"])
        self.assertEqual(model["additional_bytes"],35*PAGE)
        self.assertEqual(model["candidate_bytes"],[87*PAGE,88*PAGE,90*PAGE,36*PAGE])
        rows = model["private_plan"]["offsets"]
        self.assertEqual(len(rows),14)
        self.assertEqual(next(r["pool_offset"] for r in rows if r["rid"]==0x2b03),29*PAGE+96)
        for name in ("usb12","usb13"):
            for delta in (-PAGE,PAGE):
                self.manifest[name]["data_bytes"] += delta
                with self.assertRaises(ValueError):
                    reservation(self.manifest)
                self.manifest[name]["data_bytes"] -= delta

    def test_deny(self):
        check_pool(self.data,self.base)
        for row in reservation(self.manifest)["private_plan"]["offsets"]:
            bad = self.data.copy()
            bad[row["pool_offset"]+7] |= 0x60
            with self.assertRaises(ValueError):
                check_pool(bad,self.base)
        for bad in (self.data[:-PAGE],self.data+bytes(PAGE),bytearray(DENIED*4608)):
            with self.assertRaises(ValueError):
                check_pool(bad,self.base)
        for pa in (0,self.base+1,self.base+PAGE,2**32-57*PAGE):
            with self.assertRaises(ValueError):
                check_pool(self.data,pa)
