"""Composicion por bandas en el anfitrion, con un cuadro real de Freedoom."""
import json
import tempfile
from pathlib import Path

from tools.doom.doom_color import reference
from tools.platform.platform_contract import ROOT, require, run, sha256

CORE = "ring3/desktop/doom/frame_bands.rs"
DRIVER = "tools/doom/frame_bands_host.rs"
COUNT = 800 * 600
ORDERS = [(1, 5, 10, 11), (11, 10, 5, 1)]


def matches(raw, expected):
    if len(raw) != 4 * COUNT or raw[3::4] != bytes(COUNT):
        return False
    rgb = bytearray(3 * COUNT)
    rgb[0::3], rgb[1::3], rgb[2::3] = raw[2::4], raw[1::4], raw[0::4]
    return rgb == expected


def main():
    seed, expected, frame_hash = reference()
    require(len(seed) == 640 * 400 * 4, "semilla XRGB invalida")
    parent = ROOT/"build/host"
    folder = Path(tempfile.mkdtemp(prefix="frame-bands-", dir=parent))

    print(folder.relative_to(ROOT), flush=True)
    test, binary = folder/"bands-test.exe", folder/"bands-host.exe"
    print(run("rustc", "--version").strip())
    run("rustc", "--edition=2024", "-Dwarnings", "--test", CORE, "-o", test)
    print(run(test).strip())
    run("rustc", "--edition=2024", "-Dwarnings", "-O", DRIVER, "-o", binary)
    source = folder/"input.xrgb"
    source.write_bytes(seed)
    cases = [json.loads(line) for line in run(binary, source, folder).splitlines()]
    require([(c["round"], c["workers"]) for c in cases] ==
            [(i, n) for i, order in enumerate(ORDERS, 1) for n in order], "orden de casos")
    for c in cases:
        ticks = sorted(c["samples_ns"])
        require(len(ticks) == 108 and all(t > 0 for t in ticks) and
                c["p50_ns"] == ticks[53] and c["p99_ns"] == ticks[106], "percentiles")
        run_id = str(c["round"]) + "-" + str(c["workers"])
        raw = (folder/(run_id + ".xrgb")).read_bytes()
        require(matches(raw, expected), "pixel distinto en " + run_id)
        c["xrgb_sha256"] = sha256(raw)
        print(f'host {run_id}: p50 {c["p50_ns"]/1000:.1f} us / p99 {c["p99_ns"]/1000:.1f} us')
    corrupted = bytearray(raw)
    corrupted[-4] ^= 1
    require(not matches(corrupted, expected), "oraculo acepto un pixel corrupto")
    report = dict(state="host", workload="freedoom_rgb_scale", source_sha256=frame_hash,
                  pixels=COUNT, affinity="OS", bmo_smp=False, qemu=False,
                  timed_scope="dispatch_render_join_without_thread_creation",
                  adversarial_pixel_rejected=True, cases=cases)
    (folder/"report.json").write_text(json.dumps(report, indent=2)+"\n", "ascii")
    print("GREEN host: todos los cuadros iguales al oraculo RGB")


if __name__ == "__main__":
    main()
