import copy
import json
import unittest
import carriles


class Guardian(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(carriles.CATALOG.read_bytes())
        self.names=carriles.tracked()
        self.active=set(json.loads((carriles.QEMU/"sources.lock.json").read_bytes())["sources"]["ring0"])
    def check(self,data=None,freeze=False):
        return carriles.verify(self.data if data is None else data,self.names,self.active,
                         lambda n:carriles.digest(carriles.QEMU/n),freeze)
    def test_actual_catalog(self):
        x=self.check()
        self.assertEqual(x["sources"],158)
        self.assertEqual(x["classified"],158)
        self.assertEqual(x["unified_sources"],25)
    def test_missing(self):
        self.data["records"].pop()
        with self.assertRaisesRegex(ValueError,"Fuentes sin carril"):self.check()
    def test_wrong_color(self):
        row=next(r for r in self.data["records"] if r["cuesta"]=="MAQUINA")
        row["carril"]="VERDE"
        with self.assertRaisesRegex(ValueError,"carril rojo"):self.check()
    def test_modified_hash(self):
        self.data["records"][0]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"Huella cambiada"):self.check()
    def test_fake_cpu_measurement(self):
        self.data["records"][0]["cycles_per_op"]=1
        with self.assertRaisesRegex(ValueError,"recibo separado"):self.check()
    def test_metal_freeze_denied(self):
        with self.assertRaisesRegex(ValueError,"No congelable"):self.check(freeze=True)
    def test_false_evidence(self):
        self.data["records"][0]["evidence_color"]="METAL"
        with self.assertRaisesRegex(ValueError,"Clausura/evidencia"):self.check()
    def test_duplicate(self):
        self.data["records"].append(copy.deepcopy(self.data["records"][0]))
        with self.assertRaisesRegex(ValueError,"repetida"):self.check()
