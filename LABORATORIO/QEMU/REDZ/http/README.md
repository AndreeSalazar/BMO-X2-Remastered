# REDZ HTTP 0.1.0 / carril incremental

Estado HOST sin red real. [Matriz de reglas](RULES.md). Cada fragmento se cobra antes de copiar y analizar. Rust no_std safe, buffer prestado, una solicitud fija por flujo. Sin heap, chunked incremental ni pipeline. El cursor avanza una vez por candidato de frontera; codec comun valida head y mensaje. Dos parseos acotados como maximo. Error o EOF cierra y limpia bytes usados (no borrado criptografico). Ruta exacta tras mensaje completo, falta head canonico antes de cuerpo no vacio. El llamante es confiable; falta IPC, TLS, concurrencia, revocacion real de socket y DMA.

## Reproducir

```powershell
cargo test --manifest-path REDZ/http/Cargo.toml --locked --offline
cargo clippy --manifest-path REDZ/http/Cargo.toml --locked --offline --all-targets -- -D warnings
cargo build --manifest-path REDZ/http/Cargo.toml --locked --offline --lib --target x86_64-unknown-none --release
cargo run --manifest-path REDZ/http/Cargo.toml --locked --offline --release --example bench
```

Pruebas: todos los cortes GET/POST y byte a byte, cuota antes de copia, framing, ruta, truncamiento, caducidad, abandono. Bench sintetico HOST 4149 B, 41 muestras por fragmento, comparado con invocar parser completo para cada prefijo (sin cuota, no servidor alternativo). No mide red, NIC, Brave ni velocidad fisica. [Evidencia](../../Reports/redz-http-flow-host.json).
