import unittest
import ak820_lab as lab

class LabTests(unittest.TestCase):
    def test_keyboard(self):
        self.assertEqual(lab.reports(lab.HID0), {(0,'IN'):8,(0,'OUT'):1,(0,'FEATURE'):64})

    def test_composite(self):
        self.assertEqual(lab.reports(lab.HID1), {(1,'IN'):16,(2,'IN'):2,(3,'IN'):3,
                                                 (4,'IN'):64,(4,'OUT'):64,(5,'IN'):8})

    def test_truncated_descriptor(self):
        with self.assertRaises(ValueError):
            lab.reports(b'\x06\x01')

    def test_read_only(self):
        self.assertEqual(lab.request(),bytes.fromhex('04 22 00 05 1d')+bytes(59))

    def test_reply(self):
        payload = bytes(range(29))
        self.assertEqual(lab.decode(lab.request()[:8]+payload+bytes(27)),payload)

    def test_rejected_replies(self):
        for index in range(8):
            packet = bytearray(lab.request())
            packet[index] ^= 1
            with self.assertRaises(ValueError):
                lab.decode(packet)
        with self.assertRaises(ValueError):
            lab.decode(lab.request()[:-1])

    def test_restored(self):
        a = bytes(29)
        b = bytes([0,0,1])+bytes(26)
        self.assertEqual(lab.compare(a,b,a),['02 brightness: 0 -> 1 -> 0 restored'])

    def test_drift(self):
        a = bytes(29)
        self.assertIn('NOT restored',lab.compare(a,a,bytes(28)+b'1')[0])

    def test_unchanged(self):
        self.assertEqual(lab.compare(*[bytes(29)]*3),[])

class ColorTests(unittest.TestCase):
    def test_cycle(self):
        import csv
        from pathlib import Path
        with Path(__file__).with_name('cycle.csv').open() as handle:
            rows = list(csv.reader(handle))[1:]
        names = []
        for i, (preset, rgb, flag, direction) in enumerate(rows):
            self.assertEqual(int(preset, 16), (i+1)%9)
            self.assertEqual(direction, '00')
            # Only offsets 4 through 9 were recorded. Pad other bytes for decoding.
            cfg = bytes(4)+bytes([int(direction,16),int(flag)])+bytes.fromhex(rgb+preset)+bytes(19)
            names.append(lab.color_name(cfg))
        self.assertEqual(names, 'orange yellow green cyan blue violet white multicolor red orange yellow green'.split())

    def test_earlier_multicolor(self):
        self.assertEqual(lab.color_name(bytes.fromhex('00 07 04 02 00 01 ff ff ff 08')+bytes(19)), 'multicolor')

    def test_unrecognized(self):
        self.assertEqual(lab.color_name(bytes(29)), 'unrecognized color combination')

class ModeTests(unittest.TestCase):
    def replay(self, ids):
        import io, contextlib
        it = iter(bytes([0, mode])+bytes(27) for mode in ids)
        with contextlib.redirect_stdout(io.StringIO()):
            return lab.track_modes(lambda: next(it), lambda _: None)

    def test_restored(self):
        self.assertEqual(self.replay([8,8,9,9,7,7]), [8,9,7])

    def test_repeat(self):
        self.assertEqual(self.replay([8,9,9,8,8]), [8,9,8])

    def test_already_there(self):
        self.assertEqual(self.replay([7]), [7])

    def test_transient(self):
        self.assertEqual(self.replay([8,7,8,9,9,7,7]), [8,9,7])

    def test_limit(self):
        self.assertEqual(self.replay([8]*301), [8])

class HardwareCycle(unittest.TestCase):
    def test_observed_trace(self):
        import contextlib, io
        # Prior single tap 07 -> 08, then the observed 17 transitions.
        captures = [bytes([0,8])+lab.BASE[2:]]
        for mid in bytes.fromhex('09 0a 0b 0c 0d 0e 0f 11 10 12 01 02 03 04 05 06 07'):
            captures.extend([bytes([0,mid])+lab.BASE[2:]]*2)
        with contextlib.redirect_stdout(io.StringIO()):
            result = lab.track_modes(iter(captures).__next__, lambda _: None)
        self.assertEqual(tuple(result),lab.route(8))
        self.assertEqual(captures[-1],lab.BASE)

    def test_each_start(self):
        for mode in range(1,19):
            seq = lab.route(mode)
            self.assertEqual(seq[0],mode)
            self.assertEqual(sorted(seq),list(range(1,19)))
        self.assertEqual(lab.route(15)[:4], (15,17,16,18))

    def test_no_custom_prediction(self):
        with self.assertRaises(ValueError):
            lab.route(0x14)

class PredictionTests(unittest.TestCase):
    def test_variant_cycle(self):
        import contextlib, io, variant
        def make_row(i):
            cfg = bytearray(lab.BASE)
            cfg[1],cfg[18] = 17,i
            return bytes(cfg)
        inputs = [lab.BASE]+[make_row(i) for i in (0,1,2,3,0)]+[lab.BASE]
        prompts = []
        with contextlib.redirect_stdout(io.StringIO()):
            rows = variant.test_variant(iter(inputs).__next__,prompts.append)
        self.assertEqual(rows[0],rows[-1])
        self.assertEqual(len(rows),5)
        self.assertIn('9 times',prompts[0])
        self.assertIn('9 times',prompts[-1])

class RecordedVariant(unittest.TestCase):
    def test_measured_changes(self):
        import csv
        from pathlib import Path
        with Path(__file__).with_name('variant_trace.csv').open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 5)
        for i, row in enumerate(rows):
            self.assertEqual(int(row['mode_hex'],16), 0x11)
            self.assertEqual(int(row['byte18_decimal']),i % 4)
            self.assertEqual(row['changed_offsets'],'18' if i else '')

class KeyMapTests(unittest.TestCase):
    def test_chunks(self):
        import keycheck as kc
        chunks=list(kc.requests())
        self.assertEqual([p[4] for p in chunks],[56]*6+[48])
        self.assertEqual([int.from_bytes(p[5:7],'little') for p in chunks],list(range(0,384,56)))
        self.assertTrue(all(len(p)==64 and p[0]==4 and p[3]==7 and sum(p[3:])==int.from_bytes(p[1:3],'little') for p in chunks))
        raw=bytes(range(128))*3
        def mock(p):
            i=int.from_bytes(p[5:7],'little')
            return p[:8]+raw[i:i+56].ljust(56,b'\0')
        self.assertEqual(kc.read_map(mock),raw)

    def test_wrong_reply(self):
        import keycheck as kc
        for response in (bytes(64),b'',next(kc.requests())[:-1]):
            with self.assertRaises(ValueError):
                kc.read_map(lambda _:response)

    def test_reference(self):
        import keycheck as kc
        refs=kc.references()
        self.assertEqual(len(refs),82)
        data=bytearray(384)
        for i,(_,record) in refs.items():
            data[3*i:3*i+3]=record
        self.assertEqual(kc.compare(data),[])
        data[40]=0
        self.assertEqual(kc.compare(data),[(13,'Win','200800','200000')])
