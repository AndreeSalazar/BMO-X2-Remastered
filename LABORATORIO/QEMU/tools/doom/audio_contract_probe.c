#include "../../ring3/audio/pcm.h"
#include <assert.h>

int main(void)
{
    struct bmo_pcm_pipe pipe={0};
    struct bmo_pcm_ticket a,b,old;
    assert(bmo_pcm_open(&pipe,1));
    const int16_t *out=bmo_pcm_consume(&pipe,&b);
    assert(out && !b.generation && pipe.starved==1 && !bmo_pcm_release(&pipe,b));
    for (unsigned i=0;i<BMO_AUDIO_SAMPLES;++i) assert(out[i]==0);
    for (unsigned j=0;j<BMO_AUDIO_BLOCKS;++j) {
        int16_t *w=bmo_pcm_begin(&pipe,&a);
        assert(w && !bmo_pcm_begin(&pipe,&b));
        for (unsigned i=0;i<BMO_AUDIO_SAMPLES;++i) w[i]=(int16_t)(j+100);
        assert(!bmo_pcm_open(&pipe,2));
        assert(!bmo_pcm_publish(&pipe,(struct bmo_pcm_ticket){2,a.sequence}));
        assert(bmo_pcm_publish(&pipe,a));
    }
    assert(!bmo_pcm_begin(&pipe,&a));
    out=bmo_pcm_consume(&pipe,&b);
    assert(out && b.generation==1 && b.sequence==0 && out[BMO_AUDIO_SAMPLES-1]==100);
    assert(!bmo_pcm_consume(&pipe,&a) && !bmo_pcm_begin(&pipe,&a));
    assert(!bmo_pcm_open(&pipe,2) && bmo_pcm_release(&pipe,b));
    old=b;
    assert(bmo_pcm_open(&pipe,2) && !bmo_pcm_open(&pipe,2));
    assert(!bmo_pcm_release(&pipe,old));
    assert(bmo_pcm_begin(&pipe,&a) && !bmo_pcm_publish(&pipe,old));
    assert(bmo_pcm_cancel(&pipe,a) && !bmo_pcm_publish(&pipe,a));

    struct bmo_audio_mixer m={0};
    uint8_t dmx[96]={3,0,0x80,0xbb,80,0,0,0}; /* 48 kHz exactos. */
    for (unsigned j=8;j<sizeof(dmx);++j) dmx[j]=255;
    int16_t stereo[BMO_AUDIO_SAMPLES];
    assert(!bmo_audio_play(&m,0,dmx,sizeof(dmx),90,8,127,0));
    assert(!bmo_audio_play(&m,0,dmx,sizeof(dmx),0,87,127,0));
    assert(!bmo_audio_play(&m,16,dmx,sizeof(dmx),0,sizeof(dmx),127,0));
    assert(bmo_audio_play(&m,0,dmx,sizeof(dmx),0,sizeof(dmx),127,0));
    bmo_audio_mix(&m,stereo);
    assert(stereo[0]==32512 && stereo[1]==0 && stereo[94]==32512);
    if (BMO_AUDIO_FRAMES==48) bmo_audio_mix(&m,stereo);
    assert(stereo[BMO_AUDIO_FRAMES==48?0:96]==0);
    assert(!m.voices[0].pcm && m.clipped==0);
    assert(bmo_audio_play(&m,0,dmx,sizeof(dmx),0,sizeof(dmx),127,254));
    assert(bmo_audio_play(&m,1,dmx,sizeof(dmx),0,sizeof(dmx),127,254));
    bmo_audio_mix(&m,stereo);
    assert(stereo[0]==0 && stereo[1]==32767 && m.clipped==48);
    dmx[2]=0xe0; dmx[3]=0x2e; /* 12 kHz: cuatro cuadros por muestra. */
    dmx[24]=0; dmx[25]=255;
    assert(bmo_audio_play(&m,0,dmx,sizeof(dmx),0,sizeof(dmx),127,0));
    bmo_audio_mix(&m,stereo);
    assert(stereo[0]==-32768 && stereo[2]==-16448 && stereo[8]==32512);
    return 0;
}
