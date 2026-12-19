/* BMO PCM: servicio local de Ring 3, sin autoridad de dispositivo. */
#ifndef BMO_PCM_H
#define BMO_PCM_H
#include <stddef.h>
#include <stdint.h>

#ifndef BMO_AUDIO_FRAMES
#define BMO_AUDIO_FRAMES 240
#endif
enum { BMO_AUDIO_RATE=48000, BMO_AUDIO_SAMPLES=2*BMO_AUDIO_FRAMES,
       BMO_AUDIO_BLOCKS=4, BMO_AUDIO_VOICES=16 };
struct bmo_pcm_ticket { uint32_t generation,sequence; };
struct bmo_pcm_pipe {
    uint32_t generation,write_seq,read_seq,leased,reading,starved;
    int16_t pcm[BMO_AUDIO_BLOCKS][BMO_AUDIO_SAMPLES];
};
int bmo_pcm_open(struct bmo_pcm_pipe *,uint32_t);
int16_t *bmo_pcm_begin(struct bmo_pcm_pipe *,struct bmo_pcm_ticket *);
int bmo_pcm_publish(struct bmo_pcm_pipe *,struct bmo_pcm_ticket);
int bmo_pcm_cancel(struct bmo_pcm_pipe *,struct bmo_pcm_ticket);
const int16_t *bmo_pcm_consume(struct bmo_pcm_pipe *,struct bmo_pcm_ticket *);
int bmo_pcm_release(struct bmo_pcm_pipe *,struct bmo_pcm_ticket);

struct bmo_voice {
    const uint8_t *pcm;
    uint32_t count,cursor,phase,rate,left,right;
};
struct bmo_audio_mixer {
    struct bmo_voice voices[BMO_AUDIO_VOICES];
    uint32_t clipped;
};
int bmo_audio_play(struct bmo_audio_mixer *,unsigned,const uint8_t *,size_t,
                   size_t,size_t,unsigned,unsigned);
void bmo_audio_gain(struct bmo_audio_mixer *,unsigned,unsigned,unsigned);
void bmo_audio_stop(struct bmo_audio_mixer *,unsigned);
void bmo_audio_mix(struct bmo_audio_mixer *,int16_t *);
#endif
