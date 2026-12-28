//! Contrato de necesidades v0.1. No crea handles ni abre el dispositivo.
use serde::Deserialize;
use std::{error::Error, fs::File, io::Read, path::Path};

const MAX_BYTES: u64 = 4096;
const MAX_RESOURCES: usize = 8;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    version: String,
    profile: String,
    driver_sha256: String,
    resources: Vec<Resource>,
}

#[derive(Deserialize, PartialEq, Debug)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum Resource {
    Device {
        class: String,
        exclusive: bool,
    },
    Memory {
        code_pages: u16,
        stack_pages: u16,
    },
    Mmio {
        pages: u16,
        access: String,
    },
    Irq {
        delivery: String,
        sources: u16,
    },
    Dma {
        live_pages: u16,
        spare_pages: u16,
        isolation: String,
        quarantine: bool,
    },
    Channel {
        slots: u16,
        credits: u16,
        cancel: bool,
    },
    Timer {
        space_timeout_ms: u32,
    },
    Reset {
        mmio_pages: u16,
        restarts: u16,
        dma: bool,
    },
}

// Oferta del perfil medido, independiente del paquete. La imagen fija
// concede el conjunto entero al arrancar. Incluso un subconjunto seria
// incorrecto si la imagen entregase mas permisos de los solicitados.
fn unified() -> [Resource; MAX_RESOURCES] {
    use Resource::*;
    [
        Device {
            class: "xhci".into(),
            exclusive: true,
        },
        Memory {
            code_pages: 2,
            stack_pages: 1,
        },
        Mmio {
            pages: 3,
            access: "rw_uc_nx".into(),
        },
        Irq {
            delivery: "intx".into(),
            sources: 1,
        },
        Dma {
            live_pages: 1,
            spare_pages: 1,
            isolation: "amd_vi".into(),
            quarantine: true,
        },
        Channel {
            slots: 1,
            credits: 64,
            cancel: true,
        },
        Timer {
            space_timeout_ms: 50,
        },
        Reset {
            mmio_pages: 1,
            restarts: 1,
            dma: false,
        },
    ]
}

fn check(
    bytes: &[u8],
    profile: &str,
    digest: &str,
    policy: &[Resource],
) -> Result<(), Box<dyn Error>> {
    if bytes.len() > MAX_BYTES as usize {
        return Err("contrato mayor que una pagina".into());
    }
    let request: Request = serde_json::from_slice(bytes)?;
    if request.version != "0.1" || request.profile != profile {
        return Err("perfil o version sin soporte".into());
    }
    if digest.len() != 64
        || !digest.bytes().all(|c| c.is_ascii_hexdigit())
        || request.driver_sha256 != digest
    {
        return Err("driver ajeno al perfil".into());
    }
    if request.resources.len() != policy.len() || policy.is_empty() || policy.len() > MAX_RESOURCES
    {
        return Err("inventario incompleto o excesivo".into());
    }
    for (i, required) in policy.iter().enumerate() {
        if policy[..i]
            .iter()
            .any(|other| std::mem::discriminant(other) == std::mem::discriminant(required))
        {
            return Err("clase duplicada en la oferta".into());
        }
        if request
            .resources
            .iter()
            .filter(|item| *item == required)
            .count()
            != 1
        {
            return Err(format!("recurso ausente, repetido o distinto de {required:?}").into());
        }
    }
    Ok(())
}

pub fn review(path: &Path) -> Result<(), Box<dyn Error>> {
    let mut bytes = Vec::new();
    File::open(path)?
        .take(MAX_BYTES + 1)
        .read_to_end(&mut bytes)?;
    let manifest: serde_json::Value =
        serde_json::from_slice(&std::fs::read("kernel/manifest.json")?)?;
    let digest = manifest["unified"]["clients"]["driver"]["sha256"]
        .as_str()
        .ok_or("sin perfil")?;
    check(&bytes, "unified", digest, &unified())?;
    println!("GREEN HOST 0.1 unified {digest} sin concesiones");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{Value, json};
    const INPUT: &str = include_str!("../../../ring3/drivers/xhci/contract.json");

    fn validate(bytes: &[u8]) -> bool {
        let original: Value = serde_json::from_str(INPUT).unwrap();
        check(
            bytes,
            "unified",
            original["driver_sha256"].as_str().unwrap(),
            &unified(),
        )
        .is_ok()
    }

    #[test]
    fn exact_set_in_any_order() {
        assert!(validate(INPUT.as_bytes()));
        let mut request: Value = serde_json::from_str(INPUT).unwrap();
        request["resources"].as_array_mut().unwrap().reverse();
        assert!(validate(&serde_json::to_vec(&request).unwrap()));
    }

    #[test]
    fn virtual_channel_needs_no_device() {
        // Solo prueba del formato. Este perfil no se registra para arrancar.
        let digest = "a".repeat(64);
        let channel = json!({"kind":"channel","slots":1,"credits":4,"cancel":false});
        let mut request = json!({"profile":"virtual","version":"0.1","driver_sha256":digest,"resources":[channel]});
        let policy = [Resource::Channel {
            slots: 1,
            credits: 4,
            cancel: false,
        }];
        let bytes = serde_json::to_vec(&request).unwrap();
        assert!(check(&bytes, "virtual", &digest, &policy).is_ok());
        assert!(check(&bytes, "unified", &digest, &unified()).is_err());
        request["resources"]
            .as_array_mut()
            .unwrap()
            .push(json!({"kind":"irq","delivery":"intx","sources":1}));
        assert!(
            check(
                &serde_json::to_vec(&request).unwrap(),
                "virtual",
                &digest,
                &policy
            )
            .is_err()
        );
    }

    #[test]
    fn no_invented_rights() {
        for (slot, field, value) in [
            (0, "exclusive", json!(false)),
            (1, "stack_pages", json!(0)),
            (2, "pages", json!(4)),
            (2, "address", json!(0)),
            (3, "delivery", json!("msi")),
            (3, "sources", json!(2)),
            (4, "live_pages", json!(2)),
            (4, "isolation", json!("none")),
            (4, "quarantine", json!(false)),
            (5, "credits", json!(65)),
            (6, "space_timeout_ms", json!(-1)),
            (7, "dma", json!(true)),
            (7, "restarts", json!(2)),
            (7, "kind", json!("root")),
        ] {
            let mut request: Value = serde_json::from_str(INPUT).unwrap();
            request["resources"][slot][field] = value;
            assert!(
                !validate(&serde_json::to_vec(&request).unwrap()),
                "{slot} {field}"
            );
        }
    }

    #[test]
    fn reject_ambiguous_input() {
        let mut request: Value = serde_json::from_str(INPUT).unwrap();
        request["resources"][1] = request["resources"][0].clone();
        assert!(!validate(&serde_json::to_vec(&request).unwrap()));
        request["resources"].as_array_mut().unwrap().pop();
        assert!(!validate(&serde_json::to_vec(&request).unwrap()));
        for bad in [
            INPUT.replace("0.1", "1.0"),
            INPUT.replace("unified", "parked"),
            INPUT.replace("driver_sha256", "root"),
            INPUT.replace("f340", "0000"),
            INPUT.replacen('{', r#"{"version":"0.1","#, 1),
            INPUT.replacen("3,", "65536,", 1),
            INPUT.to_owned() + &" ".repeat(4096),
        ] {
            assert!(!validate(bad.as_bytes()));
        }
    }
}
