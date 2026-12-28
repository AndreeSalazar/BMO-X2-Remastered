//! Compact shared command reducer: no sockets, no allocation, no authority
//! to establish a route. Used by console and the small BMO terminal reader.
pub const ALIAS: &str = "youtube";
pub const MAX_COMMAND: usize = 96;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Command {
    View,
    Status,
    Allow,
    Block,
    Network,
    Permissions,
    Verify,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Origin {
    Owner(u64),
    Guardian(u64),
    TlsVerifier(u64),
    Network,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CommandError {
    Syntax,
    Site,
    Origin,
    Exhausted,
}
// Small bounds-checked comparator also links in the tiny CPL3 reader.
// No libc memcmp dependency and no out-of-bounds split operation.
#[inline(never)]
fn equal(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    for (x, y) in a.iter().zip(b) {
        if core::hint::black_box(*x) != *y {
            return false;
        }
    }
    true
}
fn prefix<'a>(input: &'a [u8], tag: &[u8]) -> Option<&'a [u8]> {
    if !equal(input.get(..tag.len())?, tag) {
        return None;
    }
    input.get(tag.len()..)
}
pub fn parse(input: &[u8]) -> Result<Command, CommandError> {
    if input.is_empty() || input.len() > MAX_COMMAND || input.iter().any(|b| *b < 32 || *b > 126) {
        return Err(CommandError::Syntax);
    }
    let Some(rest) = prefix(input, b"redz ") else {
        return Err(CommandError::Syntax);
    };
    if equal(rest, b"red") {
        return Ok(Command::Network);
    }
    if equal(rest, b"permisos") {
        return Ok(Command::Permissions);
    }
    if equal(rest, b"verificar") {
        return Ok(Command::Verify);
    }
    if equal(rest, b"revocar") {
        return Ok(Command::Block);
    }
    let (command, alias) = if let Some(v) = prefix(rest, b"ver ") {
        (Command::View, v)
    } else if let Some(v) = prefix(rest, b"estado ") {
        (Command::Status, v)
    } else if let Some(v) = prefix(rest, b"permitir ") {
        (Command::Allow, v)
    } else if let Some(v) = prefix(rest, b"bloquear ") {
        (Command::Block, v)
    } else {
        return Err(CommandError::Syntax);
    };
    if !equal(alias, ALIAS.as_bytes()) {
        return Err(CommandError::Site);
    }
    Ok(command)
}
pub fn parse_cells(cells: &[u16]) -> Result<Command, CommandError> {
    if cells.len() > MAX_COMMAND {
        return Err(CommandError::Syntax);
    }
    let mut data = [0u8; MAX_COMMAND];
    for (c, d) in cells.iter().zip(data.iter_mut()) {
        if *c > 127 {
            return Err(CommandError::Syntax);
        }
        *d = *c as u8;
    }
    parse(data.get(..cells.len()).ok_or(CommandError::Syntax)?)
}
pub fn apply(
    owner: u64,
    actor: Origin,
    approved: bool,
    epoch: u64,
    command: Command,
) -> Result<(bool, u64), CommandError> {
    if actor != Origin::Owner(owner) {
        return Err(CommandError::Origin);
    }
    let next = match command {
        Command::Allow => true,
        Command::Block => false,
        _ => approved,
    };
    if next == approved {
        Ok((approved, epoch))
    } else {
        Ok((next, epoch.checked_add(1).ok_or(CommandError::Exhausted)?))
    }
}
