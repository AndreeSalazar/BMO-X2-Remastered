"""Modelo host de reserva indivisible. No concede PCI, IRQ, DMA ni handles."""
import itertools
import json
from dataclasses import dataclass

from tools.metal.quarantine_bench import PREFIX, REPORT, check
from tools.metal.metal_contract import assemble
from tools.platform.platform_contract import ROOT, require, sha256

MASK = 0x11b
BITS = (1,2,8,16,256)


def decode(values):
    require(len(values)==6 and all(type(x) is int and 0<=x<=0xffffffff for x in values),
            "formato de muestra")
    present,cmd,irqp,unknown,count,status = values
    require(present==MASK and count==257 and status==0,"muestra parcial")
    flags = dict(master=cmd&65535,decode=cmd>>16,intx_unmasked=irqp>>16,
                 pending=irqp&65535,unknown=unknown)
    require(all(v&~MASK==0 for v in flags.values()),"funcion ajena")
    return flags


@dataclass(frozen=True)
class Receipt:
    epoch: int
    members: tuple
    closed: tuple
    pending: int
    unknown: int


class Reservation:
    """Una instancia por grupo de laboratorio. Transiciones serializadas."""
    def __init__(self,members):
        require(len(set(members))==len(members)==5,"grupo ambiguo")
        self.members = members
        self.epoch = 1
        self.ticket = None

    def reserve(self,request,receipt):
        if (self.ticket is not None or request!=self.members or receipt.epoch!=self.epoch
                or receipt.members!=self.members or receipt.closed!=self.members
                or receipt.pending or receipt.unknown):
            return None
        self.ticket = object()
        return self.ticket

    def retire(self,ticket):
        if ticket is None or self.ticket is not ticket:
            return False
        self.ticket = None
        self.epoch += 1
        return True


def exercise(members):
    # El recibo limpio es una hipotesis del modelo. No se fabrica desde
    # un panel fisico ni se reutiliza entre dos retiradas.
    gate = Reservation(members)
    clean = Receipt(1,members,members,0,0)
    partial = 0
    for size in range(5):
        for subset in itertools.combinations(members,size):
            require(gate.reserve(subset,clean) is None,"peticion parcial")
            require(gate.reserve(members,Receipt(1,members,subset,0,0)) is None,"cierre parcial")
            partial += 2
    for bit in BITS:
        for pending,unknown in ((bit,0),(0,bit)):
            require(gate.reserve(members,Receipt(1,members,members,pending,unknown)) is None,
                    "estado sin confirmar")
    first = gate.reserve(members,clean)
    require(first is not None and gate.reserve(members,clean) is None and
            not gate.retire(object()) and gate.retire(first),"colision o baja ajena")
    require(gate.reserve(members,clean) is None,"recibo caduco")
    second = gate.reserve(members,Receipt(2,members,members,0,0))
    require(second is not None and not gate.retire(first) and gate.retire(second),"reserva anterior")
    return dict(partial_rejections=partial,uncertain_rejections=10,epochs=2)


def review_group(folder,rows):
    # Comparar el cierre de Q35 y el inventario 08 sin mezclar sus ELF.
    report = json.loads(REPORT.read_bytes())
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image,_,_ = assemble(folder/"lab-only",True,True)
    require(report["state"]=="qemu" and report["profile"]=="quarantine" and report["permissions"]==[]
            and report["sha256"]==sha256(image)==manifest["quarantine"]["sha256"]
            and report["sha256"]!=rows["board"]["sha256"],"perfil de cuarentena")
    lab = report["cases"][PREFIX]
    check(PREFIX,lab,image,"9")
    require([k for k,v in report["cases"].items() if v["debug"]=="9"]==[PREFIX],"cierre ambiguo")
    members = tuple(r[0] for r in lab["ecam"])
    flags = decode(rows["normal"]["values"][26:])
    require(flags["unknown"]==lab["values"][33]==0x13 and flags["master"]==lab["values"][30]==MASK,
            "discrepancia en el grupo sintetico")
    # El ensayo FENCE cierra Command. El perfil de lectura sigue sin
    # demostrar ausencia de pendientes en las funciones sin PCIe.
    return dict(scope="host",permissions=[],exclusive_metal=False,observed_q35=flags,
                closed_q35=list(members),model=exercise(members))


@dataclass(frozen=True)
class Release:
    # Prueba sintetica de cierre de un miembro. Ningun panel la produce.
    rid: int
    epoch: int
    session: object
    command: int
    irq_quiet: bool
    drained: bool
    unowned: bool


def handoff(gate,session,rows,entered,returned,retired):
    """Modelo host. Las dos tareas y las doce bajas solo son requisitos previos."""
    rows = tuple(rows)
    if (session is None or len(rows)!=5 or any(type(r) is not Release for r in rows)
            or any(type(v) is not int for v in (entered,returned,retired))
            or (entered,returned,retired)!=(6,6,0xfff)
            or tuple(r.rid for r in rows)!=gate.members):
        return None
    for r in rows:
        if (type(r.rid) is not int or type(r.epoch) is not int or
                r.session is not session or r.epoch!=gate.epoch or type(r.command) is not int
                or not 0<=r.command<=0xffff or r.command&0x407!=0x400
                or r.irq_quiet is not True or r.drained is not True or r.unowned is not True):
            return None
    return gate.reserve(gate.members,Receipt(gate.epoch,gate.members,gate.members,0,0))


def exercise_handoff(members):
    from dataclasses import replace
    gate = Reservation(members)
    session = object()
    clean = tuple(Release(rid,1,session,0x400,True,True,True) for rid in members)
    def take(rows,entered=6,returned=6,retired=0xfff):
        return handoff(gate,session,rows,entered,returned,retired)
    changes = [dict(command=c) for c in (0,0x401,0x402,0x404,0xffff)]
    changes += [dict(irq_quiet=False),dict(drained=None),dict(unowned=False),
                dict(session=object()),dict(epoch=2),dict(rid=-1)]
    for i,row in enumerate(clean):
        for change in changes:
            require(take(clean[:i]+(replace(row,**change),)+clean[i+1:]) is None,"cierre parcial")
    for mask in range(4095):
        require(take(clean,retired=mask) is None,"faltan bajas")
    for mask in (0,2,4,7):
        require(take(clean,entered=mask) is None and take(clean,returned=mask) is None,"servicio")
    token = take(clean)
    require(token is not None and take(clean) is None and gate.retire(token)
            and take(clean) is None,"colision o repeticion")
    return dict(scope="host",members=list(members),member_rejections=len(changes)*5,
                incomplete_masks=4095,service_rejections=8,permissions=[],exclusive_metal=False)
