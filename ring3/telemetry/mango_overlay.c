/* Render XRGB de BMO; paleta FPS de MangoHud.conf, sin Vulkan ni ImGui. */
#include "mango_contract.h"
#ifdef BMO_CABINA_AUDIO_OVERLAY
#include "cabina_doom_audio.h"
#endif
enum { HUD_WIDTH=576, HUD_HEIGHT=42, PIXEL=2 };
struct glyph { char c; uint8_t bits[5]; };
static const struct glyph glyphs[]={
    {'0',{7,5,5,5,7}},
    {'1',{2,6,2,2,7}},
    {'2',{7,1,7,4,7}},
    {'3',{7,1,7,1,7}},
    {'4',{5,5,7,1,1}},
    {'5',{7,4,7,1,7}},
    {'6',{7,4,7,5,7}},
    {'7',{7,1,1,1,1}},
    {'8',{7,5,7,5,7}},
    {'9',{7,5,7,1,7}},
    {'A',{2,5,7,5,5}},
    #ifdef BMO_CABINA_AUDIO_OVERLAY
    {'B',{6,5,6,5,6}},
    {'C',{7,4,4,4,7}},
    {'E',{7,4,6,4,7}},
    {'I',{7,2,2,2,7}},
    {'L',{4,4,4,4,7}},
    {'R',{6,5,6,5,5}},
    {'T',{7,2,2,2,2}},
    {'Z',{7,1,2,4,7}},
    #endif
    {'M',{5,7,7,5,5}},
    {'N',{5,7,7,7,5}},
    {'G',{7,4,5,5,7}},
    {'O',{7,5,5,5,7}},
    {'H',{5,5,7,5,5}},
    {'U',{5,5,5,5,7}},
    {'D',{6,5,5,5,6}},
    {'F',{7,4,6,4,4}},
    {'P',{6,5,6,4,4}},
    {'S',{7,4,7,1,7}},
    {'Q',{7,5,5,7,1}},
    {'V',{5,5,5,5,2}},
    {'.',{0,0,0,0,2}},
    {'-',{0,0,7,0,0}},
    {':',{0,2,0,2,0}},
};
static void text(volatile uint32_t *line,unsigned row,unsigned x,const char *word,uint32_t color)
{
    for (;*word && x+6<HUD_WIDTH;++word,x+=8) {
        unsigned mask=0;
        for (unsigned i=0;i<sizeof(glyphs)/sizeof(glyphs[0]);++i)
            if (glyphs[i].c==*word) { mask=glyphs[i].bits[row]; break; }
        for (unsigned k=0;k<3;++k)
            if (mask&(4U>>k)) {
                line[x+k*PIXEL]=color;
                line[x+k*PIXEL+1]=color;
            }
    }
}
static void number(volatile uint32_t *line,unsigned row,unsigned x,uint32_t tenths,uint32_t color)
{
    char out[10];
    if (!tenths) { text(line,row,x,"--.-",color); return; }
    unsigned at=sizeof(out)-1;
    out[at]=0;
    out[--at]=(char)('0'+tenths%10);
    out[--at]='.';
    tenths/=10;
    do {
        out[--at]=(char)('0'+tenths%10);
        tenths/=10;
    } while (tenths && at);
    text(line,row,x,out+at,color);
}
void bmo_mango_paint(unsigned y,volatile uint32_t *line,struct bmo_mango_view v)
{
    if (y>=HUD_HEIGHT) return;
    for (unsigned x=0;x<HUD_WIDTH;++x) line[x]=0x10181f;
    if (y>=4 && y<14) {
        text(line,(y-4)/2,10,"MANGOHUD",0xf0f3f5);
    } else if (y>=22 && y<32) {
        const unsigned row=(y-22)/2;
        const uint32_t fps=v.fps10>=600?0x39f900:v.fps10>=300?0xfdfd09:0xb22222;
        text(line,row,10,"FPS",0xf0f3f5);
        number(line,row,44,v.fps10,v.samples?fps:0xa2b2be);
        text(line,row,148,"MS",0xf0f3f5);
        number(line,row,174,v.last_us/100,0xf0f3f5);
        text(line,row,278,"P95",0xf0f3f5);
        number(line,row,312,v.p95_us/100,0xf0f3f5);
        text(line,row,416,"P99",0xf0f3f5);
        number(line,row,450,v.p99_us/100,0xf0f3f5);
    }
}

#ifdef BMO_CABINA_AUDIO_OVERLAY
void bmo_cabina_audio_paint(unsigned y,volatile uint32_t *line)
{
    if (y<CABINA_AUDIO_Y || y>=CABINA_AUDIO_BOTTOM) return;
    const unsigned row=y-CABINA_AUDIO_Y;
    for (unsigned x=CABINA_AUDIO_X;x<CABINA_AUDIO_END;++x)
        line[x]=row==0?0x65edf2:0x1a112a;
    if (row>=3 && row<13)
        text(line,(row-3)/2,136,"CABINA AUDIO  EN VIVO",0x65edf2);
    if ((row>=17 && row<27) || (row>=30 && row<40)) {
        const unsigned idx=row>=30;
        const uint64_t a=bmo_audio_events[0].id,b=bmo_audio_events[1].id;
        const volatile struct bmo_audio_event *e=&bmo_audio_events[(a<b)^idx];
        const unsigned slice=(row-(idx?30:17))/2;
        if (!e->id) return;
        char id[21];
        unsigned at=20;
        uint64_t n=e->id;
        id[at]=0;
        do { id[--at]=(char)('0'+n%10); n/=10; } while (n);
        // Un identificador puede ocupar 20 digitos sin invadir el estado.
        text(line,slice,136,id+at,0xd5cde4);
        const unsigned state=e->state;
        text(line,slice,304,state==CABINA_FIN?"PEDIDO ACEPTADO PCM FIN":
             state==CABINA_PCM?"ACEPTADO PCM":
             state==CABINA_VOICE?"ACEPTADO":
             state==CABINA_REQUEST?"SOLICITADO":
             state==CABINA_DOOM_STOP?"DETENIDA POR DOOM":
             state==CABINA_REUSED?"CANAL REUTILIZADO":
             state==CABINA_STOP?"FIN ANTICIPADO":"RECHAZADO",
             state==CABINA_REJECT?0xe9b86e:0xd5cde4);
    }
}
#endif
