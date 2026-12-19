/* Testigo del jugador para el banco, no interviene en la simulacion. */
#include <stdint.h>
#include "doomstat.h"

uint32_t bmo_doom_game_tic(void) { return (uint32_t)gametic; }

int bmo_doom_pose(int32_t *x,int32_t *y,uint32_t *angle)
{
    if (consoleplayer<0 || consoleplayer>=MAXPLAYERS || !players[consoleplayer].mo)
        return 0;
    const mobj_t *actor=players[consoleplayer].mo;
    *x=actor->x;
    *y=actor->y;
    *angle=actor->angle;
    return 1;
}
