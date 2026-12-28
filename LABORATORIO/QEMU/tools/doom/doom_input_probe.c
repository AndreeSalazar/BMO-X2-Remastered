/* Casos de borde del adaptador, sin acceso a Windows ni al hardware. */
#include "doom_input.h"

int main(void)
{
    struct bmo_doom_input in={0};
    int b,dx,dy;
    bmo_input_word(&in,0x1011a);
    if (bmo_input_key(&in)) return 1;
    bmo_input_focus(&in,1);
    bmo_input_word(&in,0x1011a);
    bmo_input_word(&in,0x1011a);
    bmo_input_word(&in,0x10152);
    bmo_input_word(&in,0x1001a);
    if (bmo_input_key(&in)!=0x1ad || bmo_input_key(&in)) return 2;
    bmo_input_word(&in,0x301fb); /* dx -5, dy HID +1 */
    bmo_input_word(&in,0x20100);
    if (!bmo_input_mouse(&in,&b,&dx,&dy) || b!=1 || dx!=-5 || dy!=-1) return 3;
    bmo_input_focus(&in,0);
    bmo_input_word(&in,0x30032);
    if (bmo_input_key(&in)!=0xad || bmo_input_key(&in) ||
        !bmo_input_mouse(&in,&b,&dx,&dy) || b || dx || dy ||
        bmo_input_mouse(&in,&b,&dx,&dy)) return 4;
    bmo_input_focus(&in,1);
    for (unsigned i=0;i<32;++i) bmo_input_word(&in,0x3007f);
    if (!bmo_input_mouse(&in,&b,&dx,&dy) || dx!=1024 || dy) return 5;
    bmo_input_word(&in,0x1011e); /* Super+1 ya reservado; no hay tecla aqui. */
    bmo_input_word(&in,0x101e3);
    if (bmo_input_key(&in)) return 6;
    bmo_input_word(&in,0x10116);
    if (bmo_input_key(&in)!=0x1af) return 7;
    for (unsigned i=0;i<33;++i) {
        bmo_input_word(&in,0x10104);
        bmo_input_word(&in,0x10004);
    }
    if (bmo_input_key(&in)!=0xaf || bmo_input_key(&in)) return 8;
    bmo_input_word(&in,0x20101);
    bmo_input_word(&in,0x20001);
    if (!bmo_input_mouse(&in,&b,&dx,&dy) || b!=2 ||
        !bmo_input_mouse(&in,&b,&dx,&dy) || b ||
        bmo_input_mouse(&in,&b,&dx,&dy)) return 9;
    return 0;
}
