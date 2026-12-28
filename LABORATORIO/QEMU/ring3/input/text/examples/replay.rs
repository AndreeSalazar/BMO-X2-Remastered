//! Destino de prueba: leer palabras del contrato USB e imprimir texto.
use bmo_ring3_text::{Edit, Layout, TextEvent, TextInput};
use std::io::{self, BufRead, Write};

fn main() -> io::Result<()> {
    let mut input = TextInput::new(Layout::LatinAmerican);
    let mut text = String::new();
    input.focus(true);
    for line in io::stdin().lock().lines() {
        let line = line?;
        let word = u64::from_str_radix(line.trim(), 16)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        input.word(word, |event| match event {
            TextEvent::Insert(ch) => text.push(ch),
            TextEvent::Edit {
                key: Edit::Backspace,
                ..
            } => {
                text.pop();
            }
            TextEvent::Edit {
                key: Edit::Enter, ..
            } => text.push('\n'),
            TextEvent::Edit { key: Edit::Tab, .. } => text.push('\t'),
            _ => {}
        });
    }
    io::stdout().write_all(text.as_bytes())
}
