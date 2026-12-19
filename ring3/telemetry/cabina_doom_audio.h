/* Recibo privado del invitado Q35, no ABI publico. */
#ifndef BMO_CABINA_DOOM_AUDIO_H
#define BMO_CABINA_DOOM_AUDIO_H
#include <stdint.h>
enum { CABINA_REQUEST=1,CABINA_VOICE=2,CABINA_PCM=3,CABINA_FIN=4,
       CABINA_REJECT=5,CABINA_STOP=6 };
enum { CABINA_AUDIO_X=128,CABINA_AUDIO_END=576,CABINA_AUDIO_Y=550,CABINA_AUDIO_BOTTOM=594 };
struct bmo_audio_event { uint64_t id,order,state,first_block,last_block; };
extern volatile struct bmo_audio_event bmo_audio_events[2];
extern uint64_t bmo_audio_event_revision;
void bmo_cabina_audio_paint(unsigned y,volatile uint32_t *line);
#endif
