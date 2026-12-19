/* Adaptador de eventos ya autorizados por el gestor; no toca USB ni MMIO. */
#ifndef BMO_DOOM_INPUT_H
#define BMO_DOOM_INPUT_H
#include <stdint.h>

enum { BMO_KEY_QUEUE=64, BMO_MOUSE_QUEUE=16 };
struct bmo_doom_input {
    uint8_t physical[256], desired[256], delivered[256];
    uint16_t queue[BMO_KEY_QUEUE];
    unsigned head,count,focused;
    int dx,dy;
    unsigned buttons,delivered_buttons,mouse_head,mouse_count;
    uint8_t mouse_queue[BMO_MOUSE_QUEUE];
};

void bmo_input_focus(struct bmo_doom_input *in,int focused);
void bmo_input_word(struct bmo_doom_input *in,uint64_t word);
uint32_t bmo_input_key(struct bmo_doom_input *in);
int bmo_input_mouse(struct bmo_doom_input *in,int *buttons,int *dx,int *dy);

#endif
