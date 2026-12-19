"""Controles del lector PCM finito, sin QEMU ni altavoces."""
import unittest
from tools.amd.audio_pair_stream import BLOCK_BYTES, CHUNK, forward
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
