"""Interfaz QMP compartida por los bancos de arranque."""
import json
import re


class Monitor:
    def __init__(self, stream):
        self.stream = stream
        if "QMP" not in json.loads(self.stream.readline()):
            raise ValueError("QEMU no inicio QMP")
        self.command("qmp_capabilities")

    def command(self, name, **arguments):
        request = json.dumps({"execute": name, "arguments": arguments})
        self.stream.write(request.encode("ascii") + b"\n")
        self.stream.flush()
        while True:
            reply = json.loads(self.stream.readline())
            if "error" in reply:
                raise ValueError(str(reply["error"]))
            if "return" in reply:
                return reply["return"]

    def memory(self, address, width="g"):
        result = self.command(
            "human-monitor-command", **{"command-line": f"x /1{width}x {address:#x}"}
        )
        return int(re.search(r":\s+0x([0-9a-fA-F]+)", result)[1], 16)


def registers(m, i):
    return m.command("human-monitor-command",**{"command-line":"info registers","cpu-index":i})
