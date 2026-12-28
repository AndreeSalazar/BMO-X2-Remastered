import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import gestionar


class GestionBMO(unittest.TestCase):
    def test_hierarchy(self):
        p=gestionar.perfil()
        self.assertEqual(len(p["grupos"]),32)
        for path,want in (
            ("OFICIAL/metal.lock.json","01 METAL / Evidencia fisica"),
            ("LABORATORIO/QEMU/kernel/cpu/a.asm","02.01.01 MASTER / CPU"),
            ("LABORATORIO/QEMU/ring3/desktop/apps/terminal/a.rs","02.02.01.02 Terminal"),
            ("LABORATORIO/QEMU/REDZ/control/Cargo.toml","02.02.03.01.01 Control y visita")):
            self.assertEqual(gestionar.agrupar(path,p["grupos"]),want)
        self.assertNotEqual(gestionar.agrupar("OFICIAL-extra/a",p["grupos"]),"01 METAL / Evidencia fisica")

    def test_partition(self):
        counts={}
        p=gestionar.perfil()
        for n in gestionar.git_files():
            g=gestionar.agrupar(n,p["grupos"])
            counts[g]=counts.get(g,0)+1
            if n.startswith("LABORATORIO/"):
                self.assertFalse(g.startswith("01 METAL"))
        self.assertEqual(sum(counts.values()),len(gestionar.git_files()))

    def test_incomplete_refused(self):
        with patch.object(gestionar,"query",return_value={"modo":"virtual","escritura":False,"recortado":True,"siguiente":None}):
            with self.assertRaises(ValueError):
                gestionar.audit()

    def test_managed_and_user_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"view.json"
            self.assertIn("guardado",gestionar.managed_profile(p,"a = A"))
            before=p.stat().st_mtime_ns
            self.assertIn("sin reescritura",gestionar.managed_profile(p,"a = A"))
            self.assertEqual(before,p.stat().st_mtime_ns)
            self.assertIn("actualizado",gestionar.managed_profile(p,"a = A2"))
            p.write_text('"mi vista"',encoding="ascii")
            self.assertIn("usuario conservada",gestionar.managed_profile(p,"a = A3"))
            self.assertEqual(p.read_text("ascii"),'"mi vista"')

    def test_real_audit(self):
        try: gestionar.binario()
        except FileNotFoundError: self.skipTest("SUPER GRAFO local no disponible")
        r=gestionar.audit()
        self.assertFalse(r["escritura_proyecto"])
        self.assertEqual(r["git_total"],sum(x["git"] for x in r["grupos"]))
        self.assertGreaterEqual(len(r["grupos"]),30)


if __name__=="__main__":
    unittest.main()
