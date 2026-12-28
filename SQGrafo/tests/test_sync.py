"""Pruebas de continuidad sin usar la memoria real."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from SQGrafo import sync, plan


class Continuity(unittest.TestCase):
    def test_partial_index_keeps_previous(self):
        with TemporaryDirectory() as folder, patch.object(sync, "STORE", Path(folder)):
            flags = dict(indice_recortado=False, analisis_recortado=False)
            previous = dict(resumen=flags, commit="anterior")
            sync.save(previous)
            for key in flags:
                with self.assertRaises(ValueError):
                    sync.save(dict(resumen={**flags, key: True}))
                self.assertEqual(json.loads((Path(folder)/"estado.json").read_bytes()), previous)
            sync.save(dict(resumen=flags, commit="nuevo"))
            self.assertEqual(json.loads((Path(folder)/"estado.json").read_bytes())["commit"], "nuevo")

    def test_failed_query(self):
        with patch.object(Path, "is_file", return_value=True), \
                patch.dict(sync.os.environ, {}, clear=True), \
                patch.object(sync.subprocess, "check_output") as run:
            for raw in (b'{"error":"sin memoria"}', b'{"recortado":true}', b'invalido'):
                run.return_value = raw
                with self.assertRaises(ValueError):
                    sync.query("resumen")

    def test_order_and_identity(self):
        report = json.loads((plan.ROOT/"Reports/closure.json").read_bytes())
        image = report["image_sha256"]
        for version,keys in plan.STAGES.items():
            result = plan.roadmap(dict(report,blockers=list(keys)),image)
            self.assertEqual(result["next"],version)
            self.assertEqual(result["version"],report["version"])
        self.assertIsNone(plan.roadmap(dict(report,blockers=[]),image)["next"])
        for changes in (dict(profile="parked"),dict(image_sha256="otro"),
                        dict(blockers=["desconocido"]),dict(frozen=True,state="qemu"),
                        dict(blockers=["pci_group","pci_group"])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan.roadmap(dict(report,**changes),image)

    def test_missing_document(self):
        with TemporaryDirectory() as folder, patch.object(plan.subprocess,"check_output",
                return_value=b"guide.md\0part.rs\0"):
            root = Path(folder).resolve()
            (root/"guide.md").write_text("[code](part.rs) [old](../old.md) [web](https://example.org)")
            self.assertEqual(plan.audit(root),(["guide.md:1 -> part.rs"],1))
            (root/"part.rs").touch()
            self.assertEqual(plan.audit(root),([],1))
