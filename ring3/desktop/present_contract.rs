//! Entrega XRGB sincrona al buffer de composicion, no al scanout.
#![forbid(unsafe_code)]

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Grant {
    pub surface: u32,
    pub generation: u32,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Reject {
    Denied,
    Busy,
    Layout,
    Sequence,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Consumed {
    pub generation: u32,
    pub sequence: u64,
}

// Admission comun para el destino en memoria y la salida por filas.
// "valid_layout" lo calcula cada proveedor, nunca el cliente remoto.
pub fn admit(active: Grant, grant: Grant, sequence: u64, previous: u64,
             valid_layout: bool, busy: bool) -> Result<(), Reject> {
    if grant != active { return Err(Reject::Denied); }
    if sequence <= previous { return Err(Reject::Sequence); }
    if !valid_layout { return Err(Reject::Layout); }
    if busy { return Err(Reject::Busy); }
    Ok(())
}

pub struct Surface<'a> {
    grant: Grant,
    dst: &'a mut [u32],
    size: (usize, usize),
    sequence: u64,
    busy: bool,
}

fn area((w, h): (usize, usize)) -> Option<usize> {
    if w == 0 || h == 0 || w > 4096 || h > 4096 {
        None
    } else {
        Some(w * h)
    }
}

impl<'a> Surface<'a> {
    pub fn new(grant: Grant, dst: &'a mut [u32], size: (usize, usize)) -> Result<Self, Reject> {
        if grant.surface == 0 || grant.generation == 0 {
            return Err(Reject::Denied);
        }
        if area(size) != Some(dst.len()) {
            return Err(Reject::Layout);
        }
        Ok(Self { grant, dst, size, sequence: 0, busy: false })
    }

    // Solo lo decide el proveedor. No publica ni consume una secuencia.
    pub fn set_busy(&mut self, busy: bool) { self.busy = busy; }

    pub fn composed(&self) -> &[u32] { self.dst }

    // La API recibe pixeles mediante una vista ya concedida; Grant no es
    // el handle del kernel. En Ok el proveedor no conserva el origen.
    pub fn present(&mut self, grant: Grant, sequence: u64, src: &[u32],
                   size: (usize, usize)) -> Result<Consumed, Reject> {
        admit(self.grant,grant,sequence,self.sequence,area(size)==Some(src.len()),self.busy)?;
        let (w,h)=self.size;
        let (sw,sh)=size;
        for y in 0..h {
            let base=(y*sh/h)*sw;
            for x in 0..w {
                self.dst[y*w+x]=src[base+x*sw/w] & 0x00ff_ffff;
            }
        }
        self.sequence=sequence;
        Ok(Consumed { generation: grant.generation, sequence })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn consumes_without_holding_source() {
        let mut output=[0;4];
        let grant=Grant { surface: 3, generation: 5 };
        let mut surface=Surface::new(grant,&mut output,(2,2)).unwrap();
        let mut input=[0xff00_abcd;1];
        assert_eq!(surface.present(grant,1,&input,(1,1)),Ok(Consumed { generation:5, sequence:1 }));
        input[0]=1;
        assert_eq!(surface.composed(),[0xabcd;4]);
        assert_eq!(surface.present(grant,1,&input,(1,1)),Err(Reject::Sequence));
        surface.set_busy(true);
        assert_eq!(surface.present(grant,2,&input,(1,1)),Err(Reject::Busy));
        assert_eq!(surface.composed(),[0xabcd;4]);
        surface.set_busy(false);
        assert!(surface.present(grant,2,&input,(1,1)).is_ok());
        assert_eq!(surface.composed(),[1;4]);
    }
}
