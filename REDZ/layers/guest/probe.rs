// CPL3 QEMU proof, no NIC, files, external data, or new CORE bytes.
#![no_std]
use bmo_redz::{Direction, Error as R, Key, Policy, Rule, Transport, Zone};
use bmo_redz_layers::{
    gate::{Error as G, Gateway},
    objects::Error as B,
    policy::{Class, Envelope, Layer, Onion, Role},
};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
const ORDER: [Role; 6] = [
    Role::Identity,
    Role::Application,
    Role::Object,
    Role::Destination,
    Role::Protocol,
    Role::Budget,
];
fn key(direction: Direction) -> Key {
    Key {
        direction,
        transport: Transport::Tcp,
        zone: Zone::Lab,
        port: 443,
        service: 8,
        principal: 42,
        peer: 43,
    }
}
fn env(bytes: u32, ms: u32, egress: u8) -> Option<Envelope> {
    let mut p = Policy::deny_all();
    for d in [Direction::Ingress, Direction::Egress] {
        p.insert(Rule {
            key: key(d),
            bytes,
            ms,
            sessions: 2,
        })
        .ok()?;
    }
    Envelope::new(p, 0x7f, egress).ok()
}
fn run(mode: u64) -> Option<u64> {
    let root = env(512, 500, 0x7f)?;
    let higher = env(1024, 1000, 0x7f)?;
    let mut layers: [Layer; 6] = core::array::from_fn(|i| Layer {
        role: ORDER[i],
        ceiling: higher.clone(),
    });
    let k = key(Direction::Egress);
    if mode == 2 {
        // Every combination, including all six layers refusing.
        for mask in 0..64 {
            for (i, l) in layers.iter_mut().enumerate() {
                l.ceiling = if mask & (1 << i) != 0 {
                    Envelope::new(Policy::deny_all(), 0x7f, 0x7f).ok()?
                } else {
                    higher.clone()
                };
            }
            if Onion::compose(&root, &layers)
                .ok()?
                .allowed(k, Class::Public)
                != (mask == 0)
            {
                return None;
            }
        }
        return Some(0x200);
    }
    layers[5].ceiling = env(64, 100, 0x7f)?;
    if mode == 3 {
        layers[2].ceiling = env(1024, 1000, 0)?;
    }
    let onion = Onion::compose(&root, &layers).ok()?;
    let rule = onion.rule(k)?;
    if rule.bytes != 64 || rule.ms != 100 || rule.sessions != 2 {
        return None;
    }
    let mut g = Gateway::new(onion, 1, 0).ok()?;
    if mode == 3 {
        for c in [
            Class::Public,
            Class::Private,
            Class::File,
            Class::Credential,
            Class::Clipboard,
            Class::OpaqueTls,
        ] {
            if g.store(k, c, b"protected") != Err(G::Denied) {
                return None;
            }
        }
        let i = key(Direction::Ingress);
        let h = g.store(i, Class::Public, b"receive only").ok()?;
        let mut s = g.open(i, h, 0).ok()?;
        if g.dispatch(&mut s, i, 12, 1, |v| v == b"receive only")
            .ok()?
            != true
        {
            return None;
        }
        return Some(0x300);
    }
    let h = g.store(k, Class::Public, b"packet").ok()?;
    let mut s = g.open(k, h, 0).ok()?;
    if mode == 4 {
        if !matches!(g.open(k, h, 0), Err(G::Object(B::Claimed))) {
            return None;
        }
        if g.dispatch(&mut s, Key { peer: 99, ..k }, 1, 1, |_| 0) != Err(G::Denied) {
            return None;
        }
        g.remove(h).ok()?;
        let h2 = g.store(k, Class::Public, b"new").ok()?;
        if h2 == h || g.dispatch(&mut s, k, 1, 1, |_| 0) != Err(G::Object(B::Stale)) {
            return None;
        }
        return Some(0x400);
    }
    if mode == 5 {
        if g.dispatch(&mut s, k, 1, 100, |_| 0) != Err(G::Redz(R::Expired)) {
            return None;
        }
        let other = g.store(k, Class::Public, &[1; 65]).ok()?;
        let mut t = g.open(k, other, 101).ok()?;
        let mut touched = false;
        if g.dispatch(&mut t, k, 65, 102, |_| {
            touched = true;
        }) != Err(G::Redz(R::Limit))
            || touched
        {
            return None;
        }
        return Some(0x600);
    }
    if mode == 6 {
        g.revoke(2).ok()?;
        if g.active() != 0 || g.dispatch(&mut s, k, 1, 1, |_| 0) != Err(G::Object(B::Stale)) {
            return None;
        }
        return Some(0x700);
    }
    if mode != 1 {
        return None;
    }
    let mut bytes = [0; 6];
    g.dispatch(&mut s, k, 3, 1, |x| bytes[..3].copy_from_slice(x))
        .ok()?;
    g.dispatch(&mut s, k, 3, 2, |x| bytes[3..].copy_from_slice(x))
        .ok()?;
    if bytes != *b"packet"
        || g.active() != 0
        || !matches!(g.open(k, h, 3), Err(G::Object(B::Claimed)))
    {
        return None;
    }
    for c in [
        Class::Private,
        Class::Credential,
        Class::Clipboard,
        Class::File,
    ] {
        if g.store(k, c, b"private") != Err(G::Denied) {
            return None;
        }
    }
    Some(0x13f)
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    run(mode).unwrap_or(0xdead)
}
