/* Banco Q35: recibe exclusivamente el buzon del lector (sin MMIO).
 * El tiempo de Doom sigue simulado; WAIT acotado cede al driver USB. */
#include "doom_port.h"
#include "doom_input.h"

struct reply { int64_t status; uint64_t word; };
extern struct reply bmo_live_wait(uint64_t);
__asm__(".text\n"
        ".globl bmo_live_wait\n"
        "bmo_live_wait:\n"
        "push %r12\n"
        "mov %rsp,%r12\n"
        "mov $0x402ff8,%esp\n"
        "mov $1,%esi\n"
        "xor %edx,%edx\n"
        "xor %ecx,%ecx\n"
        "mov $0x400000,%eax\n"
        "call *%rax\n"
        "mov %r12,%rsp\n"
        "pop %r12\n"
        "ret\n");

static uint64_t now,rx=0x10005;
static struct bmo_doom_input input;
extern volatile uint32_t bmo_doom_boot_phase;
extern int bmo_doom_pose(int32_t *,int32_t *,uint32_t *);

volatile uint32_t bmo_doom_frames_after_create;
volatile uint32_t bmo_doom_frame_probe[BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT];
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

uint64_t bmo_doom_time_ms(void) { return now; }

void bmo_doom_wait_ms(uint32_t ms) { now+=ms; }

void bmo_doom_pump(void)
{
    const struct reply r=bmo_live_wait(rx);
    uint64_t word=r.word;
    if (r.status==0) {
        if (word==0x1013d && !input.focused) bmo_input_focus(&input,1);
        else if (word==0x10003 || word==0x20003 || word==0x101e3 || word==0x101e7)
            bmo_input_focus(&input,0);
        else if ((word>>16)!=1 || ((word&255)!=0x3d && (word&255)!=0xe3 && (word&255)!=0xe7))
            bmo_input_word(&input,word);
    } else if (r.status==-2 && rx==0x10005) {
        bmo_input_focus(&input,0);
        rx=0x20005;
    } else if (r.status!=-5 && r.status!=-6) {
        bmo_doom_retire(13);
    }
    bmo_doom_input_pose[3]=input.focused;
    if (r.status==0) bmo_doom_input_pose[4]=(uint32_t)word;
    bmo_doom_input_pose[5]++;
    bmo_doom_input_pose[6]=(uint32_t)r.status;
}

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

int bmo_doom_present(const uint32_t *pixels)
{
    if (!pixels) return 0;
    if (bmo_doom_boot_phase!=3) return 1;
    int32_t x,y;
    uint32_t angle;
    if (!bmo_doom_pose(&x,&y,&angle)) return 1;
    unsigned frame=++bmo_doom_frames_after_create;
    bmo_doom_input_pose[0]=(uint32_t)x;
    bmo_doom_input_pose[1]=(uint32_t)y;
    bmo_doom_input_pose[2]=angle;
    if (frame%16==0) {
        for (unsigned i=0;i<BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT;++i)
            bmo_doom_frame_probe[i]=pixels[i]&0x00ffffff;
        bmo_doom_frame_ready=frame;
    }
    return 1;
}
