"""Q35: Doom en CPL3 recibe teclado/raton USB durante el mismo arranque."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.doom.doom_audio_stream import listen
from tools.doom.doom_launch import launch
from tools.doom.doom_usb_layout import RAM, image
from tools.doom.doom_usb_observe import observe
from tools.input.input_bench import boot
from tools.platform.platform_contract import ROOT, require, sha256


def machine(args,name,bridge):
    args[args.index("-m")+1]="256M"
    return args


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--elf",type=Path,help="Usar un ELF usb-live de este mismo banco")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--video",action="store_true",help="Verificar la salida VGA via QMP")
    mode.add_argument("--show",action="store_true",help="Jugar en la ventana QEMU (F4 enfoca, F5 suelta)")
    p.add_argument("--hud",action="store_true",help="Telemetria MangoHud por recibos HPET")
    p.add_argument("--clock",action="store_true",help="Reloj monotonico HPET y prueba de ritmo USB")
    p.add_argument("--autofocus",action="store_true",help="Verificar el foco inicial de la ventana de juego")
    p.add_argument("--full-rows",action="store_true",help="Referencia: volver a enviar 600 filas por cuadro")
    p.add_argument("--compositor",action="store_true",help="Dos superficies y recibos de doble bufer")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--audio",dest="audio",action="store_const",const=5,default=0,
                      help="Capturar PCM con reloj Rust y bloques de 5 ms; requiere --clock")
    mode.add_argument("--audio-1ms",dest="audio",action="store_const",const=1,
                      help="Capturar PCM con reloj Rust y bloques de 1 ms; requiere --clock")
    pause=p.add_mutually_exclusive_group()
    pause.add_argument("--stall-audio-test",action="store_true",
                       help="Atasco sin cesion: el temporizador entra al mezclador en otra pila")
    pause.add_argument("--pause-audio-test",action="store_true",
                   help="Pausar el motor 500 ms tras el primer disparo; requiere --audio --clock")
    p.add_argument("--replay-isolated",action="store_true",help="Repetir la orden real en otra VM con audio aislado")
    p.add_argument("--meter",action="store_true",help="Medidores por pista y recortes en la consola; requiere --listen")
    p.add_argument("--limit",action="store_true",help="Limitar picos stereo; requiere audio")
    p.add_argument("--block-ms",type=int,choices=range(1,6),
                   help="Bloque PCM fijo del invitado; requiere --listen o --audio")
    p.add_argument("--gain",type=int,default=100,help="Ganancia maestra 0..500%%; requiere audio")
    p.add_argument("--listen",action="store_true",help="Enviar PCM de QEMU a Windows; requiere --show --clock")
    route_mode=p.add_mutually_exclusive_group()
    route_mode.add_argument("--audio-route",action="store_true",help="Mostrar Ruta Audio en esta consola con --listen")
    route_mode.add_argument("--audio-route-test",action="store_true",
                            help="Probar devolucion, espera y descarte con --audio --clock en Windows")
    route_mode.add_argument("--ac97-test",action="store_true",help="Un clip del juego por DMA AC97 en Q35")
    route_mode.add_argument("--audio-recovery-test",action="store_true",
                            help="Probar perdida y nueva captura PCM con Doom activo")
    route_mode.add_argument("--ac97-queue-test",action="store_true",help="Cola circular AC97 liberada por IRQ")
    route_mode.add_argument("--ac97-recover-test",action="store_true",help="Recuperar la cola AC97 tras perder IRQ")
    p.add_argument("--ac97-revoke-dma",action="store_true",help="Retirar hojas y esperar AMD-Vi antes de reabrir")
    p.add_argument("--ac97-no-retire-ack",action="store_true",help="Control DMA: no escribir el acuse de retiro")
    p.add_argument("--ac97-hold-irq",action="store_true",help="Control: DMA listo, sin devolucion IRQ")
    args=p.parse_args()
    if args.ac97_no_retire_ack and not args.ac97_revoke_dma:
        p.error("--ac97-no-retire-ack requiere --ac97-revoke-dma")
    if args.ac97_revoke_dma and not args.ac97_recover_test:
        p.error("--ac97-revoke-dma requiere --ac97-recover-test")
    if args.ac97_hold_irq and not args.ac97_queue_test:
        p.error("--ac97-hold-irq requiere --ac97-queue-test")
    queue=args.ac97_queue_test or args.ac97_recover_test
    ac97=args.ac97_test or queue
    if ac97 and (args.audio!=5 or args.block_ms not in (None,5) or not args.clock or args.show or args.hud
            or args.replay_isolated or args.pause_audio_test or args.stall_audio_test or args.gain!=100 or args.limit):
        p.error("AC97 requiere --audio --clock a 100%, sin HUD ni otros ensayos")
    if args.audio_recovery_test and (not args.audio or not args.clock or not args.hud or args.show
            or args.replay_isolated or args.pause_audio_test or args.stall_audio_test or args.gain==0):
        p.error("--audio-recovery-test requiere --audio --clock --hud sin otros ensayos")
    if args.audio_route and not args.listen:
        p.error("--audio-route requiere --listen")
    if args.audio_route_test and (not args.audio or args.show or args.replay_isolated or
                                   args.pause_audio_test or args.stall_audio_test):
        p.error("--audio-route-test requiere --audio --clock sin otros ensayos de audio")
    if not 0<=args.gain<=500 or (args.gain!=100 and not (args.listen or args.audio)):
        p.error("--gain admite 0 a 500 en modos de audio")
    if args.listen:
        if not (args.show and args.clock and not args.audio):
            p.error("--listen exige --show --clock sin perfil de captura")
        args.audio=args.block_ms or 5
    elif args.audio and (args.show or not args.clock):
        p.error("--audio y --audio-1ms son bancos sin ventana; requieren --clock")
    if args.block_ms is not None and not args.listen:
        if not args.audio or (args.audio==1 and args.block_ms!=1):
            p.error("--block-ms requiere --listen o --audio; --audio-1ms queda fijo")
        args.audio=args.block_ms
    if args.replay_isolated and (not args.audio or args.show or args.gain!=100 or args.limit):
        p.error("--replay-isolated exige --audio --clock a 100% y sin limitador")
    if args.meter and not args.listen:
        p.error("--meter requiere --listen")
    if args.limit and not args.audio:
        p.error("--limit requiere --listen o --audio")
    if (args.pause_audio_test or args.stall_audio_test) and (not args.audio or args.show or args.autofocus):
        p.error("las pruebas de pausa/atasco requieren --audio, sin --show ni --autofocus")
    if args.stall_audio_test and args.hud:
        p.error("--stall-audio-test usa el perfil sin --hud")
    autofocus=args.autofocus or args.show
    video=args.video or args.show or args.hud or args.clock or autofocus or args.compositor
    require(video or not args.full_rows,"--full-rows requiere salida de video")
    folder=Path(tempfile.mkdtemp(prefix="doom-usb-live-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    app=args.elf
    if app is None:
        out=folder/"app"
        out.mkdir()
        launch(out.resolve(),usb_live=True,video=video,hud=args.hud,clock=args.clock,
               autofocus=autofocus,full_rows=args.full_rows,compositor=args.compositor,audio=args.audio,audio_gain=args.gain,
               audio_pause=args.pause_audio_test,audio_limit=args.limit,audio_stall=args.stall_audio_test,ac97=args.ac97_test,
               ac97_queue=queue,ac97_recover=args.ac97_recover_test)
        app=out/"doom.elf"
    plan=json.loads(app.with_name("loader.json").read_bytes())
    require(plan["keys"]=="usb" and bool(plan.get("scanout"))==video
            and bool(plan.get("mango_hud"))==args.hud and bool(plan.get("game_clock"))==args.clock,
            "ELF de otro modo")
    require(plan.get("audio_block_ms",0)==args.audio and plan.get("audio_gain",100)==args.gain,
            "ELF de otro modo de audio o ganancia")
    require(bool(plan.get("audio_pause"))==args.pause_audio_test and
            bool(plan.get("audio_stall"))==args.stall_audio_test,"ELF de otro modo de pausa o atasco")
    require(bool(plan.get("audio_limit"))==args.limit,"ELF de otro modo de limitador")
    require(not args.audio or plan.get("audio_stream_version")==4,
            "ELF de audio anterior al flujo 1..5 ms; reconstruir sin --elf")
    require(not (args.audio_route or args.audio_route_test or args.audio_recovery_test) or plan.get("audio_events_version") in (2,3),
            "ELF sin recibos de Cabina Audio: reconstruir sin --elf")
    require(bool(plan.get("ac97_single_clip"))==args.ac97_test and
            bool(plan.get("ac97_queue"))==queue and
            bool(plan.get("ac97_recover"))==args.ac97_recover_test,"ELF de otro proveedor AC97")
    require(bool(plan.get("compositor"))==args.compositor,"ELF de otro compositor")
    require(bool(plan.get("autofocus"))==autofocus,"ELF de otro modo de foco")
    require(bool(plan.get("dirty_rows"))==(video and not args.full_rows),"ELF de otro modo de filas")
    blob,l,entries,rx=image(folder/"kernel",app,plan,video=video,hud=args.hud,clock=args.clock,
                            hold_irq=args.ac97_hold_irq,revoke=args.ac97_revoke_dma,mask_ack=args.ac97_no_retire_ack)
    print("RX",rx,flush=True)
    if args.show:
        print("Entrada activa al inicio. F5 o Super liberan; F4 reactiva. Cierra QEMU para salir.",flush=True)
        if plan.get("audio_events_version") in (1,2,3):
            print("Cabina Audio: las dos ultimas voces de pistola aparecen debajo del juego.",flush=True)
        if args.listen:
            print(f"Audio: bloque fijo de {args.audio} ms, ganancia {args.gain}%. F9 pistola, F10 otros.",flush=True)
            if args.limit:
                print("Limitador stereo activo.",flush=True)
            elif args.gain>100:
                print("Ganancia superior a 100%: algunos picos pueden saturar.",flush=True)
        if args.compositor:
            print("F6 mueve el panel; F7 retira Doom; F8 vuelve a mostrarlo.",flush=True)
        listener=(lambda m,c,p:listen(m,c,p,l,plan,RAM,meter=args.meter,show_route=args.audio_route)) if args.listen else None
        boot((folder/"live").resolve(),blob,listener,configure_machine=machine,
             interactive=True,interactive_title="BMO-X2_R / Freedoom Q35")
        return
    def active_machine(a,n,b):
        machine(a,n,b)
        if ac97:
            slot="0a.0" if queue else "1b.0"
            i=a.index("amd-iommu,dma-remap=on")+1
            a[i:i]=["-device",f"AC97,addr={slot},audiodev=capture",
                "-audiodev","wav,id=capture,path=ac97.wav,out.frequency=48000,out.channels=2,out.format=s16"]
        return a
    result=boot((folder/"run").resolve(),blob,lambda m,c,p:observe(m,c,l,entries,plan,p,route_test=args.audio_route_test,
                                                recovery_test=args.audio_recovery_test,hold_ac97_irq=args.ac97_hold_irq,
                                                revoke_ac97=args.ac97_revoke_dma,mask_ac97_ack=args.ac97_no_retire_ack),
                configure_machine=active_machine)
    report=dict(state="qemu",same_boot=True,real_usb_model=True,engine_cpl=3,scanout=video,
        dirty_rows=plan.get("dirty_rows",False),simulated_clock=not args.clock,game_clock=plan.get("game_clock"),mango_hud=plan.get("mango_hud"),rx_critical=rx[0],rx_aux=rx[1],elf_sha256=sha256(blob),result=result)
    if args.stall_audio_test:
        negative,nl,ne,_=image(folder/"kernel-negative",app,plan,video=video,hud=args.hud,
                               clock=args.clock,stall_redirect=False)
        report["stall_negative"]=boot((folder/"run-negative").resolve(),negative,
            lambda m,c,p:observe(m,c,nl,ne,plan,p,stall_negative=True),configure_machine=machine)
        print("GREEN control sin desvio:",report["stall_negative"],flush=True)
    if args.ac97_test:
        from tools.doom.doom_ac97_live import check_output
        proof=result["ac97"]
        check_output(folder/"run",proof,*proof.pop("_addresses"))
    if queue:
        from tools.doom.doom_ac97_queue import verify_output
        proof=result["ac97_queue"]
        verify_output(folder/"run",proof,*proof.pop("_addresses"),hold_irq=args.ac97_hold_irq,
                      recover=args.ac97_recover_test,mask_ack=args.ac97_no_retire_ack)
    report_path=folder/"report.json"
    report_path.write_text(json.dumps(report,indent=2)+"\n","ascii")
    if args.replay_isolated:
        subprocess.run([sys.executable,"-B","-m","tools","audio_pair","--isolated-voice",
                        "--from-doom",report_path],cwd=ROOT,check=True)
    print("GREEN Q35: Doom en CPL3 avanza, para y gira con USB vivo en el mismo arranque.")
    if args.audio_recovery_test:
        print("GREEN Q35: voz descartada no reaparece; Doom responde y el siguiente PCM coincide.")
        return
    if queue:
        if args.ac97_no_retire_ack:
            print("GREEN AMD-Vi: sin acuse, ninguna ventana nueva ni reutilizacion.")
        elif args.ac97_revoke_dma:
            print("GREEN AMD-Vi: ambas generaciones retiradas; sonido nuevo en la misma partida.")
        elif args.ac97_recover_test:
            print("GREEN AC97: la partida conserva audio nuevo tras perder IRQ; no repite PCM viejo.")
        elif args.ac97_hold_irq:
            print("GREEN AC97: sin IRQ no se devolvio ni se reutilizo ningun periodo.")
        else:
            print("GREEN AC97: cola circular de Freedoom con devoluciones por IRQ.")
        return
    if args.ac97_test:
        print("GREEN AC97: el clip en vivo pasa por DMA bajo AMD-Vi y Doom sigue activo.")
        return
    if args.audio_route_test:
        print("GREEN Cabina Ruta: Windows devolvio la primera voz; la segunda quedo pendiente y luego se descarto.")
        return
    if video:
        print("GREEN filas VGA:",result["frames"][-1]["scanout"])
    if args.audio:
        print("GREEN audio: disparo PCM de Doom en Ring 3.",result["audio"])
    if args.compositor:
        print("GREEN compositor: mover el segundo panel uso",result["compositor"]["move"]["rows"],"filas sin reenviar Doom.")
    if autofocus:
        print("GREEN INPUT ON/OFF: W inicial funciona sin F4.",result["autofocus"])
    if args.clock:
        print("GREEN reloj: Doom mantiene el ritmo con y sin USB.",result["clock"])
    if args.hud:
        print("GREEN MangoHud: HPET medido, pixeles del juego intactos.",result["frames"][-1]["hud"])
    elif video:
        print("GREEN VGA: 480000 pixeles cotejados en cada cuadro; sin flip atomico.")


if __name__=="__main__":
    main()
