/* Adaptador privado C de Doom, no es ABI de IPC. */
#ifndef BMO_MIXER_FFI_H
#define BMO_MIXER_FFI_H
#include "pcm.h"

struct bmo_rust_voice { uint32_t offset,count,cursor,phase,rate,left,right,target_left,target_right,track; };
struct bmo_track_state { uint32_t gain,target,peak; };
struct bmo_rust_mixer {
    struct bmo_rust_voice voices[BMO_AUDIO_VOICES];
    uint32_t clipped;
    struct bmo_track_state tracks[2];
    uint32_t master_percent,limiter_enabled,limiter_gain,limited_frames;
};
_Static_assert(sizeof(struct bmo_rust_mixer)==684,"contrato Rust de mezcla");
void bmo_mix_open(struct bmo_rust_mixer *,unsigned,unsigned);
void bmo_mix_route(struct bmo_rust_mixer *,unsigned,unsigned);
void bmo_mix_track_gain(struct bmo_rust_mixer *,unsigned,unsigned);
uint64_t bmo_mix_peaks(const struct bmo_rust_mixer *);
int bmo_mix_play(struct bmo_rust_mixer *,unsigned,const uint8_t *,size_t,size_t,size_t,unsigned,unsigned);
void bmo_mix_stop(struct bmo_rust_mixer *,unsigned);
void bmo_mix_gain(struct bmo_rust_mixer *,unsigned,unsigned,unsigned);
void bmo_mix_render(struct bmo_rust_mixer *,const uint8_t *,size_t,int16_t *,size_t);
#endif
