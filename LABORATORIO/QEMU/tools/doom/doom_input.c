/* Cola de flancos acotada. El compositor decide el foco y consume atajos. */
#include "doom_input.h"

static unsigned key_for(unsigned hid)
{
    switch (hid) {
    case 0x1a: case 0x52: return 0xad; /* W / arriba */
    case 0x16: case 0x51: return 0xaf; /* S / abajo */
    case 0x50: return 0xac;
    case 0x4f: return 0xae;
    case 0x04: return 0xa0; /* A / lateral */
    case 0x07: return 0xa1; /* D / lateral */
    case 0x2c: case 0x08: return 0xa2; /* usar */
    case 0xe0: case 0xe4: return 0xa3;
    case 0xe1: case 0xe5: return 0xb6;
    case 0xe2: case 0xe6: return 0xb8;
    case 0x28: return 13;
    case 0x29: return 27;
    case 0x2b: return 9;
    default: return 0;
    }
}

static void queue(struct bmo_doom_input *in,unsigned word)
{
    in->queue[(in->head+in->count)%BMO_KEY_QUEUE]=(uint16_t)word;
    ++in->count;
}

void bmo_input_focus(struct bmo_doom_input *in,int focused)
{
    // La cola puede contener pulsaciones no entregadas. Solo las ya
    // vistas por el motor necesitan una liberacion.
    in->head=in->count=0;
    for (unsigned i=0;i<256;++i) {
        in->physical[i]=0;
        in->desired[i]=0;
        if (in->delivered[i])
            queue(in,i);
    }
    in->dx=in->dy=0;
    in->buttons=0;
    in->mouse_head=in->mouse_count=0;
    in->focused=focused!=0;
}

static int signed_byte(unsigned b)
{
    return (int)(b&127)-(int)(b&128);
}

static int limit(int v)
{
    return v>1024 ? 1024 : v< -1024 ? -1024 : v;
}

void bmo_input_word(struct bmo_doom_input *in,uint64_t word)
{
    if (!in->focused || word>0x3ffff)
        return;
    unsigned hid=(unsigned)word&255U;
    unsigned pressed=(unsigned)(word>>8)&1U;
    if (word>>9==0x80) {
        const unsigned key=key_for(hid);
        if (!key || in->physical[hid]==pressed)
            return;
        const unsigned before=in->desired[key];
        const unsigned after=pressed ? before+1 : before-1;
        if ((!before || !after) && in->count==BMO_KEY_QUEUE) {
            // Si perdemos el orden, descartar la cola y soltar lo entregado.
            bmo_input_focus(in,1);
            return;
        }
        in->physical[hid]=(uint8_t)pressed;
        in->desired[key]=(uint8_t)after;
        if (!before || !after)
            queue(in,key|(pressed<<8));
    } else if (word>>9==0x100 && hid<3) {
        unsigned bit=1U<<hid;
        unsigned next=pressed ? in->buttons|bit : in->buttons&~bit;
        if (next!=in->buttons) {
            if (in->mouse_count==BMO_MOUSE_QUEUE) {
                bmo_input_focus(in,1);
                return;
            }
            in->buttons=next;
            in->mouse_queue[(in->mouse_head+in->mouse_count)%BMO_MOUSE_QUEUE]=(uint8_t)next;
            ++in->mouse_count;
        }
    } else if (word>>16==3) {
        in->dx=limit(in->dx+signed_byte(hid));
        in->dy=limit(in->dy-signed_byte((unsigned)(word>>8)));
    }
}

uint32_t bmo_input_key(struct bmo_doom_input *in)
{
    if (!in->count) return 0;
    unsigned word=in->queue[in->head];
    in->head=(in->head+1)%BMO_KEY_QUEUE;
    --in->count;
    in->delivered[word&255]=(uint8_t)(word>>8);
    return word;
}

int bmo_input_mouse(struct bmo_doom_input *in,int *buttons,int *dx,int *dy)
{
    if (!buttons || !dx || !dy || (!in->mouse_count && !in->dx && !in->dy
                                  && in->buttons==in->delivered_buttons))
        return 0;
    unsigned state=in->buttons;
    if (in->mouse_count) {
        state=in->mouse_queue[in->mouse_head];
        in->mouse_head=(in->mouse_head+1)%BMO_MOUSE_QUEUE;
        --in->mouse_count;
    }
    *buttons=(int)state;
    *dx=in->dx;
    *dy=in->dy;
    in->delivered_buttons=state;
    in->dx=in->dy=0;
    return 1;
}
