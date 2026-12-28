#![allow(unused_attributes, dead_code)]
#[path = "../metal_probe.rs"]
mod probe;

use probe::bmo_observe;

#[test]
fn ryzen_security_and_flr_receipts() {
    assert_eq!(bmo_observe(0x11b,0x108,0x149c1022,0x149c1022,1,0x14861022),0x30108);
    assert_eq!(bmo_observe(0x11b,0x108,0x149c1022,0x149c1022,2,0x14861022),0x1149c1022);
}

#[test]
fn virtual_fixture_never_implies_amd_flags() {
    assert_eq!(bmo_observe(0x11b,0x11b,0xd1b36,0xd1b36,1,0x51b36),0x1011b);
    assert_eq!(bmo_observe(0x11b,0x11b,0xd1b36,0xd1b36,2,0x51b36),0xd1b36);
}

#[test]
fn malformed_observation_rejected() {
    for mask in [0,0x10b,0x11f,0xffffffff] {
        assert_eq!(bmo_observe(mask,0x108,0x149c1022,0x149c1022,1,0x14861022),0);
    }
    assert_eq!(bmo_observe(0x11b,0x300,0x149c1022,0x149c1022,1,0x14861022),0);
    assert_eq!(bmo_observe(0x11b,0x108,0x149c1022,0x149c1022,3,0x14861022),0);
    assert_eq!(bmo_observe(0x11b,0x108,0x14871022,0x14871022,2,0x14861022),0);
    assert_eq!(bmo_observe(0x11b,0x108,0x149c1022,0x14871022,2,0x14861022),0);
}
