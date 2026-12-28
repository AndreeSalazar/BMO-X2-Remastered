"""El recibo documental nunca cambia la autoridad ni la historia."""
import unittest
from tools.closure import reviewed_closure


class DocumentReview(unittest.TestCase):
    def setUp(self):
        self.name="Arquitectura/CIERRE-V1.md"
        self.base={"state":"qemu","frozen":False,"blockers":["rid_and_dte"],
                   "contracts":{self.name:"old","ABI.md":"stable"}}
        self.review={"base_sha256":"base","contract":self.name,"old_sha256":"old",
                     "new_sha256":"new","source_commit":"commit"}

    def test_only_document(self):
        updated=reviewed_closure(self.base,self.review,"base")
        self.assertEqual(updated["contracts"],{self.name:"new","ABI.md":"stable"})
        self.assertEqual(updated["blockers"],self.base["blockers"])
        self.assertEqual(self.base["contracts"][self.name],"old")

    def test_reject_wrong_scope(self):
        for edit in ({"base_sha256":"other"},{"contract":"ABI.md"},
                     {"old_sha256":"other"},{"new_sha256":"old"},{"state":"metal"}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                reviewed_closure(self.base,{**self.review,**edit},"base")
