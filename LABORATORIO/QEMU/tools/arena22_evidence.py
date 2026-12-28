"""Read-only audit of already recorded Arena 22 evidence; never runs a guest."""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def contained(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Evidence file missing or outside audit directory")
    return path


def source_match(data, expected):
    if sha(data) == expected:
        return "exact"
    if sha(data.replace(b"\r\n", b"\n")) == expected:
        return "lf_normalized"
    return "different"


def dep_normalize(text, label):
    return text.replace(label + "\\overlay", "BUILD\\overlay").replace(
        label + "/overlay", "BUILD/overlay")


def dep_count(text):
    text = re.sub(r"\s+\\\r?\n", " ", text)
    return len([x for x in re.split(r"(?<!\\)\s+", text)
                if x and x not in ("kernel.o", ":")])


def audit(run_name):
    if not re.fullmatch(r"arena22-run-[A-Za-z0-9_]+", run_name):
        raise ValueError("Expected an existing Arena 22 run name")
    report = json.loads(contained(ROOT, "Reports/arena22-runtime.json").read_bytes())
    graph = json.loads(contained(ROOT, "Reports/arena22-super-grafo.json").read_bytes())
    closure = json.loads(contained(ROOT, "Reports/closure.json").read_bytes())
    if report.get("state") != "qemu" or report.get("profile") != "arena22-q35-experimental":
        raise ValueError("Unexpected evidence scope")
    run = (ROOT / "build/host" / run_name).resolve()
    if not run.is_relative_to((ROOT / "build/host").resolve()):
        raise ValueError("Invalid evidence run")
    expected = report["elf_sha256"]
    files = ["candidate/entry.elf", "repeat/entry.elf"]
    cases = report["cases"]
    if len(cases) != 8 or any(not re.fullmatch(r"[a-z_]+", c) for c in cases):
        raise ValueError("Unexpected case metadata")
    files += [f"case-{name}/esp/entry.elf" for name in cases]
    matched = sum(sha(contained(run, f).read_bytes()) == expected for f in files)
    sources = graph["source_sha256"]
    if len(sources) != 11:
        raise ValueError("Unexpected source evidence count")
    counts = {"exact": 0, "lf_normalized": 0, "different": 0}
    for name, digest in sources.items():
        counts[source_match(contained(ROOT, name).read_bytes(), digest)] += 1
    a = contained(run, "candidate/asm.d").read_bytes()
    b = contained(run, "repeat/asm.d").read_bytes()
    na = dep_normalize(a.decode("utf-8"), "candidate")
    nb = dep_normalize(b.decode("utf-8"), "repeat")
    matches = na == nb
    stats = report["stats"]
    passed = (matched == len(files) and not counts["different"] and matches
              and 0 < stats["rx"] <= 8192 and report["permissions_metal"] == [])
    return {"scope": "existing_qemu_evidence_identity_only", "passed": passed,
            "elf_files_matched": matched, "elf_files_expected": len(files),
            "case_count": len(cases), "source_matches": counts,
            "assembler_dependencies_match": matches,
            "assembler_dependencies_count": dep_count(na),
            "assembler_depfile_sha256": [sha(a), sha(b)],
            "rx_bytes": stats["rx"], "rx_limit": 8192,
            "metal_ready": False, "metal_blockers": closure["blockers"]}


def self_test():
    assert source_match(b"abc\n", sha(b"abc\n")) == "exact"
    assert source_match(b"abc\r\n", sha(b"abc\n")) == "lf_normalized"
    assert source_match(b"abc", sha(b"xyz")) == "different"
    assert dep_normalize("candidate/overlay/x", "candidate") == dep_normalize(
        "repeat/overlay/x", "repeat")
    assert dep_count("kernel.o : a b\\ c") == 2
    print("5 read-only evidence helper checks passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", help="Existing run directory name")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.run:
        parser.error("--run is required")
    result = audit(args.run)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())