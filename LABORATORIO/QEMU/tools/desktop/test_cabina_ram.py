import struct
import unittest

from tools.desktop.cabina_ram import DISPLAY_PAGES, HEADER, LOAD, record
from tools.platform.platform_contract import H, PAGE


def fixture():
    ident=b"\x7fELF\x02\x01\x01".ljust(16,b"\0")
    image=HEADER.pack(ident,2,62,1,H,64,0,0,64,56,6,0,0,0)
    start=0
    for flags,n in ((5,1),(6,2),(4,3),(6,13),(4,3),(5,1)):
        at=H+start*PAGE
        image+=LOAD.pack(1,flags,0,at,at,0,n*PAGE,PAGE)
        start+=n
    base=0x100000
    ram=128*1024**2
    table=bytearray(PAGE)
    struct.pack_into("<Q",table,0,base|1)
    for i in range(DISPLAY_PAGES):
        struct.pack_into("<Q",table,(32+i)*8,(ram+i*PAGE)|0x800000000000001b)
    return image,table,base,ram


class CabinaRam(unittest.TestCase):
    def test_vga_is_not_ram(self):
        row=record(*fixture())
        self.assertEqual(row["image_reserved_bytes"],92*1024)
        self.assertEqual(row["vga_window_pages"],469)
        self.assertFalse(row["vga_counted_as_ram"])
        self.assertIsNone(row["metal_ram_bytes"])

    def test_reject_wrong_root(self):
        image,table,base,ram=fixture()
        with self.assertRaisesRegex(ValueError,"mapa activo"):
            record(image,table,base+PAGE,ram)

    def test_reject_extra_leaf(self):
        image,table,base,ram=fixture()
        struct.pack_into("<Q",table,(32+DISPLAY_PAGES)*8,1)
        with self.assertRaisesRegex(ValueError,"limite VGA"):
            record(image,table,base,ram)
