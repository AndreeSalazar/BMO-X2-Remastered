//! Los mismos limites sirven al dibujo y al raton.
#![forbid(unsafe_code)]

pub const TOP: [(i16,i16); 4] = [(174,276),(284,403),(514,638),(654,790)];

pub fn top(x:i16,y:i16)->Option<u8> {
    if !(8..40).contains(&y) { return None; }
    TOP.iter().position(|&(a,b)| (a..b).contains(&x)).map(|i| i as u8)
}

pub fn dock(x:i16,y:i16)->Option<u8> {
    if !(529..569).contains(&y) || !(177..621).contains(&x) { return None; }
    let d = (x-177) as u16;
    if d%50>=44 { None } else { Some((d/50) as u8) }
}

pub fn close(x:i16,y:i16)->bool {
    (465..495).contains(&x) && (169..184).contains(&y)
}

pub fn hover(x:i16,y:i16,panel:u8,active:bool)->u8 {
    if panel==0 && active && close(x,y) { return 14; }
    if let Some(i)=top(x,y) { if i>=2 || panel==0 { return 10+i; } }
    dock(x,y).map_or(0, |i| i+1)
}
