"""Brave HOST smoke test: Rust + REDZ via ephemeral headless profile.
No BMO guest traffic, no external HTTP, no user's existing browser profile.
"""
import argparse
import json
import os
import subprocess
import tempfile
import time
from playwright.sync_api import sync_playwright, Error as BrowserError
from pathlib import Path

from tools.platform.platform_contract import ROOT, require, sha256

FILE=ROOT/"Reports/red-brave-host.json"
SCREEN=ROOT/"Reports/red-brave-host.png"
URL="http://bmo.test:8080/"


def brave_path():
    choices=[Path(os.environ.get("ProgramFiles","C:/Program Files"))/"BraveSoftware/Brave-Browser/Application/brave.exe",
             Path(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"))/"BraveSoftware/Brave-Browser/Application/brave.exe",
             Path(os.environ["LOCALAPPDATA"])/"BraveSoftware/Brave-Browser/Application/brave.exe"]
    found=[p for p in choices if p.is_file()]
    require(found,"Brave no encontrado")
    return found[0]


def browser(brave,folder,shot):
    flags=["--disable-gpu","--disable-background-networking","--disable-component-update",
           "--disable-sync","--disable-extensions","--no-first-run","--no-default-browser-check",
           "--no-proxy-server","--disable-breakpad","--metrics-recording-only",
           "--disable-features=HttpsUpgrades,HttpsFirstModeV2,OptimizationHints",
           "--host-resolver-rules=MAP bmo.test 127.0.0.1"]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(brave),headless=True,args=flags,timeout=20000)
        try:
            ctx=browser.new_context(viewport={"width":1100,"height":700})
            def only_local(route):
                if route.request.url in (URL,URL+"favicon.ico"):
                    route.continue_()
                else:
                    route.abort()
            ctx.route("**/*",only_local)
            page=ctx.new_page()
            try:
                response=page.goto(URL,wait_until="domcontentloaded",timeout=12000)
                status=response.status if response is not None else None
                dom=page.content()
                if shot:page.screenshot(path=str(folder/"brave.png"),timeout=10000)
                return status,dom,""
            except BrowserError as err:
                return None,"",str(err)
        finally:
            browser.close()


def run_server(exe,brave,folder,mode,shot=False):
    folder.mkdir()
    log=folder/"server.log"
    with log.open("wb") as dest:
        proc=subprocess.Popen([exe,mode],cwd=folder,stdout=dest,stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            until=time.monotonic()+5
            while b"READY HOST 127.0.0.1:8080" not in log.read_bytes():
                require(proc.poll() is None and time.monotonic()<until,"servidor no iniciado (puerto ocupado?): "+log.read_text("utf8",errors="replace"))
                time.sleep(.05)
            status,dom,error=browser(brave,folder,shot)
            (folder/"dom.txt").write_text(dom,encoding="utf8")
            if shot:
                require(status==200 and "RED MAESTRO" in dom and "Rust + REDZ: autorizado" in dom,
                        "Brave no recibio pagina HOST: "+error)
                png=folder/"brave.png"
                require(png.is_file() and png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),"captura Brave")
            else:
                require(status!=200 and "Rust + REDZ: autorizado" not in dom,"egress denegado mostro pagina")
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=5)
    lines=log.read_text("utf8",errors="replace").splitlines()
    if shot:require(any("REDZ_AUTHORIZED response_bytes=104" in l for l in lines),"no autoriza segun Rust")
    else:
        require(any("REDZ_REJECTED Policy(Limit) response_bytes=0" in l for l in lines) and
                not any("REDZ_AUTHORIZED" in l for l in lines),"denegacion no demostrada")
    return dict(http_status=status,browser_error=error,lines=lines,dom_contains_redz="Rust + REDZ: autorizado" in dom,
                dom_sha256=sha256(dom.encode("utf8")))


def review():
    row=json.loads(FILE.read_bytes())
    require(row["state"]=="host" and row["qemu"] is False and row["external_network"] is False
            and row["positive"]["http_status"]==200 and row["positive"]["dom_contains_redz"]
            and row["negative"]["http_status"] is None and not row["negative"]["dom_contains_redz"]
            and row["screenshot_sha256"]==sha256(SCREEN.read_bytes())
            and row["source_sha256"]==sha256((ROOT/"ring3/network/transport/examples/host_brave.rs").read_bytes().replace(b"\r\n",b"\n")),
            "evidencia HOST")
    require(any("response_bytes=104" in l for l in row["positive"]["lines"]) and
            any("REDZ_REJECTED Policy(Limit) response_bytes=0" in l for l in row["negative"]["lines"]),"testigos")
    print("Brave HOST: 200 autorizado, cero bytes denegado; captura cotejada.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review",action="store_true")
    if parser.parse_args().review:return review()
    require(not FILE.exists() and not SCREEN.exists(),"evidencia ya existe")
    where=Path(tempfile.mkdtemp(prefix="red-brave-host-",dir=ROOT/"build/host"))
    print(where,flush=True)
    exe=ROOT/"ring3/network/transport/target/release/examples/host_brave.exe"
    require(exe.is_file(),"compilar ejemplo host_brave")
    brave=brave_path()
    positive=run_server(exe,brave,where/"allow","allow",True)
    negative=run_server(exe,brave,where/"deny","deny-egress")
    png=(where/"allow/brave.png").read_bytes();SCREEN.write_bytes(png)
    row=dict(state="host",browser="Brave headless",url=URL,tcp="Windows localhost",qemu=False,
             external_network=False,own_profile=True,positive=positive,negative=negative,screenshot_sha256=sha256(png),
             executable_sha256=sha256(exe.read_bytes()),source_sha256=sha256((ROOT/"ring3/network/transport/examples/host_brave.rs").read_bytes().replace(b"\r\n",b"\n")))
    FILE.write_text(json.dumps(row,indent=2)+"\n","ascii")
    print("Brave HOST real: allow + deny egress comprobados",positive["lines"],negative["lines"])


if __name__=="__main__":
    main()
