"""Controles de numeracion y limites entre etapas de BMO."""
import json
import unittest
from unittest.mock import patch

from SQGrafo import progress


class Progress(unittest.TestCase):
    def override(self,path,data):
        original = progress.read_file
        def read(root,name):
            return data if name==path else original(root,name)
        return patch.object(progress,"read_file",read)

    def test_index(self):
        for key,value in (("advance",True),("advance",5),("version","0.2.9"),("commit","HEAD")):
            index = json.loads(progress.read_file(progress.ROOT,progress.INDEX))
            index["history"][1][key] = value
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                progress.validate(index)

    def test_no_promotion(self):
        index = json.loads(progress.read_file(progress.ROOT,progress.INDEX))
        index["history"][2]["data"]["state"] = "metal"
        with self.assertRaises(ValueError):
            progress.validate(index)

    def test_stage_isolation(self):
        path = "Reports/phase03.json"
        data = progress.read_file(progress.ROOT,path)
        with self.override(path,data+b" "):
            self.assertEqual(list(progress.check(lane="0.2")),["0.2"])
            with self.assertRaisesRegex(ValueError,"Revisar avance"):
                progress.check()
        report = json.loads(data)
        report["blockers"] = ["madt_single_bsp","pci_group"]
        with self.override(path,json.dumps(report).encode()), self.assertRaisesRegex(ValueError,"otra etapa"):
            progress.check(lane="0.3")

    def test_image_swap(self):
        path = "Reports/group02.json"
        report = json.loads(progress.read_file(progress.ROOT,path))
        report["files"]["entry.elf"] = "0"*64
        with self.override(path,json.dumps(report).encode()), self.assertRaisesRegex(ValueError,"Otro ELF"):
            progress.check(lane="0.2")

    def test_cpu_report_is_required_only_for_current_02(self):
        path = "Reports/cpu02.json"
        with self.override(path,b"{}"):
            with self.assertRaises(KeyError):
                progress.check(lane="0.2")
            self.assertIn("0.3",progress.check(lane="0.3"))
            prior = progress.snapshot("0.2",lambda p:progress.read_file(progress.ROOT,p),"0.2.1")
            self.assertNotIn("cpu02",prior["reports"])

    def test_shared_source(self):
        profile = json.loads(progress.read_file(progress.ROOT,"kernel/manifest.json"))["unified"]
        path = next(iter(json.loads(progress.read_file(progress.ROOT,profile["sites"]))["dependencies"]))
        with self.override(path,b"changed"):
            for lane in ("0.2","0.3"):
                with self.subTest(lane=lane), self.assertRaisesRegex(ValueError,"Fuente modificada"):
                    progress.check(lane=lane)

    def test_virtual_route_has_no_metal_authority(self):
        path = "Reports/route02.json"
        report = json.loads(progress.read_file(progress.ROOT,path))
        for change in (dict(exclusive=True),dict(confirmed_intx_metal=11)):
            with self.override(path,json.dumps(dict(report,**change)).encode()):
                with self.assertRaisesRegex(ValueError,"ruta Q35"):
                    progress.check(lane="0.2")
        prior = progress.snapshot("0.2",lambda p:progress.read_file(progress.ROOT,p),"0.2.2")
        self.assertIn("cpu02",prior["reports"])
        self.assertNotIn("route02",prior["reports"])

    def test_smt_is_bound_to_reader_and_02(self):
        path = "Reports/smt02.json"
        report = json.loads(progress.read_file(progress.ROOT,path))
        for change in (dict(reader_sha256="0"*64),dict(pairs=[]),dict(exclusive=True),
                       dict(permissions_metal=["dma"]),dict(state="metal")):
            with self.override(path,json.dumps(dict(report,**change)).encode()):
                with self.assertRaises(ValueError):
                    progress.check(lane="0.2")
                self.assertIn("0.3",progress.check(lane="0.3"))
        prior = progress.snapshot("0.2",lambda p:progress.read_file(progress.ROOT,p),"0.2.5")
        self.assertNotIn("smt02",prior["reports"])

    def test_combo_and_arena_cannot_promote(self):
        for lane,name,changes in (
            ("0.2","combo02",({"state":"metal"},{"exclusive":True},{"permissions_metal":["dma"]})),
            ("0.3","dte-arena03",({"programmed":True},{"physical_reservation":True},{"drain_verified":True}))):
            path="Reports/"+name+".json"
            report=json.loads(progress.read_file(progress.ROOT,path))
            other="0.3" if lane=="0.2" else "0.2"
            for change in changes:
                with self.override(path,json.dumps(dict(report,**change)).encode()):
                    with self.assertRaises(ValueError):
                        progress.check(lane=lane)
                    self.assertIn(other,progress.check(lane=other))

    def test_arena19_is_separate(self):
        path="Reports/arena19.json"
        row=json.loads(progress.read_file(progress.ROOT,path))
        for bad in ({"physical_boot_verified":True},{"programmed":True},{"permissions":["DMA"]},{"state":"metal"}):
            with self.override(path,json.dumps(dict(row,**bad)).encode()), self.assertRaises(ValueError):
                progress.check(lane="0.3")
        prior=progress.snapshot("0.3",lambda p:progress.read_file(progress.ROOT,p),"0.3.2")
        self.assertNotIn("arena19",prior["reports"])
        self.assertNotIn("arena19",prior["images"])

    def test_metal19_cannot_promote_integrated(self):
        path="Reports/metal-c47a325.json"
        report=json.loads(progress.read_file(progress.ROOT,path))
        for bad in ({"integrated":True},{"programmed":True},{"drain_verified":True},{"photo_sha256":"0"*64}):
            with self.override(path,json.dumps(dict(report,**bad)).encode()), self.assertRaises(ValueError):
                progress.check(lane="0.3")
        prior=progress.snapshot("0.3",lambda p:progress.read_file(progress.ROOT,p),"0.3.3")
        self.assertNotIn("metal-c47a325",prior["reports"])

    def test_group_claim02_no_physical_authority(self):
        path="Reports/group-claim02.json"
        report=json.loads(progress.read_file(progress.ROOT,path))
        for bad in ({"exclusive":True},{"permissions_metal":["DMA"]},{"state":"metal"}):
            with self.override(path,json.dumps(dict(report,**bad)).encode()), self.assertRaises(ValueError):
                progress.check(lane="0.2")
        prior=progress.snapshot("0.2",lambda p:progress.read_file(progress.ROOT,p),"0.2.7")
        self.assertNotIn("group-claim02",prior["reports"])

    def test_active20_is_not_a_usb_driver(self):
        path="Reports/active20.json"
        row=json.loads(progress.read_file(progress.ROOT,path))
        for bad in ({"physical_boot_verified":True},{"usb_driver_active":True},{"exclusive":True},{"permissions":["DMA"]}):
            with self.override(path,json.dumps(dict(row,**bad)).encode()), self.assertRaises(ValueError):
                progress.check(lane="0.2")
        prior=progress.snapshot("0.2",lambda p:progress.read_file(progress.ROOT,p),"0.2.8")
        self.assertNotIn("active20",prior["reports"])
        self.assertNotIn("active20",prior["images"])

    def test_no_duplicate(self):
        with patch.object(progress,"git",return_value=b"a"*40), self.assertRaisesRegex(ValueError,"No hay evidencia"):
            progress.draft("0.2")
