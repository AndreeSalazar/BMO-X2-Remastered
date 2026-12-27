//! Synthetic host microbenchmark. Not network throughput.
use bmo_red_http::{h1, redz::Route};
use bmo_redz::{MAX_IMAGE, RustBridge, compile, encode};
use bmo_redz_http::Flow;
use std::{hint::black_box, time::Instant};
fn main() {
    let policy=compile("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 1 bytes 65536 ms 60000\n").unwrap();
    let key = policy.rules().next().unwrap().key;
    let mut image = [0; MAX_IMAGE];
    let n = encode(&policy, &mut image).unwrap();
    let route = Route {
        service: 7,
        method: b"GET",
        host: b"bmo.test",
        target: b"/health",
        max_body: 0,
    };
    let mut msg = b"GET /health HTTP/1.1\r\nHost: bmo.test\r\nX-Padding: ".to_vec();
    msg.extend(vec![b'a'; 4096]);
    msg.extend(b"\r\n\r\n");
    for piece in [1usize, 64, 512] {
        let mut times = Vec::new();
        let mut naive = Vec::new();
        let mut probes = 0;
        for _ in 0..41 {
            let mut bridge = RustBridge::load(&image[..n], &policy, 1, 0).unwrap();
            let mut buf = vec![0; 8192];
            let mut flow = Flow::open(&mut bridge, key, route, &mut buf, 0).unwrap();
            let start = Instant::now();
            for chunk in msg.chunks(piece) {
                black_box(flow.feed(black_box(chunk), 1, |r| r.consumed).unwrap());
            }
            times.push(start.elapsed().as_nanos());
            assert!(flow.is_closed());
            probes = flow.metrics().boundary_probes;
            let start = Instant::now();
            let mut seen = 0;
            for chunk in msg.chunks(piece) {
                seen += chunk.len();
                black_box(h1::request(black_box(&msg[..seen]))).ok();
            }
            naive.push(start.elapsed().as_nanos());
        }
        times.sort_unstable();
        naive.sort_unstable();
        println!(
            "{{\"fragment_bytes\":{piece},\"message_bytes\":{},\"samples\":41,\"boundary_probes\":{probes},\"flow_p50_ns\":{},\"flow_p95_ns\":{},\"reparse_p50_ns\":{},\"reparse_p95_ns\":{}}}",
            msg.len(),
            times[20],
            times[38],
            naive[20],
            naive[38]
        );
    }
}
