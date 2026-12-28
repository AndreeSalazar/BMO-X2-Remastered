"""Conservacion de bloques entre mezcla, puente y WaveOut."""
import re
import unittest

from tools.doom.doom_audio_stream import AudioRoute, CABINA_CONTRACT, VOICE_PHASES, format_route
from tools.platform.platform_contract import ROOT


class Stream:
    chunk=4
    max_lag=16
    published=100
    readable=True

    def head(self):
        return self.published

    def get(self,start,head,count):
        return bytes(count) if self.readable else None


class Output:
    completed=0
    space=True

    def available(self):
        return self.space

    def push(self,pcm):
        pass


class AudioRouteTest(unittest.TestCase):
    def setUp(self):
        self.stream,self.output=Stream(),Output()
        self.route=AudioRoute(self.stream,self.output)

    def explain(self,start=101,end=104,state=4):
        row=self.route.explain((1,31,state,start,end),self.stream.head())
        counted=sum(row[k] for k in ("waiting_bridge","returned","awaiting_windows","lost","unknown"))
        self.assertEqual(counted,end-start+1)
        self.assertEqual(row["returned"]+row["awaiting_windows"],row["bridge_read"])
        return row

    def test_pending_queue_return(self):
        self.stream.published=104
        self.output.space=False
        self.route.pump()
        self.assertEqual(self.explain()["waiting_bridge"],4)
        self.output.space=True
        self.route.pump()
        self.assertEqual(self.explain()["awaiting_windows"],4)
        self.output.completed=1
        self.assertEqual(self.explain()["returned"],4)

    def test_backlog_skipped_is_never_returned(self):
        self.stream.published=124
        self.route.pump()
        self.output.completed=1
        row=self.explain(103,112)
        self.assertEqual((row["lost"],row["returned"],row["waiting_bridge"]),(6,4,0))

    def test_torn_read_keeps_cursor(self):
        self.stream.published=104
        self.stream.readable=False
        self.route.pump()
        self.assertEqual(self.explain()["waiting_bridge"],4)

    def test_expired_history_is_unknown(self):
        self.route=AudioRoute(self.stream,self.output,history=1)
        self.stream.published=108
        self.route.pump()
        self.route.pump()
        self.output.completed=2
        row=self.explain(99,108)
        self.assertEqual((row["unknown"],row["returned"],row["lost"]),(6,4,0))

    def test_cancel_keeps_known_last_block(self):
        self.stream.published=116
        self.route.pump()
        row=self.explain(101,102,state=6)
        self.assertEqual(row["awaiting_windows"],2)

    def test_v01_reasons_dont_turn_into_delivery_loss(self):
        self.stream.published=112
        self.route.pump()
        self.output.completed=1
        stable={6:"MOTIVO NO REGISTRADO",7:"DETENIDA POR DOOM",8:"CANAL REUTILIZADO"}
        for state,name in stable.items():
            row=self.explain(101,104,state=state)
            self.assertIn(name,format_route(row))
            self.assertEqual((row["returned"],row["lost"]),(4,0))
        self.assertEqual(CABINA_CONTRACT,"cabina/0.1")
        header=(ROOT/"ring3/telemetry/cabina_doom_audio.h").read_text("ascii")
        meanings="REQUEST VOICE PCM FIN REJECT STOP DOOM_STOP REUSED".split()
        wire={name:int(value) for name,value in re.findall(r"CABINA_(\w+)=([1-8])\b",header)}
        self.assertEqual(wire,{name:i for i,name in enumerate(meanings,1)})
        self.assertEqual(set(VOICE_PHASES),set(wire.values()))

    def test_stale_or_inconsistent_receipt(self):
        self.stream.published=104
        with self.assertRaisesRegex(ValueError,"recibo"):
            self.explain(101,105)
        self.stream.published=99
        with self.assertRaisesRegex(ValueError,"reinicio"):
            self.route.pump()


if __name__=="__main__":
    unittest.main()
