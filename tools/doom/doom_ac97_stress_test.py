"""Controles del agregador AC97 sin arrancar una maquina virtual."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.doom import doom_ac97_stress as stress


class StressProof(unittest.TestCase):
    def setUp(self):
        proof=stress.ROOT/"Reports"/"doom-ac97-revoke.json"
        self.example=json.loads(proof.read_bytes())

    def test_positive_receipt_and_scope(self):
        row=stress.verify_run(self.example)
        self.assertGreater(row["loss_to_deadline_guest_ms"],0)
        measures=stress.summary([dict(row,status="passed")])
        self.assertEqual(measures["loss_to_deadline_guest_ms"]["count"],1)
        self.assertIsNone(measures["audible_recovery_ms"])
        self.assertIsNone(measures["frame_time_p99_ms"])
        self.assertFalse(measures["real_hardware"])

    def test_refuses_unscoped_or_failed_receipts(self):
        audio=self.example["result"]["ac97_queue"]
        for overrides in ({"real_hardware":True},{"pcm_signal_exact":False},
                          {"irq_receipts":0,"iommu_revoked":False},
                          {"empty_in_gap_and_at_exit":False}):
            with self.subTest(overrides=overrides):
                original=dict(audio)
                audio.update(overrides)
                try:
                    with self.assertRaises(ValueError):
                        stress.verify_run(self.example)
                finally:
                    audio.clear()
                    audio.update(original)

    def test_rejects_stale_paths_and_multiple_candidates(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary).resolve()
            host=root/"build"/"host"
            old=host/"doom-usb-live-old"
            new=host/"doom-usb-live-new"
            old.mkdir(parents=True)
            new.mkdir()
            log="build/host/doom-usb-live-old\nbuild\\host\\doom-usb-live-new\n"
            with patch.object(stress,"ROOT",root):
                self.assertEqual(stress.new_case(log,host,{old}),new)
                with self.assertRaises(ValueError):
                    stress.new_case(log,host,set())
                with self.assertRaises(ValueError):
                    stress.new_case(log,host,{old,new})

    def test_elf_is_pinned_across_two_runs(self):
        for altered in (False,True):
            with self.subTest(altered=altered), tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary).resolve()
                count=0
                def fake(host,app):
                    nonlocal count
                    count+=1
                    name=f"doom-usb-live-test{count}"
                    folder=host/name
                    boot=folder/"run"/"esp"/"entry.elf"
                    boot.parent.mkdir(parents=True)
                    image=b"changed" if altered and count==2 else b"fixed"
                    boot.write_bytes(image)
                    if count==1:
                        self.assertIsNone(app)
                        (folder/"app").mkdir()
                        (folder/"app"/"doom.elf").write_bytes(b"guest")
                    else:
                        self.assertEqual(app.read_bytes(),b"guest")
                    self.example["elf_sha256"]=sha256(image).hexdigest()
                    (folder/"report.json").write_text(json.dumps(self.example),"ascii")
                    return f"build/host/{name}\n",None,0.1,set()
                with patch.object(stress,"ROOT",root), patch.object(stress,"run_case",fake), \
                        patch.object(stress.sys,"argv",["tool","--runs","2" if not altered else "3"]):
                    if altered:
                        with self.assertRaises(SystemExit):
                            stress.main()
                    else:
                        stress.main()
                report=next(root.glob("build/host/doom-ac97-stress-*/report.json"))
                result=json.loads(report.read_bytes())
                self.assertEqual(count,2)
                self.assertEqual(result["passed"],1 if altered else 2)
                self.assertEqual(result["runs"][-1]["status"],"failed" if altered else "passed")
