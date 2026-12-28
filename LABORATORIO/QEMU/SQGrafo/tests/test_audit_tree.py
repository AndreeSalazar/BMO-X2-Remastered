import tempfile
import unittest
from pathlib import Path
from SQGrafo.audit_tree import area, build_inventory, inventory, report_index, layout_issues


class AuditTreeTests(unittest.TestCase):
    def test_inventory_preserves_missing_and_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "kernel").mkdir()
            (root / "kernel/a.inc").write_bytes(b"abc")
            result = inventory(root, ["kernel/a.inc", "missing"])
            self.assertEqual(result["tracked"], 2)
            self.assertEqual(result["bytes"], 3)
            self.assertEqual(result["unavailable"], ["missing"])

    def test_reject_outside(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                inventory(Path(tmp), ["../outside"])

    def test_build_inventory_preserves_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build/host/run").mkdir(parents=True)
            (root / "build/host/run/out.bin").write_bytes(b"1234")
            result = build_inventory(root)
            self.assertEqual(result["groups"]["host"], {"files": 1, "bytes": 4})
            self.assertTrue((root / "build/host/run/out.bin").is_file())

    def test_index_all_reports(self):
        report = report_index(["Reports/metal-a.json", "Reports/redz-test.png",
                               "Reports/xyz.json", "README.md"])
        self.assertIn("**3**", report)
        self.assertIn("[metal-a.json](metal-a.json)", report)
        self.assertIn("Otros recibos", report)
        self.assertEqual(area("grafito-test.png"), "Grafito y escritorio")
        self.assertEqual(area("usb16.json"), "Dispositivos y entrada")


    def test_nested_families(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Doc/Mantenimiento").mkdir(parents=True)
            (root / "Doc/Mantenimiento/a.md").write_bytes(b"x")
            result = inventory(root, ["Doc/Mantenimiento/a.md"], depth=2)
            self.assertEqual(result["groups"]["Doc/Mantenimiento"]["files"], 1)

    def test_layout_rejects_mixed_folders(self):
        valid = ["OFICIAL/README.md", "OFICIAL/metal.lock.json", "OFICIAL/ARRANQUE_PRINCIPAL.md",
                 "LABORATORIO/QEMU/sources.lock.json", "OFICIAL/verify.py",
                 "Doc/Mantenimiento/README.md", "Doc/Mantenimiento/MADURACION.md",
                 "Doc/Mantenimiento/AUDITORIA-CARPETAS.md", "Reports/README.md",
                 "SQGrafo/tests/__init__.py", "Reports/Mantenimiento/maintenance-a.json",
                 "SQGrafo/tests/test_a.py", "kernel/boot/file.asm"]
        valid = [n if n.startswith(("OFICIAL/", "LABORATORIO/QEMU/")) else "LABORATORIO/QEMU/"+n for n in valid]
        self.assertEqual(layout_issues(valid), [])
        bad = layout_issues(valid + ["LABORATORIO/QEMU/"+n for n in ("SQGrafo/test_a.py", "Reports/maintenance-old.json", "build/a.o")])
        self.assertEqual(len(bad), 3)
        self.assertEqual(len(layout_issues(valid + ["kernel/old.asm"])),1)
