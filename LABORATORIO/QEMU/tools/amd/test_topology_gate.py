"""Casos adversos de identidad y observacion sin arrancar QEMU."""
import struct
import unittest

from tools.amd.branch_bench import check_closed, check_routes
from tools.amd.group_reservation import decode, exercise, Receipt, Reservation
from tools.amd.flush_audit import snapshot
from tools.amd.retirement import trace_users
from tools.platform.platform_contract import H, PAGE

from tools.amd.parked_bench import topology
from tools.amd.topology_gate import check_active, check_branch, check_owner, check_revoke, check_retirement, identities, read
from tools.input.input_bench import verify_no_ivrs, verify_rejection


class CpuMonitor:
    def __init__(self):
        self.ids = list(range(12))

    def command(self, name, **args):
        if name=="query-cpus-fast":
            return [{"cpu-index":i,"qom-path":str(i),
                     "props":{"socket-id":0,"core-id":i//2,"thread-id":i%2}}
                    for i in reversed(range(12))]
        if name!="qom-get" or args["property"]!="apic-id":
            raise AssertionError(name)
        return self.ids[int(args["path"])]


class TopologyTest(unittest.TestCase):
    def test_ecam_cleanup_covers_both_windows(self):
        table = bytearray(PAGE)
        check_closed(table,{"pt":0})
        for index in (8,13):
            for value in (0x20,0x80000000f2b03019):
                dirty = table.copy()
                struct.pack_into("<Q",dirty,index*8,value)
                with self.subTest(index=index,value=value), self.assertRaises(ValueError):
                    check_closed(dirty,{"pt":0})

    def test_indices_do_not_replace_ids(self):
        m = CpuMonitor()
        self.assertEqual(topology(m),list(range(12)))
        for first,second in ((0,0),(1,0),(0,True),(0,12)):
            m.ids[:2] = first,second
            with self.subTest(ids=m.ids[:2]), self.assertRaises(ValueError):
                topology(m)

    def test_independent_masks(self):
        host = read("amd-mp")["host"]
        probe = read("metal-ff64e32")["observed"]
        variant = read("parked")
        self.assertEqual(identities(host,probe,variant),list(range(12)))
        for key,pair in (("mp_ready",["FFF","FFE"]),("mask_io",["7FF","2"]),
                         ("done_error",["FFF","0"]),("done_error",["FFE","1"])):
            with self.subTest(field=key,values=pair), self.assertRaises(ValueError):
                identities(host,dict(probe,**{key:pair}),variant)
        with self.assertRaises(ValueError):
            identities(host,probe,dict(variant,ap_ids=[1]*11))
        with self.assertRaises(ValueError):
            identities(dict(host,madt_order=[0]*12),probe,variant)

    def test_active_group(self):
        from tools.amd.group_reservation import Release, handoff
        members = (65,11008,11009,11011,11012)
        gate = Reservation(members)
        boot = object()
        rows = tuple(Release(m,1,boot,0x400,True,True,True) for m in members)
        invalid = Release(11011,1,boot,0x404,True,True,True)
        for batch in (rows[:4],rows[::-1],rows[:3]+(invalid,rows[4]),rows+(invalid,)):
            self.assertIsNone(handoff(gate,boot,iter(batch),6,6,4095))
        self.assertIsNone(handoff(gate,object(),rows,6,6,4095))
        token = handoff(gate,boot,rows,6,6,4095)
        self.assertIsNotNone(token)
        self.assertIsNone(handoff(gate,boot,rows,6,6,4095))
        self.assertTrue(gate.retire(token))
        self.assertIsNone(handoff(gate,boot,rows,6,6,4095))

    def test_active_metal(self):
        record = read("metal-839d0ab")
        manifest = {"ryzen_active":{"sha256":read("ryzen-active")["files"]["entry.elf"]}}
        check_active(record,manifest)
        for field in ("exclusive","isolated","usb_driver_active","frozen"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_active(dict(record,**{field:True}),manifest)
        for field in ("cpl3_enter_return","done_error","group_bme","rid_model"):
            for i in (0,1):
                pair = record["observed"][field].copy()
                pair[i] = "00000001"
                obs = dict(record["observed"],**{field:pair})
                with self.subTest(field=field,index=i), self.assertRaises(ValueError):
                    check_active(dict(record,observed=obs),manifest)

    def test_revoke_metal(self):
        record = read("metal-182a99e")
        manifest = {"ryzen_revoke":{"sha256":read("ryzen-revoke")["files"]["entry.elf"]}}
        check_revoke(record,manifest)
        for field in ("exclusive","isolated","frozen"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_revoke(dict(record,**{field:True}),manifest)
        for field in ("group_bme","rid_model","rounds_ack","done_error","scanned_reason"):
            obs = dict(record["observed"],**{field:["00000000","00000000"]})
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_revoke(dict(record,observed=obs),manifest)

    def test_branch_metal(self):
        record = read("metal-65b8eb4")
        manifest = {"ryzen_branch":{"sha256":read("ryzen-branch")["files"]["entry.elf"]}}
        seen = read("topology-gate")["reference"]["usb_b"]
        check_branch(record,manifest,seen)
        for key,value in (("permissions",["usb"]),("isolated",True),("frozen",True),
                          ("photo_sha256","0"*64),("files_checked_after_boot",{})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_branch(dict(record,**{key:value}),manifest,seen)
        for key in ("rounds_ack","group_bme","gap_acs","scanned_reason"):
            obs = dict(record["observed"],**{key:["00000000","00000000"]})
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_branch(dict(record,observed=obs),manifest,seen)

    def test_owner_metal(self):
        record = read("metal-f80698e")
        manifest = {"ryzen_owner":{"sha256":read("ryzen-owner")["files"]["entry.elf"]}}
        self.assertEqual(check_owner(record,manifest),dict(master=0x108,decode=0x108,
                         intx_unmasked=0x11b,pending=0,unknown=0))
        for key,value in (("permissions",["usb"]),("exclusive",True),("isolated",True),
                          ("frozen",True),("photo_sha256",""),("files_checked_after_boot",{})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_owner(dict(record,**{key:value}),manifest)
        for field in ("group_cmd","irqp_unknown","rounds_ack","scanned_reason"):
            obs = dict(record["observed"],**{field:["00000000","00000000"]})
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_owner(dict(record,observed=obs),manifest)

    def test_owner_sample(self):
        baseline = [0x11b,0x10b0108,0x1030010,0x1,257,0]
        self.assertEqual(decode(baseline),dict(master=0x108,decode=0x10b,intx_unmasked=0x103,
                                              pending=0x10,unknown=1))
        for i,value in enumerate([0x10b,0x200,0x02000000,4,256,0x73]):
            bad = baseline.copy()
            bad[i] = value
            with self.subTest(field=i), self.assertRaises(ValueError):
                decode(bad)

    def test_group_reservation(self):
        group = (65,11008,11009,11011,11012)
        self.assertEqual(exercise(group)["partial_rejections"],62)
        gate = Reservation(group)
        foreign = (40,256,257,259,260)
        self.assertIsNone(gate.reserve(group,Receipt(1,foreign,foreign,0,0)))
        self.assertIsNone(gate.reserve(group,Receipt(2,group,group,0,0)))
        self.assertFalse(gate.retire(None))
        with self.assertRaises(ValueError):
            Reservation(group[:-1]+(65,))

    def test_branch_routes(self):
        group = [65,11008,11009,11011,11012]
        direct = dict(first=8,last=65534,alias=None)
        check_routes(group,[direct],[])
        for scopes,sources in (([],[]),([direct,direct],[]),([dict(direct,alias=1)],[]),
                               ([direct,dict(first=65280,last=65535,alias=11011)],[]),
                               ([direct],[dict(source=65)])):
            with self.subTest(scopes=scopes,sources=sources), self.assertRaises(ValueError):
                check_routes(group,scopes,sources)

    def test_retirement_evidence(self):
        proof = read("metal-377bee4")
        ids = list(range(12))
        manifest = {"ryzen_retire":{"sha256":read("ryzen-retire")["files"]["entry.elf"]}}
        check_retirement(proof,ids,manifest)
        for key,pair in (("mp_ready",["00000FFF","00000FFE"]),("rounds_ack",["00000001","0000000B"]),
                         ("done_error",["00000FFF","00000050"]),("done_error",["00000FFE","00000000"])):
            with self.subTest(key=key,pair=pair), self.assertRaises(ValueError):
                check_retirement(dict(proof,observed=dict(proof["observed"],**{key:pair})),ids,manifest)
        for key,value in (("files_checked_after_boot",{}),("photo_sha256","0"*64),("profile","unified")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_retirement(dict(proof,**{key:value}),ids,manifest)

    def test_missing_or_active_trace(self):
        start = "amdvi_iotlb_reset IOTLB\n"
        verify_rejection(start)
        with self.assertRaises(ValueError):
            verify_rejection("")
        for op in ("devtab_inval","pages_inval","translation_result","page_fault","mmio_write"):
            with self.subTest(op=op), self.assertRaises(ValueError):
                verify_rejection(start+"amdvi_"+op+" data\n")

    def test_no_ivrs_requires_inventory_and_rejection(self):
        good = dict(debug="KA!", authorized=False, iommu_present=False, usb_present=True)
        verify_no_ivrs("", good)
        for field, value in (("debug", "K"), ("authorized", True), ("iommu_present", True),
                             ("usb_present", False), ("completion", {})):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_no_ivrs("", dict(good, **{field: value}))
        for field in good:
            incomplete = dict(good)
            del incomplete[field]
            with self.assertRaises(ValueError):
                verify_no_ivrs("", incomplete)
        with self.assertRaises(ValueError):
            verify_no_ivrs("amdvi_iotlb_reset IOTLB\n", good)
    def test_each_cpu_must_confirm(self):
        slots = PAGE+480
        ram = bytearray(28*PAGE)
        for cpu in range(12):
            struct.pack_into("<I",ram,slots+cpu*PAGE+192,cpu)
            struct.pack_into("<I",ram,slots+cpu*PAGE+156,2)
        for offset,value in ((176,3),(180,2),(228,0x40000)):
            struct.pack_into("<I",ram,slots+offset,value)
        snapshot(ram,slots,"normal")
        for cpu in range(12):
            for offset,value in ((156,0),(156,1),(192,(cpu+1)%12)):
                bad = ram.copy()
                struct.pack_into("<I",bad,slots+cpu*PAGE+offset,value)
                with self.subTest(cpu=cpu,field=offset,value=value), self.assertRaises(ValueError):
                    snapshot(bad,slots,"normal")

    def test_retirement_order(self):
        points = [10,40,57,63,90]
        lines = [f"Trace 0: a [0/{H+pc:x}/0/0] " for pc in points]
        trace_users("\n".join(lines),points)
        for bad in (lines[:2]+lines[3:],lines[::-1],lines+[lines[0].replace("Trace 0","Trace 1")]):
            with self.assertRaises(ValueError):
                trace_users("\n".join(bad),points)
