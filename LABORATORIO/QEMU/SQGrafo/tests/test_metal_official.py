"""Pruebas de la frontera fisica y de las huellas por sonda."""
from unittest import TestCase
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from OFICIAL.verify import check_evidence


class MetalOfficial(TestCase):
    def setUp(self):
        self.report={"state":"metal","scope":"observacion","photo_sha256":"photo",
                     "files_checked_after_boot":{"entry.elf":"elf"}}
        self.pin={"sha256":"elf","dependencies":{"kernel/a.asm":"source"}}

    def test_observation_admitted(self):
        check_evidence(self.report,self.pin,"entry.elf","photo")

    def test_reject_qemu_and_failed(self):
        for change in ({"state":"qemu"},{"outcome":"rejected"},{"scope":""}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                check_evidence({**self.report,**change},self.pin,"entry.elf","photo")

    def test_wrong_hash_or_path(self):
        for selected,photo in (("wrong.elf","photo"),("entry.elf","wrong")):
            with self.subTest(selected=selected),self.assertRaises(ValueError):
                check_evidence(self.report,self.pin,selected,photo)

    def test_missing_source_closure(self):
        with self.assertRaises(ValueError):
            check_evidence(self.report,{"sha256":"elf"},"entry.elf","photo")
