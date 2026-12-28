import tempfile
import unittest
from pathlib import Path
from SQGrafo.component_gate import sha, verify_pins, verify_captures, inspect, gate
import json


class ComponentGate(unittest.TestCase):
    def test_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"source.rs"
            p.write_bytes(b"hi\r\n")
            self.assertEqual(verify_pins(root,{"source.rs":sha(b"hi\n")}),1)
            with self.assertRaisesRegex(ValueError,"desactualizada"):
                verify_pins(root,{"source.rs":sha(b"wrong")})
            for name in ("../escape","C:/escape","foo\\bar"):
                with self.assertRaises(ValueError):
                    verify_pins(root,{name:"0"*64})
            with self.assertRaises(ValueError):
                verify_pins(root,{})

    def test_never_promotes_metal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"Reports").mkdir()
            (root/"Reports/demo.json").write_text(json.dumps(
                {"state":"qemu","metal":True,"ring0_integrated_bytes_added":0}))
            with self.assertRaisesRegex(ValueError,"Estado"):
                inspect(root,"demo.json","qemu")
            self.assertTrue(all(not x["official_admitted"] for x in gate(root).values()))

    def test_rgb_is_not_png_hash(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            image=Image.new("RGB",(800,600),(18,20,24))
            image.save(root/"shot.png")
            pins={"shot.png":sha(image.tobytes())}
            self.assertEqual(verify_captures(root,pins,rgb=True),1)
            with self.assertRaises(ValueError):
                verify_captures(root,pins,rgb=False)
            image.putpixel((0,0),(255,0,0))
            image.save(root/"shot.png")
            with self.assertRaises(ValueError):
                verify_captures(root,pins,rgb=True)

    def test_current_candidates(self):
        rows=gate()
        self.assertTrue(all(x["evidence_current"] for x in rows.values()),rows)
        self.assertTrue(all(not x["official_admitted"] for x in rows.values()))
