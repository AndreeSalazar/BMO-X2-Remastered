#include "../../ring3/desktop/surface/surface_pair.h"
#include <assert.h>

int main(void)
{
    struct bmo_surface_pair s;
    struct bmo_surface_ticket a,b,c;
    bmo_surface_init(&s);
    assert(s.front==BMO_NO_SLOT);
    assert(bmo_surface_begin(&s,&a) && a.slot==0);
    assert(!bmo_surface_begin(&s,&b));
    assert(!bmo_surface_presented(&s,a));
    assert(bmo_surface_submit(&s,a) && !bmo_surface_submit(&s,a));
    assert(!bmo_surface_begin(&s,&b) && s.front==BMO_NO_SLOT);
    assert(bmo_surface_presented(&s,a) && s.front==0);
    assert(bmo_surface_begin(&s,&b) && b.slot==1);
    assert(bmo_surface_submit(&s,b) && s.front==0);
    assert(!bmo_surface_presented(&s,a));
    assert(bmo_surface_cancel(&s,b) && s.front==0);
    assert(!bmo_surface_presented(&s,b));
    assert(bmo_surface_begin(&s,&c) && c.slot==1 && c.sequence>b.sequence);
    assert(bmo_surface_submit(&s,c));
    assert(bmo_surface_revoke(&s) && s.front==BMO_NO_SLOT);
    assert(bmo_surface_begin(&s,&b) && b.generation!=c.generation && b.slot==0);
    assert(bmo_surface_submit(&s,b) && !bmo_surface_presented(&s,c));
    assert(bmo_surface_presented(&s,b));
    assert(bmo_surface_begin(&s,&c) && c.slot==1);
    assert(bmo_surface_submit(&s,c) && bmo_surface_presented(&s,c) && s.front==1);
    assert(bmo_surface_begin(&s,&a) && a.slot==0); /* el recibo libero la anterior */
    assert(bmo_surface_cancel(&s,a));
    assert(bmo_panel_intersects(128) && bmo_panel_intersects(173));
    assert(!bmo_panel_intersects(127) && !bmo_panel_intersects(174));
    volatile uint32_t row[800]={0};
    bmo_panel_paint(row,128,1);
    assert(row[585]==0 && row[586]==0x93d7bf && row[697]==0x93d7bf && row[698]==0);
    return 0;
}
