"""Referencias de los ELF base. Ningun --record puede cambiarlas."""
from hashlib import sha256

# Revision de partida 0d50a59. Cambiar una referencia requiere revisar el
# ELF completo, incluidos datos de entrega, clientes, permisos y relleno.
IMAGES = {
    "entry": "392c5704afc9b708637f3020ed088b6c89ee9feefdbb40b294f699b5dd03a0f5",
    "input_pair": "3ff0185ff7de2e8fff1ff2d086ebe38628037bf6293888118aef293679b50558",
    "input_bridge": "a8f41eba7921030ab87d125c8731f40c28e71f3fcc6e049da9d5f8ffa0c84f1e",
    "unified": "7640d61aed2012014085a03f1e657e649f2167796dbb687150af361962e9221f",
    "parked": "43ec22e0bb7060e53a453b9ca52a8d72b9129d3486c9e5373f5d66847980d919",
    "usb11": "de62d7b4a0015c8c2642c731dab17fdd31cae358aecc39ba8bc3bdd2b702d31a",
    "usb12": "b4d463963ce69b05d8a793e50899e391394812749d9ce29968d30a213ae3d9f4",
    "usb13": "7d1afc108829059ea36a0bfae2c7ab31980a44b0c8289a29ac7ffdae792c3d49",
}


# Sonda separada del grupo de referencia de 0d50a59.
LAB = {"usb16": "62484e0536a3c5eecccae67d4e472187d36678640adf9460cf802f54f38ee696",
       "usb15": "5f001fbbbc2b286d55f171b7b0aa9b5f30c3cee47b9ef05cd5fa3f2ee38e4737"}


def check_image(profile, image):
    if sha256(image).hexdigest() != (IMAGES | LAB).get(profile):
        raise ValueError(f"CORE {profile}: ELF distinto de la referencia independiente")


def check_manifest(manifest):
    entries = [m for m in manifest["modules"] if isinstance(m, dict) and m.get("id") == "entry"]
    if len(entries) != 1 or entries[0].get("profile") != "elf64":
        raise ValueError("CORE: falta la entrada ELF unica")
    for name, digest in (IMAGES | LAB).items():
        pin = entries[0] if name == "entry" else manifest.get(name)
        if not isinstance(pin, dict) or pin.get("image_sha256") != digest:
            raise ValueError(f"CORE {name}: manifiesto distinto de la referencia independiente")
