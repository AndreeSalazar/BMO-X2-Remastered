/* Port freestanding del calculo de FPS de MangoHud src/fps_metrics.h.
 * Fuente y licencia: third_party/mangohud. Sin C++ runtime ni pthread.
 * BMO aporta ventana acotada, recibos monotonicos y percentiles de ms. */
#include "mango_contract.h"

int bmo_mango_accept(struct bmo_mango_window *w,struct bmo_mango_receipt r)
{
    if (!r.clock_ticks || !r.generation || !r.sequence || r.clock_kind!=BMO_CLOCK_HPET10NS)
        return 0;
    if (r.generation<w->generation || (r.generation==w->generation &&
        (r.sequence<=w->sequence || r.clock_ticks<=w->last_ticks)))
        return 0;

    uint64_t previous=w->last_ticks;
    uint64_t elapsed_us=(r.clock_ticks-previous)/100;
    if (r.generation!=w->generation || r.sequence!=w->sequence+1 ||
        elapsed_us>UINT64_C(60000000)) {
        w->samples=0;
        w->cursor=0;
        w->sum_us=0;
        w->last_us=0;
        w->prior_ticks=0;
    } else {
        if (!elapsed_us) return 0;
        if (w->samples==BMO_MANGO_WINDOW) w->sum_us-=w->intervals[w->cursor];
        else ++w->samples;
        w->intervals[w->cursor]=(uint32_t)elapsed_us;
        w->cursor=(w->cursor+1)%BMO_MANGO_WINDOW;
        w->sum_us+=elapsed_us;
        w->last_us=(uint32_t)elapsed_us;
        w->prior_ticks=previous;
    }
    w->sequence=r.sequence;
    w->generation=r.generation;
    w->last_ticks=r.clock_ticks;
    return 1;
}

struct bmo_mango_view bmo_mango_read(const struct bmo_mango_window *w)
{
    struct bmo_mango_view v={w->samples,0,w->last_us,0,0};
    if (!w->samples || !w->sum_us) return v;
    /* Igual que AVG de MangoHud: inverso del tiempo medio, no promedio
       de los reciprocos. La salida BMO usa una cifra decimal. */
    v.fps10=(uint32_t)((UINT64_C(10000000)*w->samples)/w->sum_us);
    if (w->samples<20) return v;
    uint32_t ordered[BMO_MANGO_WINDOW];
    for (unsigned i=0;i<w->samples;++i) {
        unsigned j=i;
        const uint32_t current=w->intervals[i];
        while (j && ordered[j-1]>current) {
            ordered[j]=ordered[j-1];
            --j;
        }
        ordered[j]=current;
    }
    v.p95_us=ordered[(w->samples*95+99)/100-1];
    if (w->samples>=100) v.p99_us=ordered[(w->samples*99+99)/100-1];
    return v;
}
