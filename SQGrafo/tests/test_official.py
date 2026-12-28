import unittest

from LABORATORIO.QEMU.verify import checked_sources


class OfficialProfileTests(unittest.TestCase):
    def setUp(self):
        self.sources={"kernel/a.asm":"aa","ring3/client.rs":"bb"}
        self.lock={"schema":1,"profile":"unified","state":"qemu","installable":False,
                   "image_sha256":"hash","sources":{"ring0":{"kernel/a.asm":"aa"},
                                                   "ring3":{"ring3/client.rs":"bb"}}}

    def test_valid(self):
        checked_sources(self.lock,self.sources)

    def test_reject_scope(self):
        for k,v in (("profile","parked"),("state","metal"),("installable",True)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                checked_sources({**self.lock,k:v},self.sources)

    def test_reject_added_or_missing_dependency(self):
        for actual in ({"kernel/a.asm":"aa"},dict(self.sources,**{"ring3/lab.rs":"cc"}),
                       {**self.sources,"ring3/client.rs":"changed"}):
            with self.subTest(actual=actual),self.assertRaises(ValueError):
                checked_sources(self.lock,actual)
