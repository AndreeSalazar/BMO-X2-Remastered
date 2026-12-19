"""Controles del sink de captura de recuperacion, sin WaveOut ni QEMU."""
import unittest

from tools.doom.doom_audio_recovery import CaptureSink


class CaptureSinkTest(unittest.TestCase):
    def test_hold_and_reopen_preserves_sequence_without_replay(self):
        sink=CaptureSink()
        sink.push(b"uno")
        sink.held=True
        with self.assertRaises(ValueError):
            sink.push(b"viejo")
        sink.reopen()
        self.assertFalse(sink.complete(1,1))
        sink.push(b"dos")
        self.assertEqual(sink.data,{1:b"uno",2:b"dos"})
        self.assertEqual((sink.generation,sink.completed),(2,2))

    def test_wrong_generation_cannot_complete_a_valid_pending_sequence(self):
        sink=CaptureSink()
        sink.push(b"uno")
        sink.held=True
        sink.reopen()
        sink.sent=2
        self.assertFalse(sink.complete(1,2))
        self.assertEqual(sink.completed,1)
        self.assertTrue(sink.complete(2,2))
        self.assertFalse(sink.complete(2,2))

    def test_in_flight_ticket_prevents_reopen(self):
        sink=CaptureSink()
        sink.held=True
        sink.sent=1
        with self.assertRaises(ValueError):
            sink.reopen()
        self.assertEqual(sink.generation,1)


if __name__=="__main__":
    unittest.main()
