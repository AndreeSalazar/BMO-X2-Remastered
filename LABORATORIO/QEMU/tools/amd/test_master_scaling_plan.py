"""Controles sin QEMU del reparto propuesto."""
import json
import unittest

from tools.amd.master_scaling_plan import DEFAULT_EVIDENCE, plan


class MasterScalingPlanTest(unittest.TestCase):
    def setUp(self):
        self.host = json.loads(DEFAULT_EVIDENCE.read_bytes())["host"]

    def test_same_work_exactly_once_and_balanced(self):
        result = plan(self.host, 0)
        self.assertEqual(result["state"], "plan")
        for width, rows in result["cases"].items():
            queue = [n for row in rows
                     for n in range(row["rank"], result["blocks"], row["step"])]
            self.assertEqual(len(rows), int(width))
            self.assertEqual(sorted(queue), list(range(result["blocks"])))
            self.assertEqual({r["blocks"] for r in rows}, {result["blocks"] // int(width)})
            self.assertEqual(sum(r["checksum"] for r in rows), result["checksum"])
        self.assertEqual(len(set(result["orders"])), 6)

    def test_adding_only_the_master_sibling_and_not_assuming_bsp_zero(self):
        result = plan(self.host, 6)
        apics = [{r["apic"] for r in result["cases"][str(n)]} for n in (5, 10, 11)]
        self.assertEqual(result["bsp_sibling"], 7)
        self.assertTrue(apics[0] < apics[1])
        self.assertEqual(apics[2] - apics[1], {7})
        self.assertNotIn(6, apics[2])

    def test_matches_each_worker_in_qemu_reference(self):
        report = json.loads(DEFAULT_EVIDENCE.with_name("amd-master.json").read_bytes())
        self.assertEqual((report["state"],report["profile"],report["bsp"]),("qemu","amd_master",0))
        allocation = plan(self.host,report["bsp"])
        self.assertEqual((allocation["blocks"],allocation["words_per_block"]),
                         (report["blocks"],report["words"]))
        self.assertEqual(set(report["widths"]),{5,10,11})
        for run in ("normal","repeat"):
            recorded = report["cases"][run]
            self.assertEqual(recorded["completed"],len(report["widths"]))
            for index,width in enumerate(report["widths"]):
                expected = {row["apic"]:[row["checksum"],row["blocks"]]
                            for row in allocation["cases"][str(width)]}
                expected[report["bsp"]] = [allocation["checksum"],allocation["blocks"]]
                with self.subTest(run=run,round=index+1,width=width):
                    observed = {t["lapic"]:t["history"][index] for t in recorded["threads"]}
                    self.assertEqual(observed,{i:expected.get(i,[0,0]) for i in range(12)})

    def test_bad_topology_and_unknown_bsp_are_rejected(self):
        with self.assertRaises(ValueError):
            plan(self.host, 12)
        self.host["rows"][1]["apic"] = 0
        with self.assertRaises(ValueError):
            plan(self.host, 0)
