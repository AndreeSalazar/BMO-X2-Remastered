/* Banco Q35: recibe exclusivamente el buzon del lector (sin MMIO).
 * WAIT acotado cede al driver; el perfil reloj usa HPET del supervisor. */
#include "doom_port.h"
#include "doom_input.h"
#ifdef BMO_DOOM_AUDIO
#include "../../ring3/telemetry/cabina_doom_audio.h"
#endif
#ifdef BMO_DOOM_COMPOSITOR
#include "../../ring3/desktop/surface/surface_pair.h"
#endif
#ifdef BMO_DOOM_HUD
#include "../../ring3/telemetry/mango_contract.h"
#endif

struct reply { int64_t status; uint64_t word; };
extern struct reply bmo_live_call(uint64_t,uint64_t,uint64_t,uint64_t);
__asm__(".text\n"
        ".globl bmo_live_call\n"
        "bmo_live_call:\n"
        "push %r12\n"
        "mov %rsp,%r12\n"
        "mov $0x402ff8,%esp\n"
        "mov $0x400000,%eax\n"
        "call *%rax\n"
        "mov %r12,%rsp\n"
        "pop %r12\n"
        "ret\n");

static uint64_t rx=0x10005;
#ifdef BMO_DOOM_CLOCK
static uint64_t origin,last_ticks,game_paused_ticks;
volatile uint64_t bmo_doom_clock_witness[8];
extern uint32_t bmo_doom_game_tic(void);
#ifdef BMO_DOOM_AUDIO
extern void bmo_doom_audio_service(uint64_t);
extern void bmo_doom_audio_toggle(unsigned);
#ifdef BMO_DOOM_AC97
extern volatile uint64_t bmo_audio_witness[18];
extern volatile uint32_t bmo_doom_frames_after_create;
volatile uint64_t bmo_doom_ac97[5];
static void ac97_step(void)
{
    if (bmo_audio_witness[1]!=84 || bmo_doom_ac97[0]>=2) return;
    if (!bmo_doom_ac97[0]) {
        struct reply old=bmo_live_call(0x2000a,1,0,1);
        struct reply bad=bmo_live_call(0x1000a,1,1,1);
        bmo_doom_ac97[3]=(old.status==-2 && bad.status==-3);
        struct reply arm=bmo_live_call(0x1000a,1,0,1);
        bmo_doom_ac97[1]=bmo_doom_frames_after_create;
        bmo_doom_ac97[0]=arm.status==0?1:3;
    } else {
        struct reply done=bmo_live_call(0x1000a,0,0,0);
        if (done.status==-4) return;
        bmo_doom_ac97[2]=bmo_doom_frames_after_create;
        bmo_doom_ac97[4]=(bmo_live_call(0x1000a,1,0,1).status==-2);
        bmo_doom_ac97[0]=done.status==0?2:3;
    }
}
#endif
#ifdef BMO_DOOM_AC97_QUEUE
#include "doom_ac97_queue.h"
#endif
#ifdef BMO_DOOM_AUDIO_PAUSE
extern volatile uint64_t bmo_audio_witness[18];
volatile uint64_t bmo_audio_pause_witness[10];
#ifdef BMO_DOOM_AUDIO_STALL
volatile uint64_t bmo_audio_stall_stacks[2];
extern void bmo_doom_stall_enter(void);
#endif
#endif
#endif
#else
static uint64_t now;
#endif
static struct bmo_doom_input input;
extern volatile uint32_t bmo_doom_boot_phase;
extern int bmo_doom_pose(int32_t *,int32_t *,uint32_t *);

volatile uint32_t bmo_doom_frames_after_create;
enum { GAME_PIXELS=BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT };
#ifdef BMO_DOOM_COMPOSITOR
uint32_t bmo_doom_frame_probe[2*GAME_PIXELS];
volatile uint64_t bmo_compositor_witness[12];
static struct bmo_surface_pair game_surface;
static unsigned panel_position,surface_hidden,compositor_key;
#else
volatile uint32_t bmo_doom_frame_probe[GAME_PIXELS];
#endif
volatile uint32_t bmo_doom_frame_ready;
volatile int bmo_doom_exit_probe;
volatile uint32_t bmo_doom_input_events[2];
volatile uint32_t bmo_doom_input_pose[15];

_Noreturn void bmo_doom_retire(int status)
{
    bmo_doom_exit_probe=status;
    __asm__ volatile("ud2" ::: "memory");
    __builtin_unreachable();
}

#ifdef BMO_DOOM_AUTOFOCUS
static unsigned first_usb_session,autofocus_pending=1;
static void maybe_focus(void)
{
    if (autofocus_pending && first_usb_session && bmo_doom_frames_after_create) {
        autofocus_pending=0;
        bmo_input_focus(&input,1);
        bmo_doom_input_pose[3]=1;
    }
}
#endif

static void pump(unsigned wait)
{
    const struct reply r=bmo_live_call(rx,wait,0,0);
    uint64_t word=r.word;
    if (r.status==0) {
#ifdef BMO_DOOM_AUTOFOCUS
        if (word==0x10003 && autofocus_pending && !first_usb_session) {
            first_usb_session=1;
            maybe_focus();
        } else
#endif
#ifdef BMO_DOOM_COMPOSITOR
        if ((word>>9)==0x80 && (word&255)>=0x3f && (word&255)<=0x41) {
            if (word&256) compositor_key=(unsigned)(word&255);
        } else if (surface_hidden) {
            /* La superficie retirada no recibe teclado ni raton. */
        } else
#endif
        if (word==0x1013d && !input.focused) bmo_input_focus(&input,1);
        else if (word==0x10003 || word==0x20003 || word==0x101e3 || word==0x101e7 || word==0x1013e) {
#ifdef BMO_DOOM_AUTOFOCUS
            autofocus_pending=0;
#endif
            bmo_input_focus(&input,0);
        }
#ifdef BMO_DOOM_AUDIO
        else if ((word>>9)==0x80 && ((word&255)==0x42 || (word&255)==0x43)) {
            if (input.focused && (word&256)) bmo_doom_audio_toggle((unsigned)(word&255)-0x42);
        }
#endif
        else if ((word>>16)!=1 || ((word&255)!=0x3d && (word&255)!=0xe3 && (word&255)!=0xe7))
            bmo_input_word(&input,word);
    } else if (r.status==-2 && rx==0x10005) {
        bmo_input_focus(&input,0);
        rx=0x20005;
    } else if (r.status!=-5 && r.status!=-6 && (wait || r.status!=-4)) {
        bmo_doom_retire(13);
    }
    bmo_doom_input_pose[3]=input.focused;
    if (r.status==0) {
        bmo_doom_input_pose[4]=(uint32_t)word;
#ifdef BMO_DOOM_CLOCK
        ++bmo_doom_clock_witness[4];
#endif
    }
    bmo_doom_input_pose[5]++;
    bmo_doom_input_pose[6]=(uint32_t)r.status;
}

#ifdef BMO_DOOM_CLOCK
enum { HPET_TICKS_PER_MS=100000 };
static uint64_t clock_ticks(void)
{
    struct reply r=bmo_live_call(rx,2,0,0);
    if (r.status==-2 && rx==0x10005) {
        bmo_input_focus(&input,0);
        rx=0x20005;
        r=bmo_live_call(rx,2,0,0);
    }
    if (r.status || !r.word || r.word<last_ticks) bmo_doom_retire(16);
    if (!origin) origin=r.word;
    return last_ticks=r.word;
}

#ifdef BMO_DOOM_AUDIO
uint64_t bmo_doom_audio_stamp(void) { return clock_ticks(); }

#ifdef BMO_DOOM_AUDIO_PAUSE
static void paused_audio(uint64_t start)
{
    uint64_t tick=clock_ticks();
    do {
        bmo_doom_audio_service(tick);
        pump(1);
        tick=clock_ticks();
    } while (tick-start<500*HPET_TICKS_PER_MS);
    game_paused_ticks+=tick-start;
    bmo_audio_pause_witness[2]=tick;
    bmo_audio_pause_witness[4]=bmo_doom_game_tic();
    bmo_audio_pause_witness[6]=bmo_doom_frames_after_create;
    bmo_audio_pause_witness[8]=bmo_audio_witness[1];
    bmo_audio_pause_witness[9]=game_paused_ticks;
}
#ifdef BMO_DOOM_AUDIO_STALL
void bmo_doom_stall_worker(uint64_t old_stack,uint64_t new_stack)
{
    if (bmo_audio_pause_witness[0]!=1 || new_stack>=old_stack) bmo_doom_retire(23);
    bmo_audio_stall_stacks[0]=old_stack;
    bmo_audio_stall_stacks[1]=new_stack;
    paused_audio(bmo_audio_pause_witness[1]);
}
#endif
#endif

static void service_audio(uint64_t now)
{
#ifdef BMO_DOOM_AUDIO_PAUSE
    if (bmo_audio_witness[0] && !bmo_audio_pause_witness[0]) {
        // El motor conserva su pila y no ejecuta tics ni publica video.
        // Este bucle usa solo HPET y la espera del lector, no el reloj de Doom.
        bmo_audio_pause_witness[0]=1;
        bmo_audio_pause_witness[1]=now;
        bmo_audio_pause_witness[3]=bmo_doom_game_tic();
        bmo_audio_pause_witness[5]=bmo_doom_frames_after_create;
        bmo_audio_pause_witness[7]=bmo_audio_witness[1];
#ifdef BMO_DOOM_AUDIO_STALL
        bmo_doom_stall_enter();
#else
        paused_audio(now);
#endif
        bmo_audio_pause_witness[0]=2;
        return;
    }
#endif
    bmo_doom_audio_service(now);
#ifdef BMO_DOOM_AC97
    ac97_step();
#endif
#ifdef BMO_DOOM_AC97_QUEUE
#ifdef BMO_DOOM_AC97_RECOVER
    ac97_retry_step(now);
#else
    ac97_queue_step();
#endif
#endif
}
#endif

uint64_t bmo_doom_time_ms(void)
{
    uint64_t ticks=clock_ticks();
    return (ticks-origin-game_paused_ticks)/HPET_TICKS_PER_MS;
}

void bmo_doom_wait_ms(uint32_t ms)
{
    if (!ms) return;
    uint64_t started=clock_ticks()-game_paused_ticks;
    const uint64_t duration=(uint64_t)ms*HPET_TICKS_PER_MS;
    do {
        pump(1);
#ifdef BMO_DOOM_AUDIO
        service_audio(clock_ticks());
#endif
    } while (clock_ticks()-game_paused_ticks-started<duration);
    ++bmo_doom_clock_witness[5];
}

void bmo_doom_clock_probe(void)
{
    const struct reply stale=bmo_live_call(rx^0x30000,2,0,0);
    const struct reply payload=bmo_live_call(rx,2,1,0);
    if (stale.status!=-2 || stale.word || payload.status!=-3 || payload.word) bmo_doom_retire(17);
    bmo_doom_clock_witness[0]=clock_ticks();
    bmo_doom_wait_ms(40);
    bmo_doom_clock_witness[1]=clock_ticks();
    bmo_doom_clock_witness[6]=bmo_doom_frames_after_create;
}

void bmo_doom_pump(void)
{
    pump(0);
#ifdef BMO_DOOM_AUDIO
    service_audio(clock_ticks());
#endif
}
#else
uint64_t bmo_doom_time_ms(void) { return now; }
void bmo_doom_wait_ms(uint32_t ms) { now+=ms; }
void bmo_doom_pump(void) { pump(1); }
#endif

uint32_t bmo_doom_take_key(void)
{
    uint32_t word=bmo_input_key(&input);
    if (word) ++bmo_doom_input_events[0];
    return word;
}

int bmo_doom_take_mouse(int *buttons,int *dx,int *dy)
{
    int received=bmo_input_mouse(&input,buttons,dx,dy);
    if (received) ++bmo_doom_input_events[1];
    return received;
}

#ifdef BMO_DOOM_HUD
static struct bmo_mango_window hud_window;
static struct bmo_mango_view hud_view;
volatile uint64_t bmo_mango_witness[10];

static void hud_receipt(unsigned frame,uint64_t timestamp)
{
    struct bmo_mango_receipt r={timestamp,(uint32_t)(rx>>16),frame,BMO_CLOCK_HPET10NS};
    if (!bmo_mango_accept(&hud_window,r)) {
        ++bmo_mango_witness[9];
        return;
    }
    if ((frame&7)==0 || hud_view.samples<20) hud_view=bmo_mango_read(&hud_window);
    bmo_mango_witness[0]=timestamp;
    bmo_mango_witness[1]=hud_window.prior_ticks;
    bmo_mango_witness[2]=hud_window.last_us;
    bmo_mango_witness[3]=hud_window.samples;
    bmo_mango_witness[4]=hud_window.sum_us;
    bmo_mango_witness[5]=hud_view.fps10;
    bmo_mango_witness[6]=hud_view.p95_us;
    bmo_mango_witness[7]=hud_view.p99_us;
    bmo_mango_witness[8]=frame;
}
#endif

#ifdef BMO_DOOM_AUTOFOCUS
static void focus_badge(unsigned y,volatile uint32_t *line)
{
    if (y<556 || y>=580) return;
    const uint32_t background=input.focused?0x19543a:0x782b28;
    for (unsigned x=0;x<118;++x) line[x]=background;
    if (y<563 || y>=573) return;
    static const uint8_t glyph[9][5]={
        {7,2,2,2,7}, {5,7,7,7,5}, {6,5,6,4,4}, {5,5,5,5,7},
        {7,2,2,2,2}, {7,5,5,5,7}, {5,5,7,5,5}, {7,4,6,4,4}, {0,0,0,0,0}
    };
    static const uint8_t active[]={0,1,2,3,4,8,5,1};
    static const uint8_t released[]={0,1,2,3,4,8,5,7,7};
    const uint8_t *text=input.focused?active:released;
    const unsigned count=input.focused?sizeof(active):sizeof(released);
    for (unsigned i=0;i<count;++i) {
        const uint8_t bits=glyph[text[i]][(y-563)/2];
        for (unsigned b=0;b<3;++b)
            if (bits&(4U>>b)) {
                unsigned x=10+8*i+2*b;
                line[x]=line[x+1]=0xffffff;
            }
    }
}
#endif

#ifdef BMO_DOOM_VIDEO
volatile uint64_t bmo_scanout_witness[4]; /* cuadros, filas totales, ultima cuenta, cuadros completos */
#ifndef BMO_DOOM_FULL_ROWS
static uint64_t cached_rx;
#ifdef BMO_DOOM_AUDIO
static uint64_t cached_audio_revision;
#endif
#ifdef BMO_DOOM_AUTOFOCUS
static unsigned cached_focus;
#endif

static int row_changed(const uint32_t *current,const volatile uint32_t *previous)
{
    for (unsigned x=0;x<BMO_DOOM_WIDTH;++x)
        if ((current[x]&0x00ffffff)!=previous[x]) return 1;
    return 0;
}
#endif

static uint64_t scanout(const uint32_t *pixels,unsigned frame
#ifdef BMO_DOOM_COMPOSITOR
                        ,const uint32_t *previous,unsigned old_panel
#endif
)
{
    static unsigned checked;
    if (!checked) {
        if (bmo_live_call((rx+4)^0x30000,8,0,1).status!=-2
            || bmo_live_call(rx+4,8,600,1).status!=-3
            || bmo_live_call(rx+4,8,0,0).status!=-3)
            bmo_doom_retire(14);
        checked=1;
    }
    volatile uint32_t *const line=(volatile uint32_t *)UINT64_C(0x402040);
    unsigned submitted=0;
    uint64_t timestamp=0;
#ifndef BMO_DOOM_FULL_ROWS
    int full=cached_rx!=rx;
#ifdef BMO_DOOM_COMPOSITOR
    uint8_t damage[BMO_DOOM_HEIGHT];
    if (!full) {
        unsigned changed=0;
        for (unsigned y=0;y<BMO_DOOM_HEIGHT;++y) {
            const unsigned at=y*BMO_DOOM_WIDTH;
            const int dirty=pixels!=previous &&
                (!pixels || !previous || row_changed(pixels+at,previous+at));
            damage[y]=(uint8_t)dirty;
            changed+=(unsigned)dirty;
        }
        full=changed>=300 && pixels && previous;
    }
#else
    unsigned prior_source=BMO_DOOM_HEIGHT;
    int dirty=1;
#endif
#endif
    for (unsigned y=0;y<600;++y) {
#ifndef BMO_DOOM_FULL_ROWS
        if (!full && y!=599) {
            if (y>=50 && y<550) {
                const unsigned source=(y-50)*4/5;
#ifdef BMO_DOOM_COMPOSITOR
                if (!damage[source] && !(panel_position!=old_panel && bmo_panel_intersects(y)))
                    continue;
#else
                if (source!=prior_source) {
                    const unsigned at=source*BMO_DOOM_WIDTH;
                    dirty=row_changed(pixels+at,bmo_doom_frame_probe+at);
                    prior_source=source;
                }
                if (!dirty) continue;
#endif
            }
#ifdef BMO_DOOM_HUD
            else if (y<42) { /* El HUD tiene su propia cadencia. */ }
#endif
#ifdef BMO_DOOM_AUTOFOCUS
            else if (y>=556 && y<580 && cached_focus!=input.focused) { }
#endif
#ifdef BMO_DOOM_AUDIO
            else if (y>=CABINA_AUDIO_Y && y<CABINA_AUDIO_BOTTOM &&
                     cached_audio_revision!=bmo_audio_event_revision) { }
#endif
            else continue;
        }
#endif
        if (!pixels || y<50 || y>=550) {
            for (unsigned x=0;x<800;++x) line[x]=0;
        } else {
            const uint32_t *src=pixels+((y-50)*4/5)*BMO_DOOM_WIDTH;
            for (unsigned x=0;x<800;++x) line[x]=src[x*4/5]&0x00ffffff;
        }
#ifdef BMO_DOOM_HUD
        bmo_mango_paint(y,line,hud_view);
#endif
#ifdef BMO_DOOM_AUTOFOCUS
        focus_badge(y,line);
#endif
#ifdef BMO_DOOM_AUDIO
        bmo_cabina_audio_paint(y,line);
#endif
#ifdef BMO_DOOM_COMPOSITOR
        bmo_panel_paint(line,y,panel_position);
#ifdef BMO_DOOM_FULL_ROWS
        (void)previous;
        (void)old_panel;
#endif
#endif
        const struct reply r=bmo_live_call(rx+4,8,y,1);
        if (r.status) bmo_doom_retire(15);
        ++submitted;
#ifdef BMO_DOOM_HUD
        if (y==599 && r.word) timestamp=r.word;
        else if (y==599 || r.word) bmo_doom_retire(15);
#else
        if (r.word) bmo_doom_retire(15);
#endif
    }
#ifndef BMO_DOOM_FULL_ROWS
    cached_rx=rx;
#ifdef BMO_DOOM_AUDIO
    cached_audio_revision=bmo_audio_event_revision;
#endif
#ifdef BMO_DOOM_AUTOFOCUS
    cached_focus=input.focused;
#endif
#endif
    bmo_scanout_witness[0]=frame;
    bmo_scanout_witness[1]+=submitted;
    bmo_scanout_witness[2]=submitted;
    if (submitted==600) ++bmo_scanout_witness[3];
    return timestamp;
}
#endif

int bmo_doom_present(const uint32_t *pixels)
{
    if (!pixels) return 0;
    if (bmo_doom_boot_phase!=3) return 1;
    int32_t x,y;
    uint32_t angle;
    if (!bmo_doom_pose(&x,&y,&angle)) return 1;
    unsigned frame=++bmo_doom_frames_after_create;
#ifdef BMO_DOOM_AUTOFOCUS
    if (frame==1) maybe_focus();
#endif
    bmo_doom_input_pose[0]=(uint32_t)x;
    bmo_doom_input_pose[1]=(uint32_t)y;
    bmo_doom_input_pose[2]=angle;
#ifdef BMO_DOOM_CLOCK
    bmo_doom_clock_witness[2]=clock_ticks();
    bmo_doom_clock_witness[3]=bmo_doom_game_tic();
#endif
#ifdef BMO_DOOM_VIDEO
    bmo_doom_frame_ready=0;
#ifdef BMO_DOOM_COMPOSITOR
    if (frame==1) bmo_surface_init(&game_surface);
    const unsigned old_panel=panel_position;
    const unsigned command=compositor_key;
    compositor_key=0;
    const unsigned front_before=game_surface.front;
    const uint32_t *previous=game_surface.front<2
        ? bmo_doom_frame_probe+game_surface.front*GAME_PIXELS : 0;
    const uint32_t *candidate=previous;
    struct bmo_surface_ticket ticket={0};
    if (command==0x3f) {
        panel_position^=1; /* F6 mueve el panel sin tomar otro cuadro de Doom. */
    } else if (command==0x40 && !surface_hidden) {
        const struct bmo_surface_ticket old=game_surface.pending;
        if (!bmo_surface_revoke(&game_surface) || bmo_surface_presented(&game_surface,old))
            bmo_doom_retire(18);
        ++bmo_compositor_witness[6];
        candidate=0; /* F7 retira la superficie; el motor no se termina. */
        surface_hidden=1;
        bmo_input_focus(&input,0);
    } else {
        if (command==0x41 && surface_hidden) {
            surface_hidden=0; /* F8 vuelve a publicar. */
            bmo_input_focus(&input,1);
        }
        if (!surface_hidden) {
            if (!bmo_surface_begin(&game_surface,&ticket)) bmo_doom_retire(19);
            uint32_t *write=bmo_doom_frame_probe+ticket.slot*GAME_PIXELS;
            for (unsigned i=0;i<GAME_PIXELS;++i) write[i]=pixels[i]&0x00ffffff;
            if (!bmo_surface_submit(&game_surface,ticket)) bmo_doom_retire(20);
            candidate=write;
        }
    }
    uint64_t timestamp=scanout(candidate,frame,previous,old_panel);
    if (ticket.generation && !bmo_surface_presented(&game_surface,ticket)) bmo_doom_retire(21);
    bmo_compositor_witness[0]=game_surface.front;
    bmo_compositor_witness[1]=game_surface.generation;
    bmo_compositor_witness[2]=panel_position;
    bmo_compositor_witness[3]=surface_hidden;
    if (command>=0x3f && command<=0x41) {
        bmo_compositor_witness[4]=command;
        bmo_compositor_witness[5]=bmo_scanout_witness[2];
        bmo_compositor_witness[8]=frame;
        bmo_compositor_witness[9]=front_before;
        bmo_compositor_witness[10]=game_surface.front;
        bmo_compositor_witness[11]=ticket.generation!=0;
    }
    if (ticket.generation) bmo_compositor_witness[7]++;
#else
    uint64_t timestamp=scanout(pixels,frame);
    for (unsigned i=0;i<GAME_PIXELS;++i) bmo_doom_frame_probe[i]=pixels[i]&0x00ffffff;
#endif
#ifdef BMO_DOOM_HUD
    hud_receipt(frame,timestamp);
#else
    (void)timestamp;
#endif
    bmo_doom_frame_ready=frame;
#else
    if (frame%16==0) {
        for (unsigned i=0;i<GAME_PIXELS;++i) bmo_doom_frame_probe[i]=pixels[i]&0x00ffffff;
        bmo_doom_frame_ready=frame;
    }
#endif
    return 1;
}
