//! Banco Windows/host. Sin afinidad y sin cambiar el invitado.
#![forbid(unsafe_code)]
#[path = "../../ring3/desktop/doom/frame_bands.rs"]
mod frame_bands;
use frame_bands::{HEIGHT, SRC_H, SRC_W, WIDTH, render_band};
use std::{env, fs, hint::black_box, io::{BufWriter, Write}, sync::Barrier, thread, time::Instant};

const WARMUP: usize = 16;
const SAMPLES: usize = 108;

fn render(source: &[u32], out: &mut [u32], lanes: usize) -> Vec<u128> {
    let mut samples = Vec::with_capacity(SAMPLES);
    if lanes == 1 {
        for i in 0..WARMUP + SAMPLES {
            let start = Instant::now();
            render_band(black_box(source), 0, black_box(&mut *out)).unwrap();
            let elapsed = start.elapsed();
            black_box(&mut *out);
            if i >= WARMUP { samples.push(elapsed.as_nanos()); }
        }
        return samples;
    }
    let go = Barrier::new(lanes + 1);
    let ready = Barrier::new(lanes + 1);
    let done = Barrier::new(lanes + 1);
    thread::scope(|scope| {
        let mut rest = out;
        for lane in 0..lanes {
            let top = lane * HEIGHT / lanes;
            let end = (lane + 1) * HEIGHT / lanes;
            let (owned, following) = rest.split_at_mut((end - top) * WIDTH);
            rest = following;
            let (go, done, ready) = (&go, &done, &ready);
            scope.spawn(move || {
                ready.wait();
                for _ in 0..WARMUP + SAMPLES {
                    go.wait();
                    render_band(black_box(source), top, black_box(&mut *owned)).unwrap();
                    black_box(&mut *owned);
                    done.wait();
                }
            });
        }
        assert!(rest.is_empty());
        ready.wait();
        for i in 0..WARMUP + SAMPLES {
            let start = Instant::now();
            go.wait();
            done.wait();
            let elapsed = start.elapsed();
            if i >= WARMUP { samples.push(elapsed.as_nanos()); }
        }
    });
    samples
}

fn run(round: usize, widths: [usize; 4], source: &[u32], folder: &std::path::Path) {
    for lanes in widths {
        let mut out = vec![u32::MAX; WIDTH * HEIGHT];
        let raw = render(source, &mut out, lanes);
        let file = fs::File::create(folder.join(format!("{round}-{lanes}.xrgb"))).unwrap();
        let mut file = BufWriter::new(file);
        for pixel in out { file.write_all(&pixel.to_le_bytes()).unwrap(); }
        file.flush().unwrap();
        let mut ordered = raw.clone();
        ordered.sort_unstable();
        let percentile = |p: usize| ordered[(p * ordered.len()).div_ceil(100) - 1];
        let samples = raw.iter().map(u128::to_string).collect::<Vec<_>>().join(",");
        println!("{{\"round\":{round},\"workers\":{lanes},\"p50_ns\":{},\"p99_ns\":{},\"samples_ns\":[{samples}]}}",
            percentile(50), percentile(99));
    }
}

fn main() {
    let mut args = env::args_os().skip(1);
    let input = fs::read(args.next().expect("XRGB input")).unwrap();
    let folder = std::path::PathBuf::from(args.next().expect("output directory"));
    assert!(args.next().is_none());
    let source: Vec<_> = input.chunks_exact(4)
        .map(|p| u32::from_le_bytes(p.try_into().unwrap())).collect();
    assert_eq!(input.len(), SRC_W * SRC_H * 4);
    assert_eq!(source.len(), SRC_W * SRC_H);
    run(1, [1,5,10,11], &source, &folder);
    run(2, [11,10,5,1], &source, &folder);
}
