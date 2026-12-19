/* Render XRGB de BMO; paleta FPS de MangoHud.conf, sin Vulkan ni ImGui. */
#include "mango_contract.h"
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
