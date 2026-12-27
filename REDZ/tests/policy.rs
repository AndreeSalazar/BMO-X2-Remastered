use bmo_redz::*;
const SOURCE: &str = include_str!("../examples/lab.redz");
const DENY: &str = include_str!("../examples/deny.redz");
fn policy() -> Policy {
    compile(SOURCE).unwrap()
}
fn ingress() -> Key {
    policy()
        .rules()
        .find(|r| r.key.direction == Direction::Ingress)
        .unwrap()
        .key
}
fn gate() -> Gate {
    let p = policy();
    Gate::new(admit(&p, &p).unwrap(), 1, 100).unwrap()
}
fn encoded(p: &Policy) -> Vec<u8> {
    let mut b = [0; MAX_IMAGE];
    let n = encode(p, &mut b).unwrap();
    b[..n].to_vec()
}
#[test]
fn example_and_deny() {
    assert_eq!(policy().len(), 2);
    assert!(compile(DENY).unwrap().is_empty());
    assert_eq!(encoded(&compile(DENY).unwrap()).len(), 8);
}
#[test]
fn defaults_must_be_explicit() {
    for s in [
        "",
        "redz 1",
        "redz 2\ndefault deny",
        "redz 1\ndefault allow",
        "default deny\nredz 1",
        "redz 1\ndefault deny\nallow *",
    ] {
        assert!(compile(s).is_err(), "{s}");
    }
}
#[test]
fn source_strict() {
    for (old, new) in [
        ("7 principal", "0 principal"),
        ("42 peer", "0 peer"),
        ("3 tcp", "0 tcp"),
        ("443 zone", "0 zone"),
        ("443 zone", "65536 zone"),
        ("sessions 2", "sessions 0"),
        ("sessions 2", "sessions 9"),
        ("65536", "1048577"),
        ("5000", "60001"),
        ("5000", "0"),
        ("5000", "-1"),
        ("5000", "+3"),
        ("tcp", "icmp"),
        ("zone lab", "zone *"),
        ("5000", "5000 extra"),
        ("principal", "user"),
        ("redz 1", "redz 1\rX"),
        ("5000", "5\0"),
        ("5000", "5\u{e9}"),
    ] {
        assert!(
            compile(&SOURCE.replacen(old, new, 1)).is_err(),
            "{old} -> {new}"
        );
    }
}
#[test]
fn source_crlf_comments_and_canonical_order() {
    let p = policy();
    assert_eq!(compile(&SOURCE.replace('\n', "\r\n")).unwrap(), p);
    let lines: Vec<_> = SOURCE.lines().filter(|s| s.starts_with("allow")).collect();
    let reversed = format!("redz 1\ndefault deny\n{}\n{}\n", lines[1], lines[0]);
    assert_eq!(encoded(&p), encoded(&compile(&reversed).unwrap()));
}
#[test]
fn duplicate_rule_rejected() {
    let row = SOURCE.lines().find(|s| s.starts_with("allow")).unwrap();
    assert_eq!(
        compile(&format!("{SOURCE}\n{row}\n")).unwrap_err().kind,
        Error::Duplicate
    );
}
#[test]
fn limits_source_and_table() {
    assert_eq!(compile(&"x".repeat(16_385)).unwrap_err().kind, Error::Limit);
    assert_eq!(
        compile(&format!("redz 1\ndefault deny\n#{}", "a".repeat(256)))
            .unwrap_err()
            .kind,
        Error::Limit
    );
    let mut p = Policy::deny_all();
    for n in 1..=MAX_RULES {
        let mut r = policy().rules().next().unwrap();
        r.key.service = n as u32;
        p.insert(r).unwrap();
    }
    assert_eq!(p.len(), MAX_RULES);
    assert_eq!(encoded(&p).len(), MAX_IMAGE);
    let mut r = policy().rules().next().unwrap();
    r.key.service = 1000;
    assert_eq!(p.insert(r), Err(Error::Limit));
}
#[test]
fn binary_roundtrip_size() {
    let p = policy();
    let b = encoded(&p);
    assert_eq!(b.len(), 72);
    assert_eq!(&b[..8], b"REDZ\x01\0\x02\0");
    assert_eq!(decode(&b).unwrap(), p);
    let mut short = [0xa5; 71];
    assert_eq!(encode(&p, &mut short), Err(Error::Buffer));
    assert!(short.iter().all(|b| *b == 0xa5));
}
#[test]
fn binary_truncation_and_extra() {
    let b = encoded(&policy());
    for n in 0..b.len() {
        assert!(decode(&b[..n]).is_err());
    }
    let mut e = b;
    e.push(0);
    assert!(decode(&e).is_err());
}
#[test]
fn binary_strict_tags_and_reserved() {
    let b = encoded(&policy());
    for (index, value) in [
        (0, 0),
        (4, 2),
        (6, 255),
        (8, 0),
        (8, 3),
        (9, 0),
        (10, 0),
        (11, 1),
        (15, 255),
        (36, 1),
        (39, 1),
    ] {
        let mut m = b.clone();
        m[index] = value;
        assert!(decode(&m).is_err(), "{index}={value}");
    }
    for range in [12..14, 14..16, 16..20, 20..24, 24..28, 28..32, 32..36] {
        let mut m = b.clone();
        m[range].fill(0);
        assert!(decode(&m).is_err());
    }
}
#[test]
fn binary_noncanonical_records() {
    let mut b = encoded(&policy());
    let a = b[8..40].to_vec();
    let z = b[40..72].to_vec();
    b[8..40].copy_from_slice(&z);
    b[40..72].copy_from_slice(&a);
    assert_eq!(decode(&b), Err(Error::NonCanonical));
    b[8..40].copy_from_slice(&a);
    assert_eq!(decode(&b), Err(Error::NonCanonical));
}
#[test]
fn declared_permissions_are_not_authority() {
    let p = policy();
    assert!(matches!(admit(&p, &Policy::deny_all()), Err(Error::Denied)));
    assert!(admit(&Policy::deny_all(), &p).unwrap().is_empty());
}
#[test]
fn ceiling_checks_every_dimension() {
    let parent = policy();
    let original = parent.rules().next().unwrap();
    let mut less = original;
    less.sessions = 1;
    less.bytes = 1;
    less.ms = 1;
    let mut p = Policy::deny_all();
    p.insert(less).unwrap();
    assert_eq!(admit(&p, &parent).unwrap().rule(less.key), Some(less));
    for m in [
        Rule {
            sessions: original.sessions + 1,
            ..original
        },
        Rule {
            bytes: original.bytes + 1,
            ..original
        },
        Rule {
            ms: original.ms + 1,
            ..original
        },
        Rule {
            key: Key {
                peer: 9,
                ..original.key
            },
            ..original
        },
        Rule {
            key: Key {
                principal: 43,
                ..original.key
            },
            ..original
        },
        Rule {
            key: Key {
                zone: Zone::Internet,
                ..original.key
            },
            ..original
        },
        Rule {
            key: Key {
                port: 444,
                ..original.key
            },
            ..original
        },
        Rule {
            key: Key {
                transport: Transport::Udp,
                ..original.key
            },
            ..original
        },
        Rule {
            key: Key {
                service: 9,
                ..original.key
            },
            ..original
        },
        Rule {
            key: Key {
                direction: Direction::Egress,
                ..original.key
            },
            ..original
        },
    ] {
        let mut r = Policy::deny_all();
        r.insert(m).unwrap();
        assert!(matches!(admit(&r, &parent), Err(Error::Denied)), "{m:?}");
    }
}
#[test]
fn gate_deny_and_quota() {
    let mut g = gate();
    let k = ingress();
    assert_eq!(
        g.open(
            Key {
                zone: Zone::Internet,
                ..k
            },
            100
        ),
        Err(Error::Denied)
    );
    let a = g.open(k, 100).unwrap();
    let b = g.open(k, 100).unwrap();
    assert_eq!(g.open(k, 100), Err(Error::Limit));
    assert_eq!(g.charge(a, k, 65537, 100), Err(Error::Limit));
    assert_eq!(g.charge(a, k, 0, 100), Err(Error::Invalid));
    assert_eq!(g.charge(a, k, 65536, 100), Ok(0));
    assert_eq!(g.charge(a, k, 1, 100), Err(Error::Limit));
    assert_eq!(g.charge(b, k, 1, 100), Ok(65535));
}
#[test]
fn gate_owner_and_reuse() {
    let mut g = gate();
    let k = ingress();
    let a = g.open(k, 100).unwrap();
    assert_eq!(
        g.charge(a, Key { principal: 43, ..k }, 1, 100),
        Err(Error::Ticket)
    );
    g.close(a, k, 100).unwrap();
    assert_eq!(g.close(a, k, 100), Err(Error::Ticket));
    let b = g.open(k, 100).unwrap();
    assert_ne!(a, b);
    assert_eq!(g.charge(a, k, 1, 100), Err(Error::Ticket));
    assert_eq!(g.charge(b, k, 1, 100), Ok(65535));
}
#[test]
fn gate_time_and_expiry() {
    let mut g = gate();
    let k = ingress();
    let a = g.open(k, 100).unwrap();
    assert_eq!(g.charge(a, k, 1, 99), Err(Error::Clock));
    assert_eq!(g.charge(a, k, 1, 5099), Ok(65535));
    assert_eq!(g.charge(a, k, 1, 5100), Err(Error::Expired));
    assert_eq!(g.active(), 0);
    assert_eq!(g.open(k, 5099), Err(Error::Clock));
}
#[test]
fn gate_revocation_epochs() {
    let p = policy();
    assert!(matches!(
        Gate::new(admit(&p, &p).unwrap(), 0, 0),
        Err(Error::Epoch)
    ));
    let mut g = gate();
    let k = ingress();
    let old = g.open(k, 100).unwrap();
    assert_eq!(g.revoke(1), Err(Error::Epoch));
    g.revoke(2).unwrap();
    assert_eq!(g.active(), 0);
    assert_eq!(g.charge(old, k, 1, 100), Err(Error::Epoch));
    assert_eq!(g.open(k, 100), Err(Error::Denied));
    assert_eq!(
        g.activate(admit(&p, &p).unwrap(), 2, 100),
        Err(Error::Epoch)
    );
    g.activate(admit(&p, &p).unwrap(), 3, 100).unwrap();
    let new = g.open(k, 100).unwrap();
    assert_eq!(g.charge(old, k, 1, 100), Err(Error::Epoch));
    assert_eq!(g.charge(new, k, 1, 100), Ok(65535));
}
#[test]
fn gate_deadline_overflow_and_global_cap() {
    let p = policy();
    let mut g = Gate::new(admit(&p, &p).unwrap(), 1, u64::MAX - 1).unwrap();
    assert_eq!(g.open(ingress(), u64::MAX - 1), Err(Error::Exhausted));
    assert_eq!(g.active(), 0);
    let mut p = Policy::deny_all();
    for n in 1..=33 {
        let mut r = policy().rules().next().unwrap();
        r.key.service = n;
        p.insert(r).unwrap();
    }
    let mut g = Gate::new(admit(&p, &p).unwrap(), 1, 0).unwrap();
    for r in p.rules().take(MAX_LIVE) {
        g.open(r.key, 0).unwrap();
    }
    assert_eq!(g.active(), MAX_LIVE);
    assert_eq!(g.open(p.rules().last().unwrap().key, 0), Err(Error::Limit));
}
#[test]
fn mutation_canonical_or_rejected() {
    let b = encoded(&policy());
    let mut accepted = 0;
    let mut rejected = 0;
    for i in 0..b.len() {
        for bit in 0..8 {
            let mut m = b.clone();
            m[i] ^= 1 << bit;
            match decode(&m) {
                Ok(p) => {
                    assert_eq!(encoded(&p), m);
                    accepted += 1;
                }
                Err(_) => rejected += 1,
            }
        }
    }
    assert_eq!(accepted + rejected, b.len() * 8);
    assert!(accepted > 0 && rejected > 0);
}
#[test]
fn random_bytes_never_panic() {
    let mut x = 0x13579bdfu32;
    for n in 0..4096 {
        let mut bytes = vec![0; n % 257];
        for b in &mut bytes {
            x ^= x << 13;
            x ^= x >> 17;
            x ^= x << 5;
            *b = x as u8;
        }
        if let Ok(p) = decode(&bytes) {
            assert_eq!(encoded(&p), bytes);
        }
        if let Ok(s) = core::str::from_utf8(&bytes) {
            let _ = compile(s);
        }
    }
}

#[test]
fn footprint() {
    println!(
        "HOST sizeof Rule={} Policy={} Gate={} Ticket={}",
        core::mem::size_of::<Rule>(),
        core::mem::size_of::<Policy>(),
        core::mem::size_of::<Gate>(),
        core::mem::size_of::<Ticket>()
    );
    assert!(core::mem::size_of::<Gate>() <= 4096);
}
