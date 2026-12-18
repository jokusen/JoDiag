import unittest
from jodiag.can_replay import decode,reassemble
def f(data,id="7E8"):return {"id":id,"data":data}
class CANTests(unittest.TestCase):
    def test_single(self):
        r=decode("010C",[f("04 41 0C 0C 80 00 00 00")])
        self.assertEqual(r[0]["value"],800)
    def test_29bit(self):
        self.assertEqual(decode("0105",[f("03 41 05 39","18DAF110")])[0]["value"],17)
    def test_dtc_count(self):
        self.assertEqual(decode("03",[f("04 43 01 01 33 00 00 00")])[0]["codes"],["P0133"])
        self.assertEqual(decode("03",[f("02 43 00")])[0]["codes"],[])
        with self.assertRaises(ValueError):decode("03",[f("04 43 02 01 33")])
    def test_multiframe(self):
        r=decode("22F190",[f("10 0A 62 F1 90 01 02 03"),f("21 04 05 06 07 00 00 00")])
        self.assertEqual(r[0]["value_hex"],"01 02 03 04 05 06 07")
    def test_interleaved(self):
        r=reassemble([f("10 09 62 F1 90 01 02 03"),f("03 41 05 39","7E9"),f("21 04 05 06")])
        self.assertEqual([x[0] for x in r],["7E9","7E8"])
    def test_sequence_and_missing(self):
        for frames in ([f("10 09 62 F1 90 01 02 03")],[f("21 04 05 06")],[f("10 09 62 F1 90 01 02 03"),f("22 04 05 06")]):
            with self.assertRaises(ValueError):reassemble(frames)
    def test_negative(self):
        self.assertEqual(decode("22F190",[f("03 7F 22 31")])[0]["nrc"],"31")
    def test_invalid(self):
        for frame in [f("00"),f("07 41 05"),f("03 41 05 39","FFF"),f("30 00 00")]:
            with self.assertRaises(ValueError):reassemble([frame])
        with self.assertRaises(ValueError):decode("04",[f("01 44")])
        with self.assertRaises(ValueError):decode("22F191",[f("04 62 F1 90 00")])
    def test_sequence_wrap(self):
        payload=bytes(range(120))
        frames=[f((bytes([0x10,120])+payload[:6]).hex(" "))]
        for i,k in enumerate(range(6,120,7),1):
            frames.append(f((bytes([0x20|(i%16)])+payload[k:k+7]).hex(" ")))
        self.assertEqual(reassemble(frames)[0][1],payload)
