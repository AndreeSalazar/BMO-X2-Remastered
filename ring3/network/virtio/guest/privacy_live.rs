// Negative privilege test on synthetic Q35 memory. Never physical/user files.
#![no_std]
use bmo_red_virtio::pci::Layout;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    if Layout::parse(
        include_bytes!("../fixtures/q35.bin"),
        [0, 4096, 0, 0, 16384, 0],
    )
    .is_err()
    {
        return 0xdead;
    }
    let address = match mode {
        4 => 0xffffffff80000000usize,
        5 => 0x700000usize,
        _ => return 0xdead,
    };
    // Deliberate illegal user read of a synthetic supervisor or absent page.
    // Correct behavior is #PF before any value can escape this instruction.
    unsafe { u64::from(core::ptr::read_volatile(address as *const u8)) }
}
