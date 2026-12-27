#![no_std]
#[path="src/lib.rs"]
mod policy;
use policy::{Device, FLR_BLOCKED, SUPERVISOR_ONLY};

// Read-only observation, not an authorization request. Inputs are
// validated group state from the NASM supervisor, no pointers.
#[unsafe(no_mangle)]
pub extern "sysv64" fn bmo_observe(members:u32, masters:u32, model:u32,
                                   expected:u32, role:u32, peer:u32)->u64 {
    if members != 0x11b || masters & !0x11b != 0 {
        return 0;
    }
    if role == 1 {
        let d=Device{rid:0, vendor:peer as u16, device:(peer>>16) as u16,class:0};
        let protected=d.restrictions() & SUPERVISOR_ONLY != 0;
        return u64::from(0x10000|masters|if protected {0x20000} else {0});
    }
    if role != 2 || model != expected || !matches!(model,0x149c1022|0x000d1b36) {
        return 0;
    }
    let d=Device{rid:0,vendor:model as u16,device:(model>>16) as u16,class:0x0c0330};
    u64::from(model) | (u64::from(d.restrictions() & FLR_BLOCKED != 0)<<32)
}
