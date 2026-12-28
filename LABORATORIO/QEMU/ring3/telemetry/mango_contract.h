/* BMO: contrato de recibo de cuadro, sin syscalls, MMIO ni punteros externos. */
#ifndef BMO_MANGO_CONTRACT_H
#define BMO_MANGO_CONTRACT_H
#include <stdint.h>
enum { BMO_MANGO_WINDOW=120, BMO_CLOCK_HPET10NS=1 };
struct bmo_mango_receipt {
    uint64_t clock_ticks;
    uint32_t generation,sequence,clock_kind;
};
struct bmo_mango_window {
    uint64_t last_ticks,prior_ticks,sum_us;
    uint32_t generation,sequence,last_us,samples,cursor;
    uint32_t intervals[BMO_MANGO_WINDOW];
};
struct bmo_mango_view {
    uint32_t samples,fps10,last_us,p95_us,p99_us;
};
int bmo_mango_accept(struct bmo_mango_window *,struct bmo_mango_receipt);
struct bmo_mango_view bmo_mango_read(const struct bmo_mango_window *);
void bmo_mango_paint(unsigned,volatile uint32_t *,struct bmo_mango_view);
#endif
