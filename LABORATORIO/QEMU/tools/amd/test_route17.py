"""Controles de la seleccion manual y del limite entre placa y Q35."""
from copy import deepcopy
import json
import unittest

from tools.amd import route_menu, retire_media
from tools.metal import gsi18, gsi_menu
from tools.platform.platform_contract import ROOT


class Route17(unittest.TestCase):
    def test_followup_menu(self):
        report = json.loads(gsi_menu.REPORT.read_bytes())
        normal = json.loads(gsi18.REPORT.read_bytes())["cases"]["normal"]
        gsi_menu.validate(report,normal)
        old,new = self.report["files"],report["files"]
        self.assertEqual(set(new)-set(old),{retire_media.GSI_ELF})
        self.assertEqual([k for k in old if old[k]!=new[k]],[retire_media.CONF])
        for change in (dict(state="metal"),dict(permissions=["dma"]),dict(delivery_verified=True),
                       dict(files=old),dict(menu=self.report["menu"]),dict(board=self.board)):
            with self.assertRaises(ValueError):
                gsi_menu.validate(dict(report,**change),normal)

    def setUp(self):
        self.report = json.loads(route_menu.REPORT.read_bytes())
        self.samples = json.loads((ROOT/"Reports/ryzen-route.json").read_bytes())["cases"]
        self.board = self.samples["board"]

    def test_menu(self):
        route_menu.validate(self.report,self.board)
        old = retire_media.expected(**route_menu.OLD)
        new = self.report["files"]
        self.assertEqual(set(new)-set(old),{retire_media.ROUTE_ELF})
        self.assertEqual([k for k,v in old.items() if new[k]!=v],[retire_media.CONF])

    def test_wrong_selection(self):
        for field,value in (("keys",["down"]*7+["ret"]),("waited_without_keys_ms",0)):
            bad = deepcopy(self.report)
            bad["menu"][field] = value
            with self.assertRaises(ValueError):
                route_menu.validate(bad,self.board)

    def test_no_lab_or_promotion(self):
        for field,value in (("state","metal"),("physical_boot_verified",True),("permissions",["dma"]),
                            ("board",self.samples["normal"])):
            bad = dict(self.report,**{field:value})
            with self.assertRaises(ValueError):
                route_menu.validate(bad,self.board)
        bad = deepcopy(self.report)
        bad["files"][retire_media.ROUTE_ELF] = self.samples["normal"]["sha256"]
        with self.assertRaises(ValueError):
            route_menu.validate(bad,self.board)


if __name__=="__main__":
    unittest.main()
