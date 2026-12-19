#include "surface_pair.h"

enum { IDLE, WRITING, PENDING };

void bmo_surface_init(struct bmo_surface_pair *s)
{
    *s=(struct bmo_surface_pair){.generation=1,.front=BMO_NO_SLOT};
}

static int matches(const struct bmo_surface_pair *s, struct bmo_surface_ticket t)
{
    return t.slot<2 && t.generation==s->generation &&
           t.sequence==s->pending.sequence && t.slot==s->pending.slot;
}

int bmo_surface_begin(struct bmo_surface_pair *s,struct bmo_surface_ticket *t)
{
    if (s->phase!=IDLE || !s->generation || s->next_sequence==UINT32_MAX) return 0;
    s->pending=(struct bmo_surface_ticket){s->generation,++s->next_sequence,s->front==0?1:0};
    *t=s->pending;
    s->phase=WRITING;
    return 1;
}

int bmo_surface_submit(struct bmo_surface_pair *s,struct bmo_surface_ticket t)
{
    if (s->phase!=WRITING || !matches(s,t)) return 0;
    s->phase=PENDING;
    return 1;
}

int bmo_surface_presented(struct bmo_surface_pair *s,struct bmo_surface_ticket t)
{
    if (s->phase!=PENDING || !matches(s,t)) return 0;
    s->front=t.slot;
    s->phase=IDLE;
    return 1;
}

int bmo_surface_cancel(struct bmo_surface_pair *s,struct bmo_surface_ticket t)
{
    if (s->phase==IDLE || !matches(s,t)) return 0;
    s->phase=IDLE;
    return 1;
}

int bmo_surface_revoke(struct bmo_surface_pair *s)
{
    if (!s->generation || s->generation==UINT32_MAX) return 0;
    ++s->generation;
    s->next_sequence=0;
    s->front=BMO_NO_SLOT;
    s->phase=IDLE;
    return 1;
}

int bmo_panel_intersects(unsigned y)
{
    return y-BMO_PANEL_Y<BMO_PANEL_H;
}

void bmo_panel_paint(volatile uint32_t *line,unsigned y,unsigned position)
{
    if (!bmo_panel_intersects(y) || position>1) return;
    const unsigned left=position?586:664;
    const unsigned row=y-BMO_PANEL_Y;
    for (unsigned x=0;x<BMO_PANEL_W;++x) {
        uint32_t rgb=0x23323a;
        if (row<2 || row>=BMO_PANEL_H-2 || x<2 || x>=BMO_PANEL_W-2) rgb=0x93d7bf;
        else if (row<13) rgb=0x305a62;
        else if (row>=19 && row<24 && x>=8 && x<92) rgb=0x68bd86;
        else if (row>=31 && row<35 && x>=8 && x<70) rgb=0xd0b15d;
        line[left+x]=rgb;
    }
}
