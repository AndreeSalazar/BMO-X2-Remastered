mod driver;
use std::env;
use std::error::Error;
use std::ffi::OsString;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::{self, Command};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::Deserialize;

#[derive(Deserialize)]
struct Manifest {
    assembler: String,
    modules: Vec<Module>,
}

#[derive(Deserialize)]
struct Module {
    id: String,
    profile: String,
    source: PathBuf,
}

fn checked(command: &mut Command) -> io::Result<()> {
    println!("{command:?}");
    let status = command.status()?;
    if !status.success() {
        return Err(io::Error::other(format!(
            "{command:?} termino con {status}"
        )));
    }
    Ok(())
}

fn verifier(python: &OsString) -> Command {
    let mut command = Command::new(python);
    command.args(["-B", "tools/verify.py"]);
    command
}

fn run() -> Result<(), Box<dyn Error>> {
    if env::args_os().nth(1).as_deref() == Some(std::ffi::OsStr::new("check-driver")) {
        let [path]: [OsString; 1] = env::args_os()
            .skip(2)
            .collect::<Vec<_>>()
            .try_into()
            .map_err(|_| "uso: bmo-host check-driver <contrato>")?;
        return driver::review(Path::new(&path));
    }
    let [nasm, python]: [OsString; 2] = env::args_os()
        .skip(1)
        .collect::<Vec<_>>()
        .try_into()
        .map_err(|_| "uso: bmo-host <nasm> <python> desde la raiz del proyecto")?;
    let manifest: Manifest = serde_json::from_slice(&fs::read("kernel/manifest.json")?)?;
    let nasm_version = Command::new(&nasm).arg("-v").output()?;
    let version = String::from_utf8(nasm_version.stdout)?;
    let release = version
        .strip_prefix("NASM version ")
        .and_then(|suffix| suffix.split_whitespace().next());
    if !nasm_version.status.success()
        || release != Some("3.02")
        || manifest.assembler != "NASM 3.02"
    {
        return Err(format!(
            "se requiere {}; NASM informo {version:?}",
            manifest.assembler
        )
        .into());
    }
    print!("{version}");
    checked(Command::new(&python).arg("--version"))?;
    checked(Command::new(&python).args([
        "-B",
        "-c",
        "import capstone; print(capstone.__version__)",
    ]))?;
    checked(verifier(&python).arg("--self-test"))?;
    checked(verifier(&python).arg("--check-manifest"))?;

    let run_id = format!(
        "run-{}-{}",
        process::id(),
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos()
    );
    let host_dir = Path::new("build/host");
    fs::create_dir_all(host_dir)?;
    let run_dir = host_dir.join(run_id);
    fs::create_dir(&run_dir)?;
    println!("Artefactos en {}", run_dir.display());
    for module in manifest
        .modules
        .into_iter()
        .filter(|module| module.profile == "flat")
    {
        let binary = run_dir.join(format!("{}.bin", module.id));
        let dependencies = run_dir.join(format!("{}.d", module.id));
        checked(
            Command::new(&nasm)
                .args(["-Wall", "-Werror", "-f", "bin", "-I", "kernel/", "-MT"])
                .arg(module.id)
                .arg("-MD")
                .arg(dependencies)
                .arg("-o")
                .arg(binary)
                .arg(module.source),
        )?;
    }
    checked(
        verifier(&python)
            .args(["--profile", "flat", "--run-dir"])
            .arg(run_dir),
    )?;
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("RED HOST: {error}");
        process::exit(1);
    }
}
