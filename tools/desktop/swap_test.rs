//! Banco del intercambio local. Ninguna de las dos reservas entra en QEMU.
#![forbid(unsafe_code)]

use swap::{Pair, Error, damage::{Damage, HEIGHT}};

fn rows(plan: Damage) -> Vec<u16> {
    let mut result = Vec::new();
    let count = plan.submit(|y| { result.push(y); Ok::<_, ()>(()) }).unwrap();
    assert_eq!(count as usize,result.len());
    assert!(result.windows(2).all(|p| p[0]<p[1]));
    assert!(result.iter().all(|y| *y<HEIGHT));
    result
}

#[test]
fn bands() {
    assert!(rows(Damage::tile(0)).is_empty());
    assert_eq!(rows(Damage::tile(1<<32)),(184..344).collect::<Vec<_>>());
    assert_eq!(rows(Damage::tile(0x80000001)),(184..344).collect::<Vec<_>>());
    for bit in 0..32 {
        let start = 184+bit*5;
        assert_eq!(rows(Damage::tile(1<<bit)),(start..start+5).collect::<Vec<_>>());
    }
    assert_eq!(rows(Damage::PANEL).len(),222);
    assert_eq!(rows(Damage::APP).len(),220);
    for y in 0..600i16 {
        for z in [0,16,167,y,(y+1).min(599),490,569,599] {
            let cursor = rows(Damage::cursor(y,z));
            let expected = (0..HEIGHT).filter(|r| r.wrapping_sub(y as u16)<16 ||
                                                 r.wrapping_sub(z as u16)<16).collect::<Vec<_>>();
            assert_eq!(cursor,expected);
            let changed = rows(Damage::switch(y,z,true));
            assert!((17..31).chain(48..491).chain(497..569).chain(cursor)
                    .all(|row| changed.binary_search(&row).is_ok()));
        }
    }
}

#[test]
fn publish_cancel_retry() {
    let mut a = vec![[7;800];600];
    let mut b = vec![[99;800];600];
    assert!(matches!(Pair::new(&mut a,&mut b[..599]),Err(Error::Size)));
    let mut pair = Pair::new(&mut a,&mut b).unwrap();
    let old = pair.visible().as_ptr();
    assert_eq!(pair.prepare(Damage::NONE,|_,_| panic!()),Err(Error::Empty));
    assert_eq!(pair.prepare(Damage::FULL,|y,r| { r.fill(1); y!=300 }),Err(Error::Draw));
    assert_eq!(pair.finish(1,true),Err(Error::Stale));
    assert!(pair.visible().iter().flatten().all(|&v| v==7));
    let one = pair.prepare(Damage::tile(1),|_,r| { r.fill(2); true }).unwrap();
    assert_eq!(pair.prepare(Damage::APP,|_,_| panic!()),Err(Error::Busy));
    assert_eq!(pair.visible().as_ptr(),old);
    pair.finish(one,false).unwrap();
    let two = pair.prepare(Damage::cursor(599,599),|_,r| { r.fill(3); true }).unwrap();
    assert_eq!(pair.finish(one,true),Err(Error::Stale));
    assert!(pair.visible().iter().flatten().all(|&v| v==7));
    pair.finish(two,true).unwrap();
    assert_ne!(pair.visible().as_ptr(),old);
    assert_eq!(pair.finish(two,true),Err(Error::Stale));
    let three = pair.prepare(Damage::PANEL,|_,r| { r.fill(4); true }).unwrap();
    assert_eq!(pair.visible()[184],[7;800]);
    pair.finish(three,true).unwrap();
    assert_eq!(pair.visible().as_ptr(),old);
    for (y,line) in pair.visible().iter().enumerate() {
        let expected = if y==599 {3} else if (17..31).contains(&y)||(167..375).contains(&y) {4} else {7};
        assert_eq!(*line,[expected;800]);
    }
}
