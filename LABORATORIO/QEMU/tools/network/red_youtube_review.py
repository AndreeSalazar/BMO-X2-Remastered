"""Check the fixed-destination YouTube tunnel receipt; no networking in review."""
import argparse
import json
import subprocess
from pathlib import Path
from tools.network import red_virtio_brave as http
from tools.platform.platform_contract import ROOT, require, sha256

OUT=ROOT/"Reports/red-youtube-tunnel.json"
LOCAL=ROOT/"Reports/Mantenimiento/https-cargo-resolved-20261228.json"
HISTORICAL_REF="bffd486b8faebfca8c360de781126c9bbe3b9588"
BUILDER="tools/network/red_youtube_tunnel.py"
HOME=ROOT/"Reports/red-youtube-home.png"
ROBOTS=ROOT/"Reports/red-youtube-robots.png"
RUNS={
    "tls_lab":"red-youtube-tunnel-verofqb2",
    "denied":"red-youtube-tunnel-pyi82h_c",
    "youtube_tls":"red-youtube-tunnel-mdjyql0h",
    "brave_home":"red-youtube-tunnel-y1dwz2bt",
    "brave_robots":"red-youtube-tunnel-vai_6zlj",
}
def hashes():
    rows=http.source_hashes()
    for p in (Path("ring3/network/tunnel/Cargo.toml"),Path("ring3/network/tunnel/Cargo.lock"),
        Path("ring3/network/tunnel/src/lib.rs"),Path("ring3/network/tunnel/tests/contract.rs"),
        Path("ring3/network/virtio/guest/tunnel_live.rs"),Path("tools/network/red_youtube_tunnel.py")):
        rows[p.as_posix()]=sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
    return rows

def historical_pins(d):
    now=hashes()
    old=d["source_hashes"]
    if old==now:return True
    # Only the changed HOST builder may differ; the original evidence stays sealed.
    require(set(old)==set(now) and {p for p in old if old[p]!=now[p]}=={BUILDER},"unexpected source drift")
    historical=subprocess.check_output(["git","show",HISTORICAL_REF+":LABORATORIO/QEMU/"+BUILDER],cwd=ROOT)
    require(sha256(historical.replace(b"\r\n",b"\n"))==old[BUILDER],"historical builder mismatch")
    return False


def review_local(d):
    require(d["state"]=="qemu" and not d["metal"] and not d["external_network"] and
            d["source_hashes"]==hashes() and d["ring0_integrated_bytes_added"]==0,"local scope/source")
    require(d["historical_receipt_sha256"]==sha256(OUT.read_bytes().replace(b"\r\n",b"\n")),"historic receipt")
    rows=d["cases"]
    require(set(rows)=={"allow","allow_repeat","deny","deny_repeat"},"local cases")
    for label,row in rows.items():
        r=row["result"];relay=row["relay"]
        require(not row["external"] and row["supervisor_rx_bytes"]==2230 and
            r["debug"]=="KGURT" and r["cpl3_cs"]==0x23 and r["dma_cleared"] and r["bme_off"],label)
        if label.startswith("allow"):
            require(r["witness"]==0xb4000000 and r["status"]==200 and r["tls"]=="TLSv1.3" and
                0<r["egress"]<=262144 and 0<r["ingress"]<=1048576 and relay.get("connected"),label)
        else:
            require(r["witness"]==0xb5000000 and r["status"] is None and not r["ingress"] and not r["egress"]
                and not relay.get("connected"),label)
    for label in ("allow","deny"):
        require(rows[label]["image_sha256"]==rows[label+"_repeat"]["image_sha256"],"image repeat")
        require(rows[label]["image_sha256"]!=json.loads(OUT.read_bytes())["cases"]["tls_lab" if label=="allow" else "denied"]["image_sha256"],"new image is separate")
    print("REDZ current QEMU: 4 local runs, reproducible ELF per mode, TLS 1.3; denial zero bytes.")


def review(d):
    require(d["scope"]=="QEMU guest bounded opaque TLS tunnel with host fixed-origin relay" and not d["metal"]
        and not d["native_brave"] and not d["native_dns"],"scope/source")
    current=historical_pins(d)
    for name in RUNS:
        row=d["cases"][name];r=row["result"];relay=row["relay"]
        require(r["debug"]=="KGURT" and r["cpl3_cs"]==0x23 and r["dma_cleared"] and r["bme_off"],name)
        if name=="denied":
            require(r["witness"]==0xb5000000 and r["status"] is None and not r["egress"] and not r["ingress"]
                and not relay.get("connected"),"denial")
        else:
            require(r["witness"]==0xb4000000 and r["status"]==200 and 0<r["egress"]<=262144 and
                    0<r["ingress"]<=1048576 and r["translations"]>0 and relay.get("connected"),name)
            if row["external"]:
                require(relay["target"]=="www.youtube.com" and r["egress"]==relay["egress"]
                        and r["ingress"]==relay["ingress"],"relay byte count")
    require(d["cases"]["tls_lab"]["result"]["tls"]=="TLSv1.3" and not d["cases"]["tls_lab"]["external"],"lab TLS")
    require(d["cases"]["youtube_tls"]["result"]["tls"]=="TLSv1.3" and
            d["cases"]["youtube_tls"]["result"]["path"]=="/robots.txt","YouTube TLS")
    for name,path in (("brave_home",HOME),("brave_robots",ROBOTS)):
        r=d["cases"][name]["result"]
        require(r["browser"]=="Brave" and r["host_prefilter"]["forwarded"]==1 and
                r["screenshot_sha256"]==sha256(path.read_bytes()),name+" screenshot")
    require(d["cases"]["brave_home"]["result"]["title"]=="YouTube","homepage")
    print("REDZ HTTPS: historical receipt verified (local TLS, denial, public YouTube and two Brave captures).")
    if not current:
        review_local(json.loads(LOCAL.read_bytes()))
        print("External receipt belongs to previous image; current proof is loopback only.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--record",action="store_true")
    if p.parse_args().record:
        require(not any(p.exists() for p in (OUT,HOME,ROBOTS)),"evidence already recorded")
        cases={name:json.loads((ROOT/"build/host"/folder/"result.json").read_bytes()) for name,folder in RUNS.items()}
        for name,dest in (("brave_home",HOME),("brave_robots",ROBOTS)):
            dest.write_bytes((ROOT/"build/host"/RUNS[name]/"red-virtio-live-tunnel/youtube-brave.png").read_bytes())
        d=dict(scope="QEMU guest bounded opaque TLS tunnel with host fixed-origin relay",metal=False,
               native_brave=False,native_dns=False,source_hashes=hashes(),cases=cases,
               host_only_origin_resolution=True,home_page_assets_blocked=True,video_playback=False)
        review(d);OUT.write_text(json.dumps(d,indent=2)+"\n","ascii")
    else:review(json.loads(OUT.read_bytes()))

if __name__=="__main__":main()
