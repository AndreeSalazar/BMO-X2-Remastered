"""Casos de coste y aislamiento de las cuotas registradas."""
import json
import unittest
from copy import deepcopy

from SQGrafo.budget import ROOT, PAGE, budgets, check_profile


class BudgetTest(unittest.TestCase):
    def setUp(self):
        self.pin = json.loads((ROOT/"kernel/manifest.json").read_bytes())["usb12"]
        self.report = json.loads((ROOT/"Reports/usb12.json").read_bytes())

    def test_current_margins(self):
        rows = budgets()
        self.assertEqual({k: (r["critical_free"], r["aux_free"]) for k, r in rows.items()},
                         {"unified": (6, 22), "parked": (0, 3), "usb12": (2, 19), "usb13": (2, 19),
                          "usb15": (2, 64), "usb16": (275, 64)})
        self.assertEqual(rows["usb16"]["data"], rows["usb12"]["data"])
        self.assertEqual(rows["usb15"]["data"], rows["usb12"]["data"])
        self.assertEqual(rows["usb13"]["data"] - rows["usb12"]["data"], 35 * PAGE)

    def test_dte_exception_is_local(self):
        self.pin["data_bytes"] = self.report["data_bytes"] = 49 * PAGE
        with self.assertRaisesRegex(ValueError, "cuota"):
            check_profile("usb12", self.pin, self.report)

    def test_pages_cannot_lend_space(self):
        for key, extra in (("remote_start", 3), ("reader_loss", 20)):
            with self.subTest(key=key):
                pin, report = deepcopy(self.pin), self.report.copy()
                pin["modules"][key]["bytes"] += extra
                pin["bytes"] += extra
                report["code_bytes"] += extra
                if key == "remote_start":
                    pin["critical_bytes"] += extra
                    report["critical_bytes"] += extra
                self.assertLess(pin["bytes"], 8192)
                with self.assertRaisesRegex(ValueError, "cuota"):
                    check_profile("usb12", pin, report)

    def test_identity_and_scope(self):
        for change in (dict(image_sha256="otro"), dict(profile="usb13"), dict(metal=True),
                       dict(state="metal"), dict(cases={"usb_b": {"image_sha256": "otro"}})):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "informe"):
                check_profile("usb12", self.pin, dict(self.report, **change))

    def test_bad_module(self):
        for key, field, value in (("_start", "bytes", 513), ("schedule", "bytes", 2049),
                                  ("inventory", "offset", 1), ("reader_loss", "bytes", 184)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                pin = deepcopy(self.pin)
                pin["modules"][key][field] = value
                check_profile("usb12", pin, self.report)
