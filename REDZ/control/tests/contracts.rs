use bmo_redz::{Direction, Key, MAX_IMAGE, Policy, Rule, RustBridge, Transport, Zone, encode};
use bmo_redz_control::*;
use bmo_redz_profiles::{Data, Decision, Entry, Purpose};
const OWNER: Endpoint = Endpoint {
    channel: 11,
    generation: 1,
};
const BROWSER: Endpoint = Endpoint {
    channel: 12,
    generation: 1,
};
fn obs(endpoint: Endpoint) -> Observed {
    Observed {
        endpoint,
        data: Data::PublicRead,
    }
}
fn message(op: Op, slot: u8, seq: u16, epoch: u32) -> u64 {
    Message {
        op,
        slot,
        sequence: seq,
        epoch,
    }
    .encode()
}
fn entry(host: &str, peer: u32, purpose: Purpose) -> Entry<'_> {
    Entry {
        profile: 1,
        host,
        purpose,
        rule: Rule {
            key: Key {
                direction: Direction::Egress,
                transport: Transport::Tcp,
                zone: Zone::Internet,
                port: 443,
                service: 8,
                principal: 42,
                peer,
            },
            sessions: 1,
            bytes: 65536,
            ms: 5000,
        },
    }
}
fn entries() -> [Entry<'static>; 2] {
    [
        entry("www.youtube.com", 43, Purpose::Page),
        entry("i.ytimg.com", 44, Purpose::Image),
    ]
}
#[test]
fn codec_round_trip_and_invalid_fields() {
    for op in [Op::Status, Op::Allow, Op::Block, Op::Revoke, Op::Probe] {
        let m = Message {
            op,
            slot: if matches!(op, Op::Status | Op::Revoke) {
                NO_SLOT
            } else {
                0
            },
            sequence: 65535,
            epoch: 4,
        };
        assert_eq!(Message::decode(m.encode()), Ok(m));
        assert_eq!(Message::decode(m.encode() ^ (1 << 60)), Err(Error::Version));
        assert_eq!(
            Message::decode(m.encode() & !(0xffff << 32)),
            Err(Error::Shape)
        );
    }
    assert_eq!(
        Message::decode(message(Op::Status, 0, 1, 1)),
        Err(Error::Shape)
    );
    assert_eq!(
        Message::decode(message(Op::Allow, NO_SLOT, 1, 1)),
        Err(Error::Shape)
    );
    assert_eq!(
        Message::decode(message(Op::Allow, 0, 1, 0)),
        Err(Error::Shape)
    );
}
#[test]
fn owner_approve_and_browser_cannot_forge() {
    let entries = entries();
    let mut service = Service::new(1, 42, OWNER, BROWSER, &entries).unwrap();
    let m = message(Op::Allow, 0, 1, 1);
    assert_eq!(service.dispatch(obs(BROWSER), m), Err(Error::Role));
    assert_eq!(
        service.dispatch(
            obs(Endpoint {
                channel: 11,
                generation: 9
            }),
            m
        ),
        Err(Error::Endpoint)
    );
    assert_eq!(service.epoch(), 1);
    let reply = service.dispatch(obs(OWNER), m).unwrap();
    assert_eq!(reply.result, Outcome::Policy(Decision::ApprovedLocal));
    assert_eq!(reply.approved, 1);
    assert_eq!(reply.epoch, 2);
    assert_eq!(Reply::decode(reply.word()), Ok(reply));
    assert_eq!(service.dispatch(obs(OWNER), m), Err(Error::Sequence));
    let answer = service
        .dispatch(obs(BROWSER), message(Op::Probe, 0, 1, 2))
        .unwrap();
    assert_eq!(answer.result, Outcome::Policy(Decision::AwaitRelay));
    assert_eq!(answer.approved, 0); // never expose owner's bitmap to browser
    let denied = service
        .dispatch(obs(BROWSER), message(Op::Probe, 1, 2, 2))
        .unwrap();
    assert_eq!(denied.result, Outcome::Policy(Decision::NoPermission));
    assert_eq!(service.rejected(), 3);
}
#[test]
fn stale_role_slot_data_and_status_recovery() {
    let entries = entries();
    let mut s = Service::new(1, 42, OWNER, BROWSER, &entries).unwrap();
    s.dispatch(obs(OWNER), message(Op::Allow, 0, 1, 1)).unwrap();
    assert_eq!(
        s.dispatch(obs(OWNER), message(Op::Block, 0, 2, 1)),
        Err(Error::Stale)
    );
    assert_eq!(
        s.dispatch(obs(OWNER), message(Op::Allow, 9, 2, 2)),
        Err(Error::Slot)
    );
    let status = s
        .dispatch(obs(OWNER), message(Op::Status, NO_SLOT, 2, 1))
        .unwrap();
    assert_eq!(status.epoch, 2);
    assert_eq!(
        s.dispatch(obs(BROWSER), message(Op::Status, NO_SLOT, 1, 2)),
        Err(Error::Role)
    );
    let deny = s
        .dispatch(
            Observed {
                endpoint: BROWSER,
                data: Data::Private,
            },
            message(Op::Probe, 0, 1, 2),
        )
        .unwrap();
    assert_eq!(deny.result, Outcome::Policy(Decision::PrivateData));
    assert_eq!(s.epoch(), 2);
}
#[test]
fn explicit_revocation_propagates_to_bridge() {
    let entries = entries();
    let mut s = Service::new(1, 42, OWNER, BROWSER, &entries).unwrap();
    s.dispatch(obs(OWNER), message(Op::Allow, 0, 1, 1)).unwrap();
    assert!(s.requested_policy(BROWSER).is_err());
    let p = s.requested_policy(OWNER).unwrap();
    let mut image = [0; MAX_IMAGE];
    let n = encode(&p, &mut image).unwrap();
    assert!(RustBridge::load(&image[..n], &Policy::deny_all(), s.epoch(), 0).is_err());
    let mut ceiling = Policy::deny_all();
    ceiling.insert(entries[0].rule).unwrap();
    let mut b = RustBridge::load(&image[..n], &ceiling, s.epoch(), 0).unwrap();
    let lease = b.open(entries[0].rule.key, 0).unwrap();
    let revoke = s
        .dispatch(obs(OWNER), message(Op::Revoke, NO_SLOT, 2, 2))
        .unwrap();
    b.revoke(u64::from(revoke.epoch)).unwrap();
    assert!(
        b.dispatch(&lease, entries[0].rule.key, b"forbidden", 1, |_| panic!(
            "revoked"
        ))
        .is_err()
    );
    assert_eq!(
        s.dispatch(obs(BROWSER), message(Op::Probe, 0, 1, 2)),
        Err(Error::Stale)
    );
    assert_eq!(
        s.dispatch(obs(BROWSER), message(Op::Probe, 0, 1, 3))
            .unwrap()
            .result,
        Outcome::Policy(Decision::NoPermission)
    );
}
#[test]
fn sequence_exhaustion_without_wrap() {
    let entries = entries();
    let mut s = Service::new(1, 42, OWNER, BROWSER, &entries).unwrap();
    for seq in 1..=u16::MAX {
        s.dispatch(obs(OWNER), message(Op::Status, NO_SLOT, seq, 1))
            .unwrap();
    }
    assert_eq!(
        s.dispatch(obs(OWNER), message(Op::Status, NO_SLOT, 1, 1)),
        Err(Error::Exhausted)
    );
    assert_eq!(s.epoch(), 1);
}
#[test]
fn malformed_words_and_duplicate_endpoints() {
    let entries = entries();
    assert!(Service::new(1, 42, OWNER, OWNER, &entries).is_err());
    let mut s = Service::new(1, 42, OWNER, BROWSER, &entries).unwrap();
    let valid = message(Op::Allow, 0, 1, 1);
    for bit in 0..64 {
        let candidate = valid ^ (1u64 << bit);
        // A bit mutation may produce another valid command; none may approve
        // via browser, even when it becomes a read operation.
        let result = s.dispatch(obs(BROWSER), candidate);
        assert!(
            result.is_err() || result.unwrap().result != Outcome::Policy(Decision::ApprovedLocal)
        );
    }
    assert_eq!(s.epoch(), 1);
    assert_eq!(s.requested_policy(OWNER).unwrap().rules().count(), 0);
}
