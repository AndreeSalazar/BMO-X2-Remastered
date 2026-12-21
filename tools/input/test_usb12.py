"""Controles de cobertura, orden y coste de la sonda 12."""
import json
import unittest

from tools.input.usb12 import H, ROOT, physical, trace_barrier


class TestBarrier(unittest.TestCase):
    def test_trace(self):
        labels = {"remote_ap":10,"remote_ap.flush":20,"remote_ap.ack":30,"remote_close.seal":40}
        def check(rows):
            trace = "".join(f"Trace {n}: abc [0/{H+pc:x}/0/0]\n" for n,pc in rows)
            trace_barrier(trace,labels,"restart")
        rows = [(0,0)]+[(n,pc) for pc in (10,20,30) for n in range(1,12)]+[(0,40)]
        check(rows)
        for invalid in (rows[:-2]+rows[-1:],rows[:-2]+rows[-3:-2]+rows[-1:],
                        rows[:-2]+rows[-2:][::-1],rows+[(1,30)],rows[1:]):
            with self.assertRaises(ValueError):
                check(invalid)
        rows[12],rows[23] = rows[23],rows[12]
        with self.assertRaises(ValueError):
            check(rows)

    def test_budget(self):
        plan = physical(json.loads((ROOT/"kernel/manifest.json").read_bytes()))
        self.assertEqual(min(m["total_bytes"] for m in plan["hypothetical"].values()),61440)
        self.assertEqual(min(plan["group_dte_bytes"].values()),122880)
        self.assertFalse(plan["installable"])
        self.assertFalse(plan["exclusive"])
