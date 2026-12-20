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
