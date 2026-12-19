/* Contrato local, sin autoridad externa. El compositor posee el estado. */
#ifndef BMO_SURFACE_PAIR_H
#define BMO_SURFACE_PAIR_H
#include <stdint.h>
enum { BMO_NO_SLOT=2, BMO_PANEL_W=112, BMO_PANEL_H=46, BMO_PANEL_Y=128 };
struct bmo_surface_ticket { uint32_t generation,sequence,slot; };
struct bmo_surface_pair {
    struct bmo_surface_ticket pending;
    uint32_t generation,next_sequence,front,phase;
};
void bmo_surface_init(struct bmo_surface_pair *);
int bmo_surface_begin(struct bmo_surface_pair *,struct bmo_surface_ticket *);
int bmo_surface_submit(struct bmo_surface_pair *,struct bmo_surface_ticket);
int bmo_surface_presented(struct bmo_surface_pair *,struct bmo_surface_ticket);
int bmo_surface_cancel(struct bmo_surface_pair *,struct bmo_surface_ticket);
int bmo_surface_revoke(struct bmo_surface_pair *);
int bmo_panel_intersects(unsigned);
void bmo_panel_paint(volatile uint32_t *,unsigned,unsigned);
#endif
