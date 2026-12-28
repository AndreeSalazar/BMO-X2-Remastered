use bmo_pci_group::{CpuReceipt, Device, Evidence, Member, Scope, Snapshot, evaluate};
const DEV: [Device; 5] = [
    Device {
        rid: 0x41,
        vendor: 0x1022,
        device: 0x1484,
        class: 0x060400,
    },
    Device {
        rid: 0x2b00,
        vendor: 0x1022,
        device: 0x1485,
        class: 0x130000,
    },
    Device {
        rid: 0x2b01,
        vendor: 0x1022,
        device: 0x1486,
        class: 0x108000,
    },
    Device {
        rid: 0x2b03,
        vendor: 0x1022,
        device: 0x149c,
        class: 0x0c0330,
    },
    Device {
        rid: 0x2b04,
        vendor: 0x1022,
        device: 0x1487,
        class: 0x040300,
    },
];
fn main() {
    let args: Vec<_> = std::env::args()
        .skip(1)
        .map(|s| u16::from_str_radix(&s, 16).expect("hex mask"))
        .collect();
    assert_eq!(args.len(), 5);
    let (bme, acs, pending, unknown, cpu) = (args[0], args[1], args[2], args[3], args[4]);
    assert_eq!((bme | acs | pending | unknown) & !0x11b, 0);
    let bits = [0x100, 1, 2, 8, 16];
    let m: [Member; 5] = core::array::from_fn(|i| {
        let bit = bits[i];
        Member {
            device: DEV[i],
            bme_closed: if bme & bit != 0 {
                Evidence::Bad
            } else if unknown & bit != 0 {
                Evidence::Unknown
            } else {
                Evidence::Good
            },
            decode_closed: Evidence::Unknown,
            irq_closed: Evidence::Unknown,
            pending_zero: if pending & bit != 0 {
                Evidence::Bad
            } else if unknown & bit != 0 {
                Evidence::Unknown
            } else {
                Evidence::Good
            },
            drained: Evidence::Unknown,
            unowned: Evidence::Unknown,
            acs_verified: if acs & bit != 0 {
                Evidence::Bad
            } else {
                Evidence::Unknown
            },
        }
    });
    // El arranque 17 fue de observacion; no inventar segundo recibo
    // de propiedad, epoch fisico ni driver activo.
    let a = Snapshot {
        scope: Scope::PhysicalObservation,
        boot: 0,
        epoch: 0,
        pass: 1,
        members: &m,
        topology_closed: Evidence::Unknown,
        ownership_boundary: Evidence::Unknown,
    };
    let b = evaluate(
        &DEV,
        0x2b03,
        0,
        0,
        a,
        Snapshot { pass: 2, ..a },
        CpuReceipt {
            boot: 0,
            epoch: 0,
            ready: cpu,
            retired: cpu,
            same_driver_image: false,
            ids: [255; 12],
            ack_epoch: [0; 12],
        },
    );
    assert!(!b.permits_fixture() && !b.reset_allowed());
    println!(
        "{{\"status\":\"denied\",\"physical_authority\":false,\"bme\":{},\"acs_gap\":{},\"protected\":{},\"no_flr\":{},\"owner_unknown\":{},\"drain_unknown\":{},\"cpu_incomplete\":{},\"unverified_boundary\":{},\"observation_only\":{}}}",
        b.bme,
        b.acs_gap,
        b.protected,
        b.no_flr,
        b.owner,
        b.drain,
        b.cpu_incomplete,
        b.unverified_boundary,
        b.observation_only
    );
}
