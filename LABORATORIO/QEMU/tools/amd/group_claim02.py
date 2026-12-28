"""Politica de grupo 0.2 con Rust, muestras del Ryzen y arranques Q35."""
import argparse
import json
from tools.amd import metal17, ryzen_inventory
from tools.input import combo02, smt02, usb16, usb15
from tools.platform.platform_contract import ROOT, require, run, sha256

REPORT=ROOT/"Reports/group-claim02.json"
RUST="ring3/drivers/pci-group/"
SOURCES=(RUST+"Cargo.toml",RUST+"src/lib.rs",RUST+"examples/metal_observation.rs",
         RUST+"examples/lab_observation.rs","tools/amd/group_claim02.py")
FAULT="core_4"
PCI="bme_0104"
LINKS={"vfio":"https://docs.kernel.org/driver-api/vfio.html",
       "amd_security":"https://github.com/torvalds/linux/blob/master/drivers/crypto/ccp/sp-pci.c",
       "no_flr":"https://github.com/torvalds/linux/blob/master/drivers/pci/quirks.c"}


def rust(example,values):
    raw=run("cargo","run","--quiet","--manifest-path","ring3/Cargo.toml","-p","bmo-pci-group",
            "--example",example,"--locked","--offline","--",*(f"{v:x}" for v in values))
    return json.loads(raw)


def physical(manifest):
    board=ryzen_inventory.review()
    row=json.loads((ROOT/"Reports/metal-86baba7.json").read_bytes())
    obs=metal17.audit(row,manifest,board)
    group=board["branches"][1]
    require(group["members"]==[0x41,0x2b00,0x2b01,0x2b03,0x2b04],"grupo distinto")
    rows={r["bus"]*256+r["address"]//65536*8+r["address"]%65536:r for r in board["rows"]}
    members=[dict(rid=rid,model=rows[rid]["model"],class_code=rows[rid]["class"]) for rid in group["members"]]
    require([(v["model"],v["class_code"]) for v in members]==[
        ("1022:1484","060400"),("1022:1485","130000"),("1022:1486","108000"),
        ("1022:149C","0C0330"),("1022:1487","040300")],"identidades de referencia")
    o=row["observed"];acs,pin=(int(v,16) for v in o["acs_pending_b_unknown"])
    b=rust("metal_observation",[obs["inherited_bme"],acs>>16,acs&65535,pin&65535,int(o["done_error"][0],16)])
    require(b==dict(status="denied",physical_authority=False,bme=9,acs_gap=31,protected=4,
                    no_flr=24,owner_unknown=31,drain_unknown=31,cpu_incomplete=True,
                    unverified_boundary=True,observation_only=True),"dictamen fisico")
    return dict(state="metal_observation",source=row["photo"],sha256=row["photo_sha256"],
                members=members,result=b,permissions=[],exclusive=False,programmed=False)


def check(cases,image,labels,files,reader):
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(files==json.loads((ROOT/"Reports/usb16.json").read_bytes())["files"],"ELF distinto")
    require(set(cases)=={"retire",FAULT},"casos")
    board=json.loads((ROOT/"Reports/amd-mp.json").read_bytes())["host"]
    pairs=smt02.geometry(board)
    usb16.verify(cases["retire"],image,reader,"retire")
    combo02.check(FAULT,PCI,cases[FAULT],image,reader,pairs)
    outputs={}
    for key,row in cases.items():
        a,z=row["before"],row["after"]
        require(a["ids"]==z["ids"]==list(range(12)) and row["dma"]["hardware"]["bdf"]=="00:05.0","driver")
        values=[]
        for sample in (a,z):
            for rid in usb15.MEMBERS:
                values.append(sample["branch"][hex(rid)]["command"])
        result=rust("lab_observation",values+[z["ready"]&4095,z["done"]&4095])
        require(result==dict(status="denied",hardware_authority=False,bme=31,changed=key!="retire",
                    cpu_incomplete=True,owner_unknown=31,unverified_boundary=True),"plan Q35 "+key)
        outputs[key]=dict(result=result,debug=z["debug"],ready=z["ready"],done=z["done"],passes=z["passes"],
                          driver_on="00:05.0",group_driver=False,permissions=[])
    return dict(target="0.2",state="qemu",profile="usb16",files=files,
                permissions_metal=[],exclusive=False,confirmed_intx_metal=None,
                reader_sha256=reader["sha256"],physical=physical(manifest),
                ring0_added_bytes=0,reference_links=LINKS,results=outputs,cases=cases,
                sources={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in SOURCES})


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group()
    g.add_argument("--review",action="store_true");g.add_argument("--record",action="store_true");a=p.parse_args()
    folder,image,labels,files,reader=smt02.collect()
    if a.review:
        saved=json.loads(REPORT.read_bytes());cases=saved["cases"]
    else:
        cases={"retire":usb16.trial(folder,image,labels,files,"retire",smt02.observe)}
        cases[FAULT]=usb16.trial(folder,image,labels,files,FAULT,smt02.observe,extra_pci=PCI)
    report=check(cases,image,labels,files,reader)
    if a.review:require(saved==report,"informe de propiedad distinto")
    else:(REPORT if a.record else folder/"claim.json").write_text(usb16.encode(report),"ascii",newline="\n")
    print("Rust: rama fisica denegada; 2 Q35 cotejados, cero derechos fisicos, CORE sin cambio.")


if __name__=="__main__":main()
