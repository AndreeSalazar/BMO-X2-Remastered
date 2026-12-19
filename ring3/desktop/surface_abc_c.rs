//! Solo el banco CPL3: conecta el callback C con el proveedor Rust.
use super::{Grant, Reject, Surface, present_contract::Consumed};
use core::ptr::null_mut;

// Ultima pagina del prestamo: 1024 bytes fuera de los pixeles activos.
const SCREEN: *mut *const u32=0x5f4c00 as *mut *const u32;
const ACTIVE: *mut *mut ()=0x5f4c08 as *mut *mut ();
unsafe extern "C" {
    fn DG_DrawFrame();
    fn bmo_doom_dropped_frames() -> u32;
}

struct Call<'a,'b,'c> {
    surface: &'a mut Surface<'b>,
    src: &'c [u32],
    grant: Grant,
    sequence: u64,
    size: (usize,usize),
    result: Option<Result<Consumed,Reject>>,
}

#[unsafe(no_mangle)]
extern "C" fn bmo_doom_present(pixels: *const u32) -> i32 {
    // El banco es secuencial. Solo durante DG_DrawFrame se expone el
    // contexto de la pila; no se crea una vista a partir del puntero C.
    let Some(call)=(unsafe { ACTIVE.read().cast::<Call<'_, '_, '_>>().as_mut() }) else {
        return 0;
    };
    if call.result.is_some() || pixels!=call.src.as_ptr() {
        return 0;
    }
    let result=call.surface.present(call.grant,call.sequence,call.src,call.size);
    let consumed=result.is_ok();
    call.result=Some(result);
    i32::from(consumed)
}

pub fn submit(surface: &mut Surface<'_>, grant: Grant, sequence: u64, src: &[u32],
              size: (usize,usize), bad_source: bool) -> Option<Result<Consumed,Reject>> {
    let mut call=Call { surface,src,grant,sequence,size,result:None };
    let before;
    let after;
    unsafe {
        let pixels=if bad_source { src.as_ptr().wrapping_add(1) } else { src.as_ptr() };
        SCREEN.write(pixels);
        ACTIVE.write((&raw mut call).cast());
        before=bmo_doom_dropped_frames();
        DG_DrawFrame();
        ACTIVE.write(null_mut());
        SCREEN.write(core::ptr::null());
        after=bmo_doom_dropped_frames();
    }
    let result=if bad_source && call.result.is_none() { Err(Reject::Denied) } else { call.result? };
    if after!=before+u32::from(result.is_err()) {
        return None;
    }
    Some(result)
}
