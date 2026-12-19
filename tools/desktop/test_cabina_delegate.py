"""Controles del recibo importado, sin tocar los binarios de arranque."""
import copy
import json
import unittest

from tools.desktop.cabina_delegate import panel_receipt
from tools.platform.platform_contract import ROOT

FIXTURE=ROOT/"Reports/amd-audio-delegate.json"


class Input:
    def __init__(self, data): self.data=data

    def read_bytes(self): return json.dumps(self.data).encode("ascii")


class ReceiptTests(unittest.TestCase):
    def setUp(self): self.data=json.loads(FIXTURE.read_bytes())

    def test_checkpoints_not_live_or_timing(self):
        receipt=panel_receipt(FIXTURE)
        self.assertFalse(receipt["live"])
        self.assertEqual(receipt["dma_frames_during_work"],4239)
        self.assertEqual(receipt["pcm_frames"],24960)
        self.assertIn("cpu_wait",receipt["unmeasured"])

    def test_scopes_and_missing_control(self):
        for key in ("real_hardware","production_driver","ring3_wait","window_audio_bridge"):
            candidate=copy.deepcopy(self.data)
            candidate[key]=True
            with self.subTest(key=key), self.assertRaises(ValueError):
                panel_receipt(Input(candidate))
        del self.data["cases"]["held"]
        with self.assertRaises(ValueError): panel_receipt(Input(self.data))

    def test_no_dma_progress(self):
        self.data["cases"]["run"]["position_after_work_words"]=0
        with self.assertRaises(ValueError): panel_receipt(Input(self.data))

    def test_conflicting_wav_and_control(self):
        for who,key,value in (("run","pcm_sha256","0"*64),("run","wav_frames",1),
                              ("held","wav_frames",1),("held","position_after_work_words",1922),
                              ("held","cpu_sum",2)):
            candidate=copy.deepcopy(self.data)
            candidate["cases"][who][key]=value
            with self.subTest(who=who,key=key), self.assertRaises(ValueError):
                panel_receipt(Input(candidate))


if __name__=="__main__":
    unittest.main()
