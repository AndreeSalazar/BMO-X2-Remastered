//! Espia de prueba local. El codigo real del cliente usa la puerta de la imagen.
#![forbid(unsafe_code)]

mod call {
    #[derive(Debug, PartialEq)]
    pub struct Reply(pub u64, pub u64, pub u64, pub u64);

    pub fn request(handle: u64, operation: u64, word: u64, selector: u64) -> Reply {
        Reply(selector, handle, operation, word)
    }
}

#[path = "../../ring3/drivers/contract.rs"]
mod contract;

use call::Reply;
use contract::{Cancellation, Interrupt, Publisher, Reset};

fn main() {
    let tx = Publisher(2);
    let cancel = Cancellation(3);
    let word = 0x8112_3344_5566_7788;
    assert_eq!(Interrupt(1).wait(), Reply(0, 1, 0, 0));
    assert_eq!(tx.send(word), Reply(1, 2, 1, word));
    assert_eq!(tx.space(false), Reply(0, 2, 0, 0));
    assert_eq!(tx.space(true), Reply(0, 2, 1, 0));
    assert_eq!(cancel.pending(), Reply(0, 3, 2, 0));
    assert_eq!(cancel.cancel(word), Reply(1, 3, 2, word));
    assert_eq!(Reset(4).finish(), Reply(1, 4, 3, 0));
}
