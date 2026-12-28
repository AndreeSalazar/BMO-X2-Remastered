"""Datos de prueba sinteticos; no son recibos de arranques reales."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools.amd import master_compare as mc


def panel(mode,i=0,adjust=0):
    n=100+i+adjust
    rows={k:list(v) for k,v in mc.CONTROL_ROWS.items()}
    for w in mc.WIDTHS:
        rows[f"{w} P50 / P99"]=[n+w,n+w+10]
        rows[f"ESP {w} 50/99"]=[n+w-8,n+w+1]
    if mode=="rest":
        rows.update({"NATIVO / NAP":[0xffe,25],"RACE / VACIO":[2,20],"PAUSE / MOD":[0,0]})
    return dict(title=mc.TITLE,footer=mc.FOOTER,rows=rows)


def trial(modes):
    runs=[]
    for i,mode in enumerate(mc.ORDER,1):
        runs.append(dict(run=i,mode=mode,photo=f"boot-{i:02}.jpg",photo_sha256=str(i),
                         media={mc.PAYLOAD:mode},panel=panel(mode,i,modes.get(mode,0))))
    return dict(runs=runs,setup="Prueba simulada")


class MasterCompareTest(unittest.TestCase):
    def test_separation_in_both_directions(self):
        lower=mc.compare(trial({"spin":20,"rest":0}))
        self.assertEqual(lower["workers"]["10"]["verdict"],"reposo_menor")
        self.assertEqual(lower["workers"]["10"]["spin"]["p99"]["median"],144)
        self.assertTrue(lower["physical_origin_attested_not_proven"])
        worse=mc.compare(trial({"spin":0,"rest":40}))
        self.assertEqual(worse["workers"]["11"]["verdict"],"pause_menor")

    def test_overlap_is_not_a_win(self):
        result=mc.compare(trial({"spin":0,"rest":0}))
        self.assertEqual(result["workers"]["5"]["verdict"],"sin_separacion")
        self.assertEqual(len(result["workers"]["5"]["paired_delta_percent"]),3)

    def test_needs_three_runs_per_variant(self):
        card=trial({"spin":20})
        card["runs"].pop()
        with self.assertRaisesRegex(ValueError,"faltan arranques"):
            mc.compare(card)

    def test_qemu_title_and_relabelled_cpu_blocked(self):
        p=panel("spin")
        p["title"]="QEMU / SOLO CORRECCION / HEX"
        with self.assertRaisesRegex(ValueError,"pantalla AMD nativa"):
            mc.validate_panel("spin",p)
        p["title"]=mc.TITLE
        p["rows"]["CPU / FUENTE"][1]=0xb0000
        with self.assertRaisesRegex(ValueError,"CPU / FUENTE"):
            mc.validate_panel("spin",p)

    def test_invalid_native_claims_and_checksum(self):
        for name,offset,value in (("NATIVO / NAP",1,0),("PAUSE / MOD",1,2),
                                  ("PAUSE / MOD",0,1),("NATIVO / NAP",0,0x554)):
            p=panel("rest")
            p["rows"][name][offset]=value
            with self.assertRaisesRegex(ValueError,"reposo nativo comparable"):
                mc.validate_panel("rest",p)
        p=panel("spin")
        p["rows"]["BLOQ / SUMA"][1]=0
        with self.assertRaisesRegex(ValueError,"BLOQ / SUMA"):
            mc.validate_panel("spin",p)

    def test_combined_menu_verifies_both_elfs_and_config(self):
        from tools.amd import master_menu
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            packages={}
            refs={}
            for mode in mc.LABEL:
                root=base/mode
                packages[mode]=root
                parts={mc.LOADER:b"shared loader",mc.PAYLOAD:mode.encode(), "limine.conf":b"single"}
                master_menu.write_esp(root,parts)
                refs[mode]={k:hashlib.sha256(v).hexdigest() for k,v in parts.items()}
            cooked=master_menu.package_from_sources(packages["spin"],packages["rest"],refs)
            root=base/"menu"
            master_menu.write_esp(root,cooked)
            kind,observed=mc.checked_media(root,refs)
            self.assertEqual(kind,"menu")
            self.assertEqual(observed[mc.MENU_ENTRIES["rest"]],refs["rest"][mc.PAYLOAD])
            shadow=root/"EFI/BOOT/limine.conf"
            shadow.write_bytes(b"unexpected boot menu")
            with self.assertRaisesRegex(ValueError,"tiene prioridad"):
                mc.checked_media(root,refs)
            shadow.unlink()
            contract=root/"limine.conf"
            contract.write_bytes(contract.read_bytes().replace(b"timeout: no",b"timeout: 0"))
            with self.assertRaisesRegex(ValueError,"no coincide"):
                mc.checked_media(root,refs)

    def test_menu_legend_blocks_wrong_entry(self):
        p=panel("rest")
        p["legend"]=mc.MENU_LEGENDS["spin"]
        with self.assertRaisesRegex(ValueError,"otra variante"):
            mc.validate_panel("rest",p)
        p["legend"]=mc.MENU_LEGENDS["rest"]
        self.assertEqual(mc.validate_panel("rest",p),p["rows"])

    def test_inverted_percentiles_rejected(self):
        p=panel("spin")
        p["rows"]["5 P50 / P99"]=[30,20]
        with self.assertRaisesRegex(ValueError,"percentiles incoherentes"):
            mc.validate_panel("spin",p)

    def test_cli_round_trip_and_photo_tampering(self):
        def call(*args,answers=()):
            out=io.StringIO()
            with patch.object(sys,"argv",["master_compare",*map(str,args)]), \
                 patch("builtins.input",side_effect=answers), redirect_stdout(out), redirect_stderr(out):
                mc.main()
            return out.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            packs={}
            refs={}
            for mode in mc.LABEL:
                packs[mode]=root/mode
                refs[mode]={}
                for n in mc.KNOWN:
                    p=packs[mode]/n
                    p.parent.mkdir(parents=True,exist_ok=True)
                    content=(mode+n).encode()
                    p.write_bytes(content)
                    refs[mode][n]=hashlib.sha256(content).hexdigest()
            with patch.object(mc,"ROOT_SESSION",root),patch.object(mc,"ROOT",root), \
                 patch.object(mc,"references",return_value=refs):
                log=root/call("init","--setup","synthetic test").splitlines()[0]
                self.assertIn("PAUSE",call("media",packs["spin"]))
                for i,mode in enumerate(mc.ORDER,1):
                    p=panel(mode,i,20 if mode=="spin" else 0)
                    photo=root/f"test-{i}.jpg"
                    photo.write_bytes(b"\xff\xd8\xff"+bytes([i])*42+b"\xff\xd9")
                    answers=["SI",p["title"],p["footer"],
                             *(" ".join(f"{v:X}" for v in p["rows"][k]) for k in mc.rows_for(mode))]
                    completed=call("add",log,"--media",packs[mode],"--photo",photo,answers=answers)
                    self.assertIn(f"Guardado {i}/6",completed)
                end=call("compare",log)
                self.assertIn("reposo_menor",end)
                report=json.loads((log/"comparison.json").read_bytes())
                self.assertEqual(len(report["evidence"]),6)
                card=mc.read_session(log,refs)
                first=log/card["runs"][0]["photo"]
                first.write_bytes((log/card["runs"][1]["photo"]).read_bytes())
                with self.assertRaisesRegex(ValueError,"foto duplicada o modificada"):
                    mc.read_session(log,refs)
                p=packs["rest"]/mc.PAYLOAD
                p.write_bytes(b"model")
                with self.assertRaisesRegex(ValueError,"no coincide"):
                    mc.checked_media(packs["rest"],refs)


if __name__=="__main__":
    unittest.main()
