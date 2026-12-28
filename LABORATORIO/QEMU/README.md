<p align="center">
  <img src="Doc/Assets/bmo-avatar.png" width="230" alt="BMO's monitor avatar with a cyan face and violet outline">
</p>

<h1 align="center">BMO-X2_R</h1>
<p align="center"><strong>Bare Metal Orquestador &middot; Remastered</strong><br>
An independent x86-64 operating system for the AMD Ryzen 5 5600X.</p>
<p align="center">
  <a href="#first-boot-on-ryzen">First boot</a> &middot;
  <a href="#one-master-eleven-workers">CPU and GPU</a> &middot;
  <a href="#how-a-keystroke-reaches-an-application">Architecture</a> &middot;
  <a href="#what-the-tests-prove">Evidence</a> &middot;
  <a href="#reproduce-the-results">Build and test</a> &middot;
  <a href="Sistema/README.md">Sistema</a> &middot;
  <a href="Actualizaciones/README.md">Actualizaciones</a> &middot;
  <a href="Doc/README.md">Documentation</a> &middot;
  <a href="REFERENCE.es.md">Referencia en castellano</a>
</p>

**What should a keyboard driver be allowed to do when it crashes?**
That question shapes BMO-X2_R. A driver needs a way to receive an interrupt,
move data and report a key. If it stops responding, the system must be able
to take those resources back while other programs keep running.

The project puts that responsibility in a small NASM kernel. Rust services
handle input and recovery in user space. The current QEMU build runs the USB
driver, its reader and two isolated workers in one image. A separate
[SMP experiment](Doc/Ring3/SMP-RUST.md) runs two Rust service instances on
different virtual cores with private stacks. On the reference Ryzen,
[probe 03](Reports/metal-ff64e32.json) brought all twelve threads online
and confirmed 88 targeted interrupts in one boot. [Probe 04B](Reports/metal-4e53616.json)
then completed 126 batches across two sessions on the same board.
[Probe 05](Doc/Metal/SONDA-05.md#resultado-en-ryzen) also recorded one
successful cancellation and restart on the reference Ryzen, without USB or DMA.
**The integrated Ring 0 v0.1 is a QEMU milestone.** The [v1.0 release criteria](Doc/Arquitectura/CIERRE-V1.md)
require six more checks on the same Ryzen image before a freeze.
The separately approved [2 MiB DTE reservation probe](Doc/Metal/SONDA-19.md)
also passed on the reference Ryzen: [one physical boot](Reports/metal-c47a325.jpg)
reported 512 reserved loader pages (type 6), all 65,536 deny-format DTE
entries, and zero DMA grants. The original photo and fourteen post-boot
file hashes are recorded in [the evidence](Reports/metal-c47a325.json).
The tables were not programmed into AMD-Vi. This separate probe adds
zero bytes to the integrated CORE and does not certify DMA isolation or drain.

**Working milestones:** 0.2.9 QEMU and 0.3.4 HOST with separate physical
reservation evidence. Neither integrated 0.2 nor 0.3 is closed. For
0.2, require same-image twelve-CPU retirement with active services and
exclusive PCI group ownership. The [Ring 3 group planner](Doc/Arquitectura/GRUPO-PCI-02.md)
now refuses a shared branch containing the AMD security function and
known FLR-sensitive devices. [Probe 20](Doc/Metal/SONDA-20.md)
executes that Rust observation in CPL3 on two APs before all twelve
withdrawals in QEMU; the physical candidate remains unbooted. For 0.3, require integrated RID/DTE
coverage and observed authorized DMA plus verified drain and invalidation.

## Repository map

- [OFICIAL/](../../OFICIAL/README.md) contains only source revisions admitted by physical METAL evidence; [LABORATORIO/QEMU/](CANDIDATOS/UNIFIED.md) pins the integrated QEMU candidate.
- [kernel/](kernel/) contains Ring 0 and the Ryzen profiles.
- [ring3/](ring3/) contains clients and services; the [desktop map](ring3/desktop/README.md)
  points to Cabina, rendering, workspaces, surfaces and the QEMU/Doom clients.
- [tools/](tools/) contains host builds and test commands;
  [Reports/](Reports/) contains their evidence and [Doc/](Doc/) the design notes.
- [Maintenance](Doc/Mantenimiento/README.md) documents folder ownership,
  retention and validated migrations; [SQGrafo/tests/](SQGrafo/tests/) contains its tests.

**Planned network architecture:** [RED MAESTRO](Doc/Ring3/RED-MAESTRO.md)
separates transport, HTTP, policy, coordination and hardware authority.
Partial HOST codecs and policy only; no live network service or change
to integrated CORE. See [Rust HTTP and REDZ](ring3/network/http/README.md)
and [five isolated CPL3 QEMU boots](Doc/Ring3/RED-QEMU.md).
[REDZ](REDZ/README.md) is BMO's own declarative policy language: Rust
compiler, bounded verifier and local Rust bridge tested on HOST.

## Start here: Ring 3 on QEMU

```powershell
python -B -m tools apps_bench --recovery-demo
```

The demo edits **Pixel** in workspace 1, then makes **Bars** miss its
deadline in workspace 2. Pixel keeps its edited surface and handle.
Bars is cleared, gets a fresh handle and responds to another click.
The test saves three screenshots and a report under `build/host`.
Only the test build of the Rust app stalls; the normal desktop ELF is unchanged.
This [demo](Doc/Ring3/APLICACIONES.md#demo-de-recuperacion) uses built-in
applications and the existing ABI, not a new syscall or external loader.

### DoomGeneric reference on Windows

`python -B -m tools doom_host` runs a headless Freedoom map and verifies
movement and frame output. `--play` opens the Windows build. This is
a reference for the [Ring 3 port](Doc/Ring3/PRIMER-JUEGO.md), not Doom
running inside BMO-X2_R or a MASTER scaling result.

To check the BMO side, first run `python -B -m tools doom_host --memory-wad`,
then `python -B -m tools doom_preview`. The QEMU guest presents a reduced
frame from the reference game at 800x600 and keeps it across a workspace
switch. Add `--show` and press Super + 1 (number row) for full screen,
then Esc to return to the desktop.
The separate `doom_guest` test now boots the DoomGeneric engine in
BMO Ring 3, verifies walking and turning with replayed keyboard and mouse
input, and extracts a MAP01 frame. It is not an interactive desktop session.
See [the guest test](Doc/Ring3/PRIMER-JUEGO.md#map01-generado-por-el-motor-invitado).
Run `python -B -m tools doom_usb_input --with-doom` to verify virtual USB
keyboard and mouse events through xHCI and the Ring 3 adapter, then replay
selected captured events in a separate engine boot. It does not yet run
the desktop and the game together. Run
`python -B -m tools doom_usb_live` for the separate same-boot Q35 build:
the driver receives live virtual USB input while the Ring 3 engine runs.
It records the game's output from RAM. Use `python -B -m tools doom_usb_live --video`
to verify the VGA output pixel by pixel and `python -B -m tools doom_usb_live --show`
to open the playable QEMU window. The game starts with input enabled.
`INPUT ON/OFF` shows game focus; F5 or Super releases it, and F4 restores it. The engine still uses a simulated clock, and this profile
does not replace the regular desktop. Add `--hud` to show the BMO port of
MangoHud FPS and frame-time metrics. It uses the Q35 HPET after the last
scanline copy, not the engine's simulated time; it does not measure the
monitor refresh rate. See [the telemetry contract](Doc/Ring3/MANGOHUD.md).
Add `--clock` to give the engine its own monotonic HPET clock. The test
compares Doom simulation tics with and without a burst of USB input,
independently of VGA completion or HUD statistics. Identical game rows
are now skipped after the first completed frame. Add `--full-rows` to
retest the original 600-row transfer path.
`python -B -m tools doom_usb_live --clock --audio` tests Freedoom sound
effects in Ring 3 and exports the captured pistol PCM as a WAV. It does
not open a guest sound device or the host speakers. On Windows, add
`--listen` to the interactive `--show --clock` command for the experimental
QMP playback bridge. Add `--block-ms 1` through `--block-ms 5` to choose a
fixed guest audio block; the default is 5 ms and video timing is unchanged. See
[the audio contract](Doc/Ring3/AUDIO.md). The new audio crate and existing USB HID decoder
share a [Ring 3 Cargo workspace](Doc/Ring3/CRATES.md).
Add `--compositor` to preview two logical surfaces in the same Ring 3
demo. F6 moves the independent panel, F7 withdraws Doom's surface and F8
reopens it. The ordinary desktop and process isolation are not affected.

For a full-color reference, run `python -B -m tools doom_color --show`.
This separate QEMU display test scales an unquantized 640x400 frame
to 800x600 in Ring 3. The engine still runs on Windows. Run
`python -B -m tools doom_iwad` to verify a separate guest drawing MAP01
from the actual Freedoom WAD in a read-only, non-executable mapping.

### What Ring 3 can change today

The [v0.1 compatibility check](tools/services/abi_lock.py) protects both
syscalls and the current Q35 kernel. It checks seven Rust call patterns,
the linked NASM and the exact operands that depend on the reader size.
The original unified and parked images retain their hashes.

The [earlier bridge experiment](Reports/workspaces.json) replays three
views on the host. The [live USB desktop](Reports/live.json) uses
direct xHCI on Q35 with two isolated processes. The USB driver and the
persistent Rust compositor now run in the same guest. The compositor owns
the keyboard policy. The kernel checks the display handle and copies
one bounded row per call.

### Run an app in each workspace

![Pixel running in workspace one in QEMU](Reports/apps-pixel.png)

Run **`python -B -m tools apps_bench --show`**. Press **F4** for Pixel
and click a square. Press **Super + keypad 2**, then **F5** for
[Bars](Reports/apps-bars.png). Click to set a bar height. Return with
**Super + keypad 1** to see the square you edited. **F6** closes the
current app and clears its private memory. F4 and F5 replace an existing
app. Close Cabina or Sistema with Esc before editing.

The [apps profile](Doc/Ring3/APLICACIONES.md) keeps nine independent
instances in one Q35 guest. Two built-in Rust programs share read-only
code with the compositor. Each instance has a private stack and a
32 by 32 pixel surface. The compositor receives a read-only view after
the app returns. One app runs at a time. External binaries and atomic
full-screen presentation remain open.

The [ten QEMU boots](Reports/apps.json) checked nine revocations,
nine new generations, page permissions, faults, timeouts and partial
updates. The 164-message run matched all 66 full-screen RGB snapshots
from [the previous build](Reports/apps-baseline.json). It copied
**16,560 rows instead of 34,344**, a 51.8% reduction in display writes.
A Pixel edit sends 20 rows. Repeating an unchanged bar height sends zero.

Rust marks a frame complete only after every row succeeds. Rejecting
row 300 leaves the frame pending. QEMU still displays rows as they
arrive. The [two-buffer implementation](ring3/desktop/surface/swap.rs) passed
host tests for cancellation, failed drawing and stale acknowledgements.
Its 3,840,000 bytes of pixel storage are outside the guest.

The proposed [Desktop roadmap](Doc/Ring3/PRESENTACION.md) places this
QEMU build at v0.2. The next milestone is a device-confirmed page flip
with two buffers. A third buffer is an optional game experiment if the
renderer stalls while waiting for a free surface. Compare missed refreshes
and input latency before enabling it. These milestones track the desktop
separately from Ring 0.

The image reserves 168 KiB including 56 KiB of Ring 0 data.
The extra 76 KiB over live covers the user pages. Ring 0 uses 8,176
bytes of NASM, including all 4,096 critical bytes. The original live
and unified images keep their hashes. This profile is QEMU only.

### Try the live desktop

![Workspace one captured from the live QEMU guest](Reports/live-home.png)

Run `python -B -m tools live_bench --show` from the project root. Give
the QEMU window focus. Each of the nine workspaces remembers its own
pointer position and focused panel until the compositor exits. Moving
the mouse never steals focus. [See a click in workspace six](Reports/live-pointer.png).

| Keys | Action |
|---|---|
| Left or right Super + keypad 1 through 9, or click a numbered button | Restore the selected workspace |
| F2 or click Cabina | Toggle [Cabin](Reports/live-cabin.png) with shortcut hints |
| F3 or click Sistema | Toggle [System](Reports/live-system.png) with the guest profile |
| Esc or click the background | Dismiss the current panel |

The [live test](Doc/Ring3/ESCRITORIO-USB.md) delivered all 386 messages,
including startup, and checked 290 screenshots across 206 updates. Moving
the pointer redraws at most 32 rows. This baseline has no application instances.
The image reserves 92 KiB including 56 KiB of supervisor data. NASM uses
8,012 bytes, 3,989 of them critical. The compositor uses 4,062 bytes of
code and constants and shares its private stack page with a 3,200-byte
row buffer. The bridged image retains its own 120 KiB reservation.

### Driver contracts v0.1

Keep Ring 0 small and let Ring 3 implement driver policy. A driver gets
handles to specific resources, with bounded rights and a way to revoke
them. There is no general physical-memory access operation. Add a
privileged mechanism only when a device demonstrates that it needs one,
with a byte budget and a test that rejects invalid use.

The [xHCI request](ring3/drivers/xhci/contract.json) declares a device,
memory, MMIO, interrupt, DMA, channel, timer and reset requirements.
The Rust HOST checks the version, driver digest and exact resource set.
[Typed Rust calls](ring3/drivers/contract.rs) use WAIT and INVOKE.
NASM enforces each handle and owns the hardware mappings. The four
existing guest images stayed byte-for-byte identical. Only the measured
Q35 profile is admitted by this HOST check. Dynamic loading remains open.

The [unified run](Reports/unified.json) covers 73 QEMU cases and two
worker mapping captures. The persistent case recorded 1,977 device
interrupts and 2,576 messages. The kernel uses 8,164 code bytes, including
4,090 critical bytes, and 68 KiB of data with the Q35 bridge.
The [first game test](Doc/Ring3/PRIMER-JUEGO.md) can target software
rendering in Ring 3 independently of the physical GPU.

## The BMO family

BMO stands for **Bare Metal Orquestador**. The name describes the kernel's
job of coordinating access to processor time, memory and devices. The monitor
avatar represents a system that can show its own state and explain why it
stopped. The artwork lives in the documentation and costs zero boot bytes.

| Generation | What it contributed |
|---|---|
| **BMO-X** | The original experiments with native execution, games and foreign application interfaces. |
| **BMO-X2** | Experience with the HOST toolchain, binary formats, dependencies and handles. The original tree is retained as a reference. |
| **BMO-X2_R** | A fresh kernel and ABI. Each privileged module has a purpose, a byte budget, a negative test and a record of the linked instructions. |

The long-term goal is a common foundation for a personal desktop, a game
console and a server. A desktop can change its graphics stack without
changing the rules for who owns a page of memory. Earlier projects guide
the tests. Their results belong to their own binaries.
[Project history](Doc/Arquitectura/ESTRATEGIA-RING0-HOST.md) &middot; [Earlier compatibility work](Doc/Ring3/PROTON-X-CASA.md#evidencia-de-referencia)

## First boot on Ryzen

The first physical CPU target is **AMD Ryzen 5 5600X**, with six cores and
two hardware threads per core. Focusing on one measured AMD configuration
keeps the amount of privileged code and the hardware test matrix manageable
for an independent project. There is no Intel support path in this profile.
The CPU signature alone cannot identify a unique retail model.

Select **BMO-X2_R** in the firmware boot menu. The project configuration
now skips the Limine menu. Previously installed media may still show
the two-second menu and will differ in the configuration check.
[Probe 05](Doc/Metal/SONDA-05.md) cancels one channel after 32 exchanges,
waits for all twelve processors to release the old mappings and starts
a fresh pair of Rust services. Each service must reject both old handles
and finish 255 batches. QEMU passed; one [physical run](Doc/Metal/SONDA-05.md#resultado-en-ryzen)
showed the same completion marker. This is not the integrated USB image.

**Photograph the entire panel**, including the last line, then reset
the machine. Look for `FIN / REINICIO 255 LOTES OK`. A stop is useful
evidence too. This diagnostic has no keyboard input, automatic upload,
disk log or DMA grant. Use
`python -B -m tools rust_probe --recovery --review --media A:/`
to verify all three files on the volume without writing to it.

![Probe 05 in QEMU](Reports/ryzen-recovery.png)

### Earlier physical result from probe 04B

[The original probe 04 photo](Reports/metal-d23af90.png) shows a stop
at phase `06`, status `58`, before either service registered a call.
The [board inventory](Reports/metal-d23af90.json) advertises a 32-bit
HPET. Probe 04 required a 64-bit counter. On the Ryzen, 04B read the
same ID from ACPI and hardware (`10228201`). Using the low 32 bits
let both sessions finish. Each worker recorded 193 calls in the last
session and seven local ticks over the run. Worker B woke inside WAIT.

![Probe 04B on the Ryzen 5 5600X](Reports/metal-4e53616.png)

[QEMU reference](Reports/ryzen-rust.png) and [physical record](Reports/metal-4e53616.json).
The physical record covers one boot of the earlier image.

### Previous physical result from probe 03

| Panel row | Observed on the reference board | What it measures |
|---|---|---|
| `FASE HOJA` | `00000009 8000001E` | Complete check using the AMD topology leaf |
| `FIRMA BSP` | `00A20F12 00000000` | CPU signature and boot processor APIC ID |
| `ON OFF` | `0000000C 00000014` | 12 enabled and 20 disabled entries in the firmware table |
| `MASK IO` | `00000FFF 00000002` | Enabled local APIC IDs 0 through 11 and two I/O APICs |
| `ID CORE` | `00000000 00000100` | Extended APIC ID and raw AMD core field on the boot processor |
| `NODE SMT` | `00000000 00000002` | Node field and threads per core on the boot processor |
| `MP LISTOS` | `00000FFF 00000FFF` | Twelve IDs in the directory and twelve processors ready |
| `RONDAS IPI` | `00000008 00000058` | Eight rounds of eleven acknowledged interrupts, 88 in decimal |
| `FIN ERROR` | `00000FFE 00000000` | All eleven workers finished and no error was recorded |

The [first physical probe](Reports/metal-5d0b3ae.json) confirmed the BSP
and firmware rows on this board. [Probe 02](Reports/metal-dd39524.json)
confirmed the reply from APIC 02. [Probe 03](Reports/metal-ff64e32.json)
records the full panel, the original photo hash and the three boot files
checked after the run. The [QEMU control](Reports/ryzen-ipi.png) uses
leaf `0000000B`. Its interrupt controller count and firmware table differ.

![Ryzen 5 5600X after eight rounds of eleven interrupts](Reports/metal-ff64e32.png)

Limine starts the secondary processors. Each worker verifies its identity
on a private stack and waits in `HLT`. MASTER sends a targeted interrupt
to one worker at a time. The worker checks the interrupt and the round
before acknowledging. A local timer ends a failed wait. MASTER polls with
a fixed limit during the experiment and halts after drawing the result.
Look for `FIN / 12 HILOS + 88 IPI OK`. If validation fails early, some
processors may still be waiting in the loader. Photograph the panel and
reset the machine promptly. The probe grants no DMA permissions.
[Phase guide](Doc/Metal/SONDA-IPI.md) &middot; [Assembly](kernel/cpu/amd/ryzen_5_5600x/ipi) &middot; [Test report](Reports/ryzen-ipi.json)

## One MASTER, eleven workers

The [MASTER experiment](Doc/CPU/MASTER-SMP.md) boots one NASM kernel on
twelve virtual processors. Core 0, thread 0 checks the topology and
coordinates the work. Each of the other eleven processors validates its
own assignment and executes a batch locally. A worker never has to call
back to MASTER for every item.

| Assignment | 5 workers | 10 workers | 11 workers |
|---|---|---|---|
| Core 0, thread 0 | Verify | Verify | Verify |
| Cores 1 through 5, thread 0 | 22 blocks each | 11 blocks each | 10 blocks each |
| Cores 1 through 5, thread 1 | Standby | 11 blocks each | 10 blocks each |
| Core 0, thread 1 | Standby | Standby | 10 blocks |

Each of eight rounds covers the same 28,160 integers in 110 blocks.
MASTER verifies every partial result. A missing response, incorrect
assignment or bad sum stops the test. Standby still polls in QEMU.
Comparing the three policies under load on the Ryzen is a separate test.

Run `python -B -m tools master_bench --review --show` to see the recorded
core, thread and blocks per round for each assignment. Drop `--review`
to rerun the 18 cases in QEMU. The [Ryzen directory](kernel/cpu/amd/ryzen_5_5600x/README.md)
separates boot, identity, topology, SMP, diagnostics and binary contracts.
The physical BSP probe and the USB service image remain separate.

### What each CPU can verify

The [local SMP test](Doc/CPU/SMP-LOCAL.md) calibrates each virtual processor's
timer against the HPET. On all twelve CPUs an interrupt preempts task A,
starts B and then returns to A on the next expiration. The test checks
both saved frames, general registers and separate x87/SSE state. All
tasks run in Ring 0 with one shared address space.

In eight rounds every processor reads a new page tag after invalidating
its translation. MASTER then removes the mapping and requires twelve
page faults at the expected address. Three fault injections show where
the test can recover and where it must stop.

| QEMU experiment | Observed result |
|---|---|
| Mask all twelve local timer interrupts | HPET handled 225 expirations and the run finished. |
| Halt worker 11 with ordinary interrupts disabled | A targeted NMI forced invalidation and the worker confirmed the page fault. |
| Suppress that NMI as well | MASTER refused to complete the barrier and kept the memory reserved. |

Run `python -B -m tools local_bench` for 30 QEMU boots or add `--review`
to check the recorded results. Loss of both time sources still requires
the external monitor. The local test exercises trusted Ring 0 tasks.

### Two Rust services in Ring 3

The [SMP service experiment](Doc/Ring3/SMP-RUST.md) boots twelve virtual CPUs
and runs two successive pairs of [one Rust program](ring3/services/pair.rs)
on LAPICs 2 and 4. Each has a separate page table root, a private stack,
a channel handle and an independent right to finish. They exchange
**64 words in each direction per session** using `INVOKE` and
`WAIT`. Each read retires its handle. Two alternating cells per sender
let a fast service publish its next word while its peer finishes the
previous read. The kernel checks the mailbox before sleeping,
wakes on an interprocessor interrupt and rechecks on timer interrupts
in case the notification was lost.

When one worker faults, the other observes cancellation, checks that its
channel has been revoked and uses its own completion handle. In a separate
test both workers stop making calls. QEMU captures both live address spaces
before the kernel removes their mappings at the session deadline. If an
invalidation acknowledgement is missing, the kernel retains the stacks
and mailbox contents. A live snapshot halfway through the exchange checks
the contents and generation tags of all four cells.

After a successful first session all twelve CPUs must acknowledge
invalidation before the BSP clears the stacks and mailboxes. The second
pair starts at the Rust entry point with fresh handles. The test checks
that the previous channel and completion handles are denied. A fault
in the first pair stops the restart. The test covers one restart only.

Run `python -B -m tools pair_bench` for 47 boots or add `--review` to check
the saved evidence. Each normal instance makes 209 calls. That covers
64 sends, 64 blocking waits, 64 reads, 16 deliberate rejections and
one completion. A normal boot delivers 256 words across both sessions.
USB, DMA and physical boot remain outside this profile.

### MASTER dispatches work to Rust

The [dispatch test](Doc/Ring3/MASTER-RUST.md) uses the same two isolated address
spaces. After all twelve CPUs report ready, the NASM supervisor supplies
the launch number and local APIC ID alongside two restricted handles.
The [Rust coordinator](ring3/services/master.rs) sends 63 ranges to a worker
and checks every returned sum. Once all twelve processors acknowledge
revocation, fresh instances exchange roles and process another 63 ranges.
The two sessions cover 32,256 integers. Only Ring 3 interprets the jobs.
Run `python -B -m tools pair_bench --dispatch` to reproduce the experiment.

### Sustained performance without overclocking

The [MASTER performance plan](Doc/CPU/MASTER-RENDIMIENTO.md) lets a game use
all six cores and twelve threads when that helps it meet a deadline.
A busy thread can also be waiting for another thread. Measure completed
work, late frames and input latency alongside CPU utilization.

Ring 0 enforces time budgets, isolation and revocation. The proposed Rust
scheduler in Ring 3 would distribute independent jobs through local queues,
let idle workers take ready batches within their own domain and enable
SMT siblings where measurements justify it. Serial dependencies still
limit how much of a frame can run in parallel.

At 240 FPS a frame takes about 4.17 ms. Waiting a full 1.25 ms timer
interval would spend 30% of that budget. The next IPC measurement needs
a distribution of wakeup delays under sustained load.

BMO-X2_R leaves clock, voltage, cooling and electrical limits to the
processor and firmware. CPU occupancy alone cannot establish power draw
or thermal headroom. The physical tests must record those separately.

### CPU and GPU cooperation

The proposed [CPU and GPU design](Doc/CPU/CPU-GPU.md) keeps CPU scheduling
and device permissions in Ring 0. A Rust service selects workload policy
in Ring 3. VERRANO prepares GPU work for graphics, compute and copy queues
where the device supports them. The GPU executes batches independently.
Completion events tell the CPU when a resource can be used again.

For a game, the CPU could prepare frame N+1 while the GPU renders frame N.
The goal is fewer late frames and lower input latency. The plan calls for
measuring queue delays, frame time percentiles and resource contention.
There is no GPU driver or frame-rate result in the CPU test.

## How a keystroke reaches an application

```text
Ring 3     xHCI driver  ->  input reader  ->  keyboard / mouse workers
                 |                |                       |
                 +-------- WAIT (0) and INVOKE (1) -------+
                                  |
Ring 0             handle checks, time, memory, IRQs
                                  |
Hardware                  CPU, IOMMU, USB
```

1. Ring 0 checks the device assignment and bounds the memory the device can reach.
2. The Rust driver waits for an event and decodes a USB completion.
3. The reader passes work to a keyboard or mouse service through a bounded channel.
4. On failure, the kernel can withdraw a grant. The test suite checks
   stale handles, missed interrupts, cancellation and service restart.

`WAIT = 0` suspends execution until an eligible event or deadline.
`INVOKE = 1` requests an operation on a specific handle. The kernel checks
the caller, object, rights, generation and operation. There is no root
identity or universal handle. The original BMO-X2 used the reverse call
numbers and requires an explicit ABI adapter.

[ABI](Doc/ABI.md) &middot; [Handle rules](Doc/INVOKE.md) &middot; [IPC](Doc/Ring3/IPC.md) &middot; [Driver boundary](Doc/Dispositivos/DRIVERS-RING3.md) &middot; [Unified services](Doc/Arquitectura/UNIFICADO.md)

## What the tests prove

Each row describes a separate image. **Do not install the Q35 service
images on the physical board.** Their PCI groups and DMA tables describe
virtual hardware.

| Profile | NASM code | Ring 0 data | Strongest evidence |
|---|---:|---:|---|
| [Ryzen BSP diagnostic](Reports/metal-5d0b3ae.json) | 1,741 B | 8 KiB | Physical BSP and ACPI inventory. |
| [MASTER + AP 02](Reports/metal-dd39524.json) | 2,547 B | 12 KiB | APIC 02 replied on the Ryzen. |
| [MASTER + IPI 03](Reports/metal-ff64e32.json) | 3,791 B | 64 KiB | 26 QEMU cases and one physical boot with 88 replies and zero errors. |
| [MASTER + RUST 04B](Reports/ryzen-rust.json) | 7,326 B | 92 KiB | 32 QEMU boots, 56 binary mutations and [one physical boot](Reports/metal-4e53616.json). |
| [MASTER + RUST 05](Reports/ryzen-recovery.json) | 7,612 B | 92 KiB | 38 QEMU boots, 68 binary mutations, 12 compile-time rejections. |
| [Resident service test](Reports/amd-resident.json) | 5,613 B | 92 KiB | QEMU only. 25 boots, 48 mutations and 10 rejected NASM inputs. |
| [USB B inventory](Reports/metal-e007276.json) | 4,516 B | 176 KiB | Physical inventory. Tables prepared privately, zero DMA grants. |
| [AMD multiprocessing experiment](Reports/amd-mp.json) | 725 B | 56 KiB | Twelve virtual processors computed separate sums. |
| [MASTER and SMP](Reports/amd-master.json) | 1,192 B | 56 KiB | Eight rounds, 880 blocks, 18 QEMU cases and 17 binary mutations. |
| [Local SMP](Reports/amd-local.json) | 4,015 B | 64 KiB | 24 context switches and 96 page tags per successful boot, 30 QEMU cases and 28 binary mutations. |
| [Rust services on SMP](Reports/amd-pair.json) | 5,343 B | 92 KiB | Two sessions, 256 messages, 47 QEMU cases and 58 binary mutations. |
| [MASTER with Rust jobs](Reports/amd-dispatch.json) | 5,349 B | 92 KiB | 126 jobs on two virtual cores, 157 critical bytes free. |
| [Unified services](Reports/unified.json) | 8,164 B | 68 KiB | 73 Q35 cases and two worker memory captures. |
| [Unified services with twelve LAPICs](Reports/parked.json) | 8,189 B | 68 KiB | 32 Q35 cases. One active boot processor and eleven halted peers sampled through QMP. |

MASTER uses 467 additional code bytes over the first MP experiment and
reuses its entire memory layout. Both reserve 60 KiB including the code
page. The coordinator avoids one multiplication per active acknowledgement.
This is an instruction-count change, not a measured speedup on the Ryzen.

The local SMP test reserves **68 KiB including code**. Twelve CPU pages
and four page tables use the entire 64 KiB data allowance for this QEMU
experiment. The new checks cost 1,165 code bytes and use the same pages.
The critical budget has **81 bytes left in this test**. The two normal
boots recorded 16 to 20 local interrupts per processor and consumed
5.0156 and 4.9531 seconds of QEMU process CPU time, including firmware.
The nominal 1.25 ms slice used 77,154 to 80,928 local timer counts.
TCG exposes a synthetic six-core topology through CPUID leaf 0Bh.
Physical timing under application load still needs separate validation.

The Rust SMP profile reserves **112 KiB** including both code pages,
92 KiB of kernel data, one shared 1,166-byte Rust program in its own page
and two private user stacks. It uses 3,933 of the 4,096 critical bytes.
The two normal boots took 5.9844 and 6.4375 seconds of QEMU process
CPU time including firmware. In the first boot, the two services
overlapped for 5.9787 ms in the first session and 0.6779 ms in the
second. With IPI and local timer delivery suppressed, HPET kept both
sessions moving. They recorded 224.6812 and 214.9445 ms of overlap.
These intervals include suspended time and describe the emulator.

Probe 04B also reserves 112 KiB. Its 3,879 critical bytes leave 217 bytes
free. The shared Rust program occupies 606 bytes of its 4 KiB page.
Two normal QEMU boots consumed 10.625 and 10.4844 seconds of process CPU
time including firmware. Power draw and temperature remain unmeasured.

The unified profile with twelve LAPICs has **3 bytes of code space left** and uses its full
4,096-byte critical budget. Its total ELF reservation is 120 KiB, including
user space and page alignment. In 1,024 input cycles, QEMU accumulated
6.125 CPU seconds over 14.9635 seconds. During 0.219 seconds of idle time
it accumulated 0.0156 CPU seconds. These figures describe the emulator.
Physical CPU power, temperature and game performance remain unmeasured.

[Green](Doc/SEMAFOROS.md) means a specific check passed on the stated
platform. Amber records uncertainty. Red blocks the affected use.
The [freeze report](Reports/closure.json) keeps those decisions separate.

## Reproduce the results

The current development scripts target Windows with PowerShell, Python,
Capstone 5.0.7, NASM 3.02, LLVM LLD, Rust with the `x86_64-unknown-none`
target, and QEMU with EDK2. Follow the [UEFI setup](Doc/Arquitectura/ARRANQUE-UEFI.md#repetir)
to prepare the pinned Limine binary. The target boots from UEFI and has
no host operating system dependency after handoff.

The unified checks also run Cargo offline against tools/host/Cargo.lock.
Populate the local Cargo cache before running them. Run these commands
from the repository root.

```powershell
python -B -m tools dependencies
python -B -m tools review_ring0
python -B -m tools survey_bench --ipi
python -B -m tools rust_probe
python -B -m tools resident_bench
python -B -m tools rust_probe --recovery
python -B -m tools desktop_preview
python -B -m tools tile_bench
python -B -m tools surface_bench
python -B -m tools display_bench
python -B -m tools workspace_bench
python -B -m tools live_bench
python -B -m tools apps_bench
python -B -m tools closure --require-frozen
```

The first two commands check the dependency graph, linked images and
recorded evidence. The next two boot probes 03 and 04B in virtual FAT volumes.
The resident test exercises cancellation, a user page fault and one clean restart in QEMU.
The recovery test boots probe 05. The host preview tests five discarded drafts and five
published frames. The tile test runs six QEMU boots with two isolated Rust services.
The surface test runs 16 QEMU boots covering page permissions, cancellation and reuse.
The display test compares five final views, samples the animation and checks fifteen failure cases.
The workspace test boots three USB cases and checks the resulting views on the host.
The live test boots four cases, reconnects the USB keyboard and mouse and compares guest RGB.
The apps test checks full RGB, row counts and recovery across all nine workspaces.
The last command returns **2** while physical requirements remain open.
Use `python -B -m tools checkpoint` for the general boot and USB regressions.
Run `python -B -m tools` for the complete command list.

| Start here | What to inspect |
|---|---|
| [Kernel](kernel/README.md) and [Ring 0 rules](Doc/Rule-RING0.md) | Assembly contracts, writes, memory ownership and byte limits |
| [Manifest](kernel/manifest.json) and [resources](Reports/resources.json) | Module hashes, instruction sets, negative tests and source sizes |
| [Tools](tools/README.md) and [dependency map](Reports/toolchain.json) | Build inputs, verification order and evidence files |
| [AMD profile](Doc/CPU/AMD-MP.md) and [USB B](Doc/Metal/USB-B.md) | CPU topology, PCI groups and device table costs |

## From the board to the desktop

![Home workspace rendered in Ring 3 and captured from QEMU](Reports/desktop-qemu.png)

Run `python -B -m tools display_bench --show` to watch **BMO-X2_R** start
in QEMU. Limine skips its menu. Rust draws a neon skyline, wakes the monitor
and reveals the desktop through a widening diamond. [Watch the animated
preview](Reports/desktop-intro.png) rendered by the same Rust on the host.

The [guest renderer](Doc/Ring3/ESCRITORIO-QEMU.md) uses one virtual CPU.
A single 4 KiB page carries 475 blocks in 950 turns. Rust then reuses
the private frame for 64 presentations. NASM enforces ownership, copies
the pixels and sleeps between frames. The last view stays on screen.
[Five final captures](Reports/desktop-qemu.json) matched the host references
pixel for pixel. This animation profile is separate from the interactive USB desktop.

| Guest budget | Measurement |
|---|---|
| Ring 0 | 2,171 B of NASM, all critical, and 52 KiB of data |
| Ring 3 | 1,900 KiB including 469 frame pages, one transfer page, one stack page and four code and constant pages |
| Rust | 10,517 B of code, 616 B of constants and 848 B of stack depth |
| Test run | 71.2034 CPU seconds across 20 QEMU boots including firmware. FPS, watts and temperature are unmeasured. |

### Earlier tests

The [Rust desktop prototype](Doc/Ring3/ESCRITORIO.md) renders three
horizontal workspaces in host memory. The bar stays in place as the
workspace scrolls. Cancelling a draft preserves the previous frame. The USB
diagnostic still displays only the test panel.

In a [separate QEMU experiment](Reports/desktop-tile.json), two Rust services
transfer a 16 by 16 sample of the monitor icon. One cancels halfway through.
The next session rejects both stale handles per service and completes all
256 pixels. This checks IPC and recovery without display access.

The [page loan test](Doc/Ring3/SUPERFICIE.md) transfers a 32 by 32 icon in
two IPC exchanges. The writer gives up its mapping before the reader gets
read-only access. QEMU caught late writes and refused to recycle the page
when a CPU failed to acknowledge invalidation. The [host compositor](ring3/desktop/render/region.rs)
also reproduced five complete 800 by 600 frames one block at a time.
All 2.4 million visible pixels matched the original frames.

| Scope | Memory and work measured |
|---|---|
| QEMU scalar test kernel | 5,613 B of NASM, including 3,939 critical bytes. 92 KiB of data. No additional pages. |
| Scalar test endpoints | 788 B shared code in one page and two private stack pages. 12 KiB mapped in total. Each endpoint made 771 calls in the second session. |
| Host compositor | 1,920,000 B per 800 by 600 frame. A private draft doubles the pixel storage to 3,840,000 B before padding. |
| QEMU scalar test | 38.3594 CPU seconds over six boots including firmware. Guest power, temperature and frame rate are unmeasured. |

The [page loan experiment](Reports/desktop-surface.json) used 5,965 B of
NASM including 3,970 critical bytes and the same 92 KiB of kernel data.
Ring 3 used 16 KiB, including a 4 KiB drawing page. The second session took
13 calls from the writer and 11 from the reader. The QEMU process used
107.7811 CPU seconds over all 16 boots including firmware. These timings
do not measure rendering speed. See the [service map](ring3/README.md)
and [test output cleanup](tools/README.md#limpieza-de-ejecuciones).

### Next steps

1. Build on the Ring 3 recovery demo: show which app stopped and make
   reopening it an explicit desktop action. Keep the existing ABI.
2. Confirm a device-backed page flip before promising atomic frames.
3. Bring the physical recovery rule into the integrated Ryzen profile
   and test it separately from the QEMU desktop.

Physical keyboard and mouse input additionally need PCI isolation, protected
DMA and interrupt delivery. The [freeze report](Reports/closure.json) lists
six open checks for the integrated image. The desktop prototype cannot
satisfy those checks.

| Ring 3 project | Intended role |
|---|---|
| [HOST](Doc/Ring3/HOST.md) | Extend the existing Rust build tool to package native Rust, C and C++ applications with explicit compiler, ABI and dependency contracts. |
| [PROTON-X and CASA](Doc/Ring3/PROTON-X-CASA.md) | Load supported Win64 binaries and implement selected application APIs through permitted services. |
| [VERRANO](Doc/Ring3/VERRANO.md) | Develop the native graphics API, BMO Shader Format (`.BSF`) and GPU service. Keep games and Steam in user space. |

VERRANO and PROTON-X are later work, after the Ring 0 contracts mature.
An AMD GPU driver will depend on evidence from the actual board. The
current work is the Ring 3 desktop in QEMU and a separate, staged path
to the integrated Ryzen image.

## License

The original BMO-X2_R source is licensed under the [Apache License 2.0](../../LICENSE)
unless a file states different terms. See [NOTICE](../../NOTICE) for authorship.

The C and header files marked `GPL-2.0-or-later` in `tools/doom/` keep
their [GPL terms](tools/doom/COPYING). [DoomGeneric](https://github.com/ozkl/doomgeneric),
[Freedoom](https://github.com/freedoom/freedoom) and
[Limine](https://github.com/Limine-Bootloader/Limine) are separate
third-party projects and keep their own licenses. The root license does
not change the terms of external code, content, or dependencies.
