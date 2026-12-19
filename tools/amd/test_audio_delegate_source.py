"""Verificar que la entrada del banco AC97 sea la salida recuperada."""
import json
from pathlib import Path
import tempfile
import unittest
import wave

from tools.amd.audio_delegate import recovered_source
from tools.platform.platform_contract import sha256


class RecoverySourceTest(unittest.TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.path=Path(folder)/"report.json"
        self.wav=self.path.parent/"run"/"voice.wav"
        self.wav.parent.mkdir()
        self.raw=bytes((2,1,4,3))*240
        self.write_wav(self.wav,self.raw)
        self.voice=dict(first=1,last=1,captured=1,bridge_read=1,lost=0,unknown=0,
                        pending_capture=0,waiting_bridge=0,voice=3)
        self.w=dict(scope="qemu_guest_to_host_pcm_capture",same_boot=True,ac97_dma=False,
                    physical_audio=False,capture_matches_guest_bytes=True,
                    historic_loss_not_replayed=True,first_pcm_sha256=sha256(self.raw),
                    recovered_pcm_sha256=sha256(self.raw),recovered_frames=240,
                    recovered_wav="voice.wav",recovered=self.voice)
        self.doc=dict(state="qemu",engine_cpl=3,real_usb_model=True,elf_sha256="1"*64,
                      result=dict(audio_recovery=self.w))

    @staticmethod
    def write_wav(path,raw):
        with wave.open(str(path),"wb") as f:
            f.setparams((2,2,48000,0,"NONE","not compressed"))
            f.writeframes(raw)

    def load_source(self):
        self.path.write_text(json.dumps(self.doc),encoding="ascii")
        return recovered_source(self.path)

    def test_matches_bytes_and_labels_separate_boots(self):
        raw,origin=self.load_source()
        self.assertEqual(raw,self.raw)
        self.assertEqual(origin["recovered_pcm_sha256"],sha256(raw))
        self.assertEqual(origin["game_receipt_sha256"],sha256(self.path.read_bytes()))
        self.assertEqual(origin["scope"],"separate_qemu_boots")
        self.assertFalse(origin["live_playback"])

    def test_altered_pcm_is_rejected(self):
        self.write_wav(self.wav,b"\xff"+self.raw[1:])
        with self.assertRaisesRegex(ValueError,"PCM recuperado distinto"):
            self.load_source()

    def test_escape_from_bank_is_rejected(self):
        self.write_wav(self.path.parent/"voice.wav",self.raw)
        self.w["recovered_wav"]="../voice.wav"
        with self.assertRaisesRegex(ValueError,"ruta PCM fuera"):
            self.load_source()

    def test_incomplete_delivery_is_rejected(self):
        self.voice["pending_capture"]=1
        with self.assertRaisesRegex(ValueError,"captura recuperada incompleta"):
            self.load_source()

    def test_incompatible_provenance_is_rejected(self):
        self.w["physical_audio"]=True
        with self.assertRaisesRegex(ValueError,"recibo de recuperacion incompatible"):
            self.load_source()


if __name__=="__main__":
    unittest.main()
