use bmo_pci_group::{CpuReceipt, Device, Evidence, Member, Scope, Snapshot, evaluate};
const DEV: [Device; 5] = [
    Device {
        rid: 0x30,
        vendor: 0x1b36,
        device: 12,
        class: 0x060400,
    },
    Device {
        rid: 0x100,
        vendor: 0x1b36,
        device: 5,
        class: 0xff00,
    },
    Device {
        rid: 0x101,
        vendor: 0x1b36,
        device: 5,
        class: 0xff00,
    },
    Device {
        rid: 0x103,
        vendor: 0x1b36,
        device: 13,
        class: 0x0c0330,
    },
    Device {
        rid: 0x104,
        vendor: 0x1b36,
        device: 5,
        class: 0xff00,
    },
];
fn main() {
    let args: Vec<_> = std::env::args()
        .skip(1)
        .map(|s| u16::from_str_radix(&s, 16).expect("hex"))
        .collect();
    assert_eq!(args.len(), 12);
    let sample = |start: usize| {
        core::array::from_fn::<Member, 5, _>(|i| {
            let command = args[start + i];
            Member {
                device: DEV[i],
                bme_closed: if command & 4 == 0 {
                    Evidence::Good
                } else {
                    Evidence::Bad
                },
                decode_closed: if command & 3 == 0 {
                    Evidence::Good
                } else {
                    Evidence::Bad
                },
                irq_closed: if command & 0x400 != 0 {
                    Evidence::Good
                } else {
                    Evidence::Bad
                },
                pending_zero: Evidence::Unknown,
                drained: Evidence::Unknown,
                unowned: Evidence::Unknown,
                acs_verified: Evidence::Unknown,
            }
        })
    };
    let before = sample(0);
    let after = sample(5);
    let a = Snapshot {
        scope: Scope::Fixture,
        boot: 1,
        epoch: 1,
        pass: 1,
        members: &before,
        topology_closed: Evidence::Good,
        ownership_boundary: Evidence::Unknown,
    };
    // The real driver in usb16 was on 00:05.0, NOT this group.
    let cpu = CpuReceipt {
        boot: 1,
        epoch: 1,
        ready: args[10],
        retired: args[11],
        same_driver_image: false,
        ids: core::array::from_fn(|i| i as u8),
        ack_epoch: [0; 12],
    };
    let b = evaluate(
        &DEV,
        0x103,
        1,
        1,
        a,
        Snapshot {
            members: &after,
            pass: 2,
            ..a
        },
        cpu,
    );
    assert!(!b.permits_fixture() && !b.reset_allowed());
    println!(
        "{{\"status\":\"denied\",\"hardware_authority\":false,\"bme\":{},\"changed\":{},\"cpu_incomplete\":{},\"owner_unknown\":{},\"unverified_boundary\":{}}}",
        b.bme, b.changed, b.cpu_incomplete, b.owner, b.unverified_boundary
    );
}
