"""BMO 0.3 arena contract. Synthetic HOST memory; never program a device."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tools.phase03 import assess
from tools.platform.dte_plan import DENIED, PAGE, PER_PAGE, layout, verify

ROOT=Path(__file__).resolve().parents[2]
REPORT=ROOT/"Reports/dte-arena03.json"
SIZE=65536*len(DENIED)
FULL=SIZE//PAGE
DOC="https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf"


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def spans(values,limit):
    result=[]
    for start,end in values:
        require(type(start) is type(end) is int
                and PAGE<=start<end<=limit and start%PAGE==end%PAGE==0,"intervalo fisico")
        result.append((start,end))
    result.sort()
    require(all(a[1]<=b[0] for a,b in zip(result,result[1:])),"intervalos solapados")
    return result


def disjoint(a,b):
    return a[1]<=b[0] or b[1]<=a[0]


def validate_arena(arena,available,reserved,segments,advertised,physical_bits):
    require(type(physical_bits) is int and 32<=physical_bits<=52,"ancho SPA")
    require(type(segments) is type(advertised) is int and segments in (1,2,4,8)
            and advertised in (1,2,4,8) and segments<=advertised,"segmentacion")
    limit=1<<physical_bits
    usable=spans(available,limit);blocked=spans(reserved,limit)
    require(len(arena)==segments,"segmento ausente")
    require(all(set(x)=={"segment","base","pages"} and type(x["segment"]) is int
                and type(x["base"]) is int and type(x["pages"]) is int for x in arena),"descriptor de segmento")
    memory=spans([(x["base"],x["base"]+x["pages"]*PAGE) for x in arena],limit)
    require([x["segment"] for x in arena]==list(range(segments)),"indice de segmento")
    require(all(type(x["pages"]) is int and x["pages"]==FULL//segments for x in arena),
            "cobertura completa DTE")
    require(all(any(lo<=a and b<=hi for lo,hi in usable) for a,b in memory),"fuera de RAM autorizable")
    require(all(disjoint(a,b) for a in memory for b in blocked),"arena invade reserva")
    # Exact bytes for every DeviceID, not merely count of observed devices.
    plan=layout(list(range(65536)),segments)
    buffers=[DENIED*(x["pages"]*PER_PAGE) for x in arena]
    verify(plan,buffers,list(range(65536)))
    require(sum(len(b) for b in buffers)==SIZE,"coste incorrecto")
    return hashlib.sha256(b"".join(buffers)).hexdigest()


def verify_reuse(identity,receipt):
    """Abstract, deny-first lifecycle. Fixture receipt, never hardware evidence."""
    require(set(identity)=={"scope","epoch","arena","boot"} and set(receipt)==set(identity)|{"exclusive_group",
            "handles_revoked","mappings_cleared","masters_disabled","pending_known_zero","iommu_invalidation_complete",
            "completion_fence","cpu_ack_mask"},"recibo incompleto o ajeno")
    require(identity["scope"]=="host_synthetic" and receipt["scope"]=="host_synthetic",
            "origen no autorizado en modelo")
    require(type(identity["epoch"]) is int and identity["epoch"]>0
            and receipt["epoch"]==identity["epoch"] and type(receipt["epoch"]) is int
            and receipt["arena"]==identity["arena"] and receipt["boot"]==identity["boot"],"recibo ajeno o anterior")
    for field in ("exclusive_group","handles_revoked","mappings_cleared",
                  "masters_disabled","pending_known_zero","iommu_invalidation_complete","completion_fence"):
        require(receipt[field] is True,"falta "+field)
    require(type(receipt["cpu_ack_mask"]) is int and receipt["cpu_ack_mask"]==0xfff,"faltan acuses")
    return "model_reusable_only"


def assess_arena():
    existing=assess()
    require(existing["state"]=="host" and existing["permissions"]==[]
            and existing["programmed"] is False and existing["drain_verified"] is False,
            "cambio de frontera de fase03")
    require(existing["scope"]["required"]==65531 and len(DENIED)==32 and FULL==512,"alcance IVRS")
    # Addresses below are artificial and have no correspondence to the Ryzen.
    available=[(0x1000000,0x1800000),(0x2000000,0x2800000)]
    reserved=[(0x1000000,0x1200000),(0x1600000,0x1800000)]
    models=[]
    rejected=[]
    def reject(name,fn,*args):
        try:
            fn(*args)
        except (ValueError,KeyError,TypeError):
            rejected.append(name);return
        raise ValueError("se acepto "+name)
    for count in (1,2,4,8):
        rows=[dict(segment=i,base=0x1200000+i*(SIZE//count),pages=FULL//count) for i in range(count)]
        digest=validate_arena(rows,available,reserved,count,8,48)
        models.append(dict(segments=count,pages=FULL,bytes=SIZE,deny_sha256=digest,
                           pages_per_segment=FULL//count,address_scope="synthetic_only"))
        for name,update in (("unaligned",{"base":rows[0]["base"]+1}),
                            ("reserved",{"base":0x1000000}),
                            ("outside",{"base":0x1800000}),
                            ("short",{"pages":rows[0]["pages"]-1}),
                            ("duplicate_index",{"segment":count})):
            altered=deepcopy(rows);altered[0].update(update)
            reject(name+"_"+str(count),validate_arena,altered,available,reserved,count,8,48)
        if count>1:
            altered=deepcopy(rows);altered[-1]["base"]=rows[0]["base"]
            reject("overlap_"+str(count),validate_arena,altered,available,reserved,count,8,48)
            reject("unsupported_"+str(count),validate_arena,rows,available,reserved,count,count//2,48)
        reject("outside_spa_"+str(count),validate_arena,rows,available,reserved,count,8,31)
    identity=dict(scope="host_synthetic",epoch=7,boot="fixture-boot-7",arena=models[-1]["deny_sha256"])
    receipt=dict(identity,cpu_ack_mask=0xfff,exclusive_group=True,handles_revoked=True,
                 mappings_cleared=True,masters_disabled=True,pending_known_zero=True,
                 iommu_invalidation_complete=True,completion_fence=True)
    require(verify_reuse(identity,receipt)=="model_reusable_only","oraculo")
    for field in receipt:
        bad=deepcopy(receipt)
        bad[field]=False if receipt[field] is True else 6 if field=="epoch" else 0x7ff if field=="cpu_ack_mask" else "wrong"
        reject("receipt_"+field,verify_reuse,identity,bad)
        bad=deepcopy(receipt);del bad[field]
        reject("missing_"+field,verify_reuse,identity,bad)
    require(len({m["deny_sha256"] for m in models})==1,"contenido distinto por segmentacion")
    return dict(target="0.3",state="host",scope="synthetic_memory_only",candidate=existing["candidate"],
                blockers=existing["blockers"],permissions=[],programmed=False,drain_verified=False,
                specification=DOC,entry_bits=dict(V=1,TV=0,IV=0,interrupt_remapping_verified=False),
                physical_reservation=False,ring0_code_added=0,ring0_data_added=0,
                observed_table_bytes=existing["usb13_reserved_bytes"],full_table_bytes=SIZE,
                extra_bytes=SIZE-existing["usb13_reserved_bytes"],models=models,
                synthetic_reuse="model_only",rejected=rejected,
                tools={name:hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                       for name in ("tools/platform/dte_arena03.py","tools/platform/dte_plan.py","tools/phase03.py")})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true");mode.add_argument("--review",action="store_true")
    p.add_argument("--require-metal",action="store_true")
    a=p.parse_args();report=assess_arena()
    if a.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    if a.review:
        require(report==json.loads(REPORT.read_bytes()),"informe distinto")
    print("0.3 HOST: arena completa",report["full_table_bytes"],"B; extra",report["extra_bytes"],
          "B; controles",len(report["rejected"]),"; 0 B Ring0; METAL BLOQUEADO")
    if a.require_metal:
        raise SystemExit(2)


if __name__=="__main__":
    main()
