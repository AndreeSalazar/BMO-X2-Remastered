//! Offline compiler/verifier CLI; never opens a socket.
#![forbid(unsafe_code)]
use bmo_redz::{MAX_IMAGE, compile, decode, encode};
use std::{
    env,
    fs::{File, OpenOptions},
    io::{Read, Write},
    path::Path,
};
fn read_bounded(path: &Path, max: usize) -> Result<Vec<u8>, String> {
    let f = File::open(path).map_err(|e| e.to_string())?;
    let mut b = Vec::new();
    f.take((max + 1) as u64)
        .read_to_end(&mut b)
        .map_err(|e| e.to_string())?;
    if b.len() > max {
        return Err("input exceeds bound".into());
    }
    Ok(b)
}
fn run() -> Result<(), String> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    match args.as_slice() {
        [cmd, src, dst] if cmd == "compile" => {
            let b = read_bounded(Path::new(src), 16_384)?;
            let source = std::str::from_utf8(&b).map_err(|e| e.to_string())?;
            let p = compile(source).map_err(|e| format!("line {}: {:?}", e.line, e.kind))?;
            let mut out = [0; MAX_IMAGE];
            let n = encode(&p, &mut out).map_err(|e| format!("{e:?}"))?;
            if decode(&out[..n]).map_err(|e| format!("{e:?}"))? != p {
                return Err("round-trip mismatch".into());
            }
            let mut f = OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(dst)
                .map_err(|e| e.to_string())?;
            f.write_all(&out[..n])
                .and_then(|()| f.sync_all())
                .map_err(|e| e.to_string())?;
            println!("REDZ v1: {} rules, {} bytes; declaration only", p.len(), n);
            Ok(())
        }
        [cmd, src] if cmd == "verify" => {
            let b = read_bounded(Path::new(src), MAX_IMAGE)?;
            let p = decode(&b).map_err(|e| format!("{e:?}"))?;
            println!("REDZ v1 valid: {} rules; no authority granted", p.len());
            Ok(())
        }
        _ => Err("usage: redzc compile input.redz output.rdz | redzc verify input.rdz".into()),
    }
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
