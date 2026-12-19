/* Controles del contrato de MangoHud en el anfitrion. */
#include "../../ring3/telemetry/mango_contract.h"
#include <assert.h>
#include <stddef.h>

static int send(struct bmo_mango_window *w,uint32_t gen,uint32_t seq,uint64_t ticks)
{
    return bmo_mango_accept(w,(struct bmo_mango_receipt){ticks,gen,seq,BMO_CLOCK_HPET10NS});
}

int main(void)
{
    struct bmo_mango_window w={0};
    assert(!bmo_mango_read(&w).samples);
    assert(!bmo_mango_accept(&w,(struct bmo_mango_receipt){200,1,1,2}));
    assert(!send(&w,1,1,0) && !send(&w,0,1,100));
    uint64_t now=1000;
    assert(send(&w,2,1,now));
    assert(!bmo_mango_read(&w).fps10);
    for (unsigned i=1;i<=100;++i) {
        now+=i<=95?1000000:i<=99?2000000:5000000;
        assert(send(&w,2,i+1,now));
        if (i==19) assert(!bmo_mango_read(&w).p95_us);
        if (i==99) assert(!bmo_mango_read(&w).p99_us);
    }
    struct bmo_mango_view v=bmo_mango_read(&w);
    assert(v.samples==100 && v.fps10==925 && v.last_us==50000);
    assert(v.p95_us==10000 && v.p99_us==20000);
    assert(!send(&w,1,102,now+1000)); /* generacion anterior */
    assert(!send(&w,2,101,now+1000)); /* duplicado */
    assert(!send(&w,2,102,now-1));   /* el tiempo no retrocede */
    assert(!send(&w,2,102,now+99));  /* menos de un microsegundo */
    assert(w.samples==100 && w.last_ticks==now);
    assert(send(&w,2,103,now+100)); /* salto: nuevo ancla, sin inventar intervalos */
    assert(!bmo_mango_read(&w).samples);
    now+=100;
    for (unsigned i=0;i<145;++i) {
        now+=1000000;
        assert(send(&w,2,104+i,now));
    }
    v=bmo_mango_read(&w);
    assert(v.samples==120 && v.fps10==1000 && v.p95_us==10000 && v.p99_us==10000);
    assert(send(&w,3,1,now+100));
    assert(!bmo_mango_read(&w).samples);

    volatile uint32_t line[801];
    for (size_t i=0;i<801;++i) line[i]=0xabcdef;
    bmo_mango_paint(42,line,v);
    assert(line[0]==0xabcdef);
    bmo_mango_paint(4,line,v);
    assert(line[0]==0x10181f && line[10]==0xf0f3f5);
    for (size_t i=576;i<801;++i) assert(line[i]==0xabcdef);
    return 0;
}
