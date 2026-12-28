"""Controles del lector PCM finito, sin QEMU ni altavoces."""
import struct
import unittest
from tools.amd.audio_pair_stream import BLOCK_BYTES, CHUNK, forward, validate_middle
from tools.amd.audio_pair_game import PCM_BLOCKS

class FinitePcm(unittest.TestCase):
    def test_delivers_only_committed_blocks_once(self):
        headings=iter([0,CHUNK,CHUNK]+list(range(CHUNK*2,PCM_BLOCKS+1,CHUNK)))
        reads=[]
        def read(start,count):
            reads.append((start,count))
            return bytes([start])*BLOCK_BYTES*count
        pcm,first=forward(lambda:next(headings),read,None,now=lambda:0,sleep=lambda _:None)
        self.assertEqual(first,CHUNK)
        self.assertEqual(reads,[(i,CHUNK) for i in range(0,PCM_BLOCKS,CHUNK)])
        self.assertEqual(pcm,b"".join(bytes([i])*BLOCK_BYTES*CHUNK for i,_ in reads))

    def test_rejects_head_beyond_window(self):
        with self.assertRaisesRegex(ValueError,"cabecera"):
            forward(lambda:PCM_BLOCKS+1,lambda *_:self.fail("lectura fuera de rango"),None)

    def test_rejects_partial_read(self):
        with self.assertRaisesRegex(ValueError,"parcial"):
            forward(lambda:CHUNK,lambda *_:b"x",None)

    def test_rejects_regression(self):
        heads=iter([CHUNK,CHUNK,0])
        with self.assertRaisesRegex(ValueError,"cabecera"):
            forward(lambda:next(heads),lambda *_:bytes(CHUNK*BLOCK_BYTES),None)

    def test_abandons_no_progress(self):
        clock=iter([0,11])
        with self.assertRaisesRegex(ValueError,"plazo"):
            forward(lambda:0,lambda *_:self.fail("sin bloques"),None,now=lambda:next(clock))

class MidpointEvidence(unittest.TestCase):
    order=0x108040000001016e

    def made(self,frame=22,stopped=1,published=4,done=0,accept=None):
        motor=struct.pack("<6Q",frame,1,self.order,22,stopped,0)
        mixer=struct.pack("<5Q",published,0,0,done,self.order if accept is None else accept)
        return validate_middle(motor,mixer,self.order.to_bytes(8,"little").hex(),4)

    def test_captures_busy_mixer_with_stopped_doom(self):
        result=self.made()
        self.assertEqual(result["motor_frames"],22)
        self.assertEqual(result["pcm_blocks"],4)

    def test_rejects_other_order(self):
        with self.assertRaisesRegex(ValueError,"comparten la orden"):
            self.made(accept=self.order+1)

    def test_rejects_late_capture(self):
        with self.assertRaisesRegex(ValueError,"mientras el mezclador"):
            self.made(published=PCM_BLOCKS,done=1)

    def test_rejects_doom_still_active(self):
        with self.assertRaisesRegex(ValueError,"no estaba detenido"):
            self.made(frame=23,stopped=0)
