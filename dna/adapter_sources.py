"""Embedded for the Python-only portable update format."""

GO = r"""package main

import (
	"encoding/binary"
	"io"
	"math"
	"math/big"
	"os"
)

var le = binary.LittleEndian

func run(p []byte) (int64, byte) {
	if p[0] != 1 {
		return 0, 2
	}
	if p[1] == 3 && len(p) == 10 {
		n := int64(le.Uint64(p[2:]))
		if n < 0 {
			return 0, 2
		}
		return new(big.Int).Sqrt(big.NewInt(n)).Int64(), 0
	}
	if p[1] != 4 || len(p) < 9 || p[2] != 1 || p[3] != 1 || p[4] != 1 {
		return 0, 2
	}
	n := le.Uint32(p[5:])
	if n == 0 || n > 1000000 || len(p) != 9+int(n)*8 {
		return 0, 2
	}
	var sum int64
	for p = p[9:]; len(p) > 0; p = p[8:] {
		x := int64(le.Uint64(p))
		if (x > 0 && sum > math.MaxInt64-x) || (x < 0 && sum < math.MinInt64-x) {
			return 0, 1
		}
		sum += x
	}
	return sum, 0
}
func main() {
	for {
		var n uint32
		if binary.Read(os.Stdin, le, &n) != nil || n < 2 || n > 8000016 {
			return
		}
		p := make([]byte, n)
		if _, err := io.ReadFull(os.Stdin, p); err != nil {
			return
		}
		v, status := run(p)
		out := []byte{1, status}
		if status == 0 {
			out = le.AppendUint64(out, uint64(v))
		}
		if binary.Write(os.Stdout, le, uint32(len(out))) != nil {
			return
		}
		if _, err := os.Stdout.Write(out); err != nil {
			return
		}
	}
}
"""

RUST = r"""use std::{
    env,
    ffi::CStr,
    io::{Read, Write},
    process::{Child, Command, Stdio},
    sync::{mpsc::*, Mutex},
    thread,
    time::{Duration, Instant},
};

const LIMIT: usize = 8_000_016;
const IO: i32 = 3;
const PROTOCOL: i32 = 4;
const TIMEOUT: i32 = 5;
type Reply = Result<Vec<u8>, i32>;

struct Worker {
    child: Child,
    tx: Option<Sender<Vec<u8>>>,
    rx: Receiver<Reply>,
    thread: Option<thread::JoinHandle<()>>,
}

fn exchange(input: &mut impl Write, output: &mut impl Read, msg: &[u8]) -> Reply {
    input
        .write_all(&(msg.len() as u32).to_le_bytes())
        .and_then(|_| input.write_all(msg))
        .and_then(|_| input.flush())
        .map_err(|_| IO)?;
    let mut header = [0; 4];
    output.read_exact(&mut header).map_err(|_| IO)?;
    let size = u32::from_le_bytes(header) as usize;
    if !(2..=26).contains(&size) {
        return Err(PROTOCOL);
    }
    let mut buf = vec![0; size];
    output.read_exact(&mut buf).map_err(|_| IO)?;
    match buf[..] {
        [1, 0, ..] if size == if msg[1] == 2 { 26 } else { 10 } => Ok(buf),
        [1, code @ (1 | 2 | 6)] => Err(code as i32),
        _ => Err(PROTOCOL),
    }
}
impl Worker {
    fn start(python: bool) -> Result<Self, i32> {
        let mut cmd = if python {
            let mut c = Command::new(env!("DNA_PY"));
            c.args(["-I", "-u", env!("DNA_WORKER")]);
            c
        } else {
            Command::new(env!("DNA_GO"))
        };
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .map_err(|_| IO)?;
        let mut input = child.stdin.take().unwrap();
        let mut output = child.stdout.take().unwrap();
        let (tx, requests) = channel::<Vec<u8>>();
        let (replies, rx) = channel();
        let handle = thread::Builder::new()
            .spawn(move || {
                for msg in requests {
                    let result = exchange(&mut input, &mut output, &msg);
                    let failed = result.is_err();
                    if replies.send(result).is_err() || failed {
                        break;
                    }
                }
            })
            .map_err(|_| {
                let _ = child.kill();
                let _ = child.wait();
                IO
            })?;
        Ok(Self {
            child,
            tx: Some(tx),
            rx,
            thread: Some(handle),
        })
    }
    fn request(&self, msg: Vec<u8>) -> Reply {
        self.tx.as_ref().unwrap().send(msg).map_err(|_| IO)?;
        let ms = env::var("DNA_TIMEOUT_MS")
            .ok()
            .and_then(|s| s.parse().ok())
            .unwrap_or(30000u64)
            .clamp(1, 120000);
        self.rx
            .recv_timeout(Duration::from_millis(ms))
            .map_err(|e| match e {
                RecvTimeoutError::Timeout => TIMEOUT,
                _ => IO,
            })?
    }
}
impl Drop for Worker {
    fn drop(&mut self) {
        self.tx.take();
        let start = Instant::now();
        while matches!(self.child.try_wait(), Ok(None))
            && start.elapsed() < Duration::from_millis(500)
        {
            thread::sleep(Duration::from_millis(5))
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
        if let Some(h) = self.thread.take() {
            let _ = h.join();
        }
    }
}

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
static TOTALS: [AtomicU64; 5] = [const { AtomicU64::new(0) }; 5];
fn mark(index: usize, start: Instant) {
    TOTALS[index].fetch_add(start.elapsed().as_nanos() as u64, Relaxed);
}
static WORKERS: Mutex<[Option<Worker>; 2]> = Mutex::new([None, None]);

// Compiler-owned buffers are live for the duration of this synchronous call.
// No address is serialized. The compiler allocates three result words for op 2.
unsafe fn invoke(
    op: u8,
    a: i64,
    b: i64,
    c: i64,
    data: *const u8,
    len: usize,
    out: *mut i64,
) -> Result<(), i32> {
    let start = Instant::now();
    let mut msg = vec![1, op];
    let result = match op {
        5 => a.checked_add(b).ok_or(1)?,
        6 if a == 0 || a == 1 => 1 - a,
        7 => CStr::from_ptr(data.cast())
            .to_str()
            .map_err(|_| 2)?
            .chars()
            .count() as i64,
        1..=4 => {
            match op {
                1 | 2 => {
                    for x in [a, b, c] {
                        msg.extend(x.to_le_bytes())
                    }
                }
                3 => msg.extend(a.to_le_bytes()),
                _ => {
                    if !(1..=1000000).contains(&len) {
                        return Err(2);
                    }
                    // int64, rank one, contiguous, dimension
                    msg.extend([1, 1, 1]);
                    msg.extend((len as u32).to_le_bytes());
                    for x in std::slice::from_raw_parts(data.cast::<i64>(), len) {
                        msg.extend(x.to_le_bytes())
                    }
                }
            }
            if msg.len() > LIMIT {
                return Err(2);
            }
            mark(0, start);
            let mut workers = WORKERS.lock().map_err(|_| 6)?;
            let slot = &mut workers[usize::from(op > 2)];
            let cold = slot.is_none();
            if cold {
                let launch = Instant::now();
                *slot = Some(Worker::start(op <= 2)?);
                mark(1, launch);
            }
            let ipc = Instant::now();
            let reply = slot.as_ref().unwrap().request(msg)?;
            mark(if cold { 2 } else { 3 }, ipc);
            for (i, word) in reply[2..].chunks_exact(8).enumerate() {
                out.add(i)
                    .write(i64::from_le_bytes(word.try_into().unwrap()))
            }
            return Ok(());
        }
        _ => return Err(PROTOCOL),
    };
    out.write(result);
    mark(4, start);
    Ok(())
}
#[no_mangle]
pub unsafe extern "C" fn dna_call(
    op: u8,
    a: i64,
    b: i64,
    c: i64,
    data: *const u8,
    len: usize,
    out: *mut i64,
) -> i32 {
    match std::panic::catch_unwind(|| invoke(op, a, b, c, data, len, out)) {
        Ok(Ok(())) => 0,
        Ok(Err(code)) => code,
        Err(_) => 6,
    }
}
extern "C" {
    fn dna_entry() -> i32;
    static dna_error: i32;
    static dna_live: i64;
}
fn main() {
    let exit = unsafe { dna_entry() };
    let mut workers = WORKERS.lock().unwrap_or_else(|e| e.into_inner());
    for w in workers.iter_mut() {
        w.take();
    }
    if env::var_os("DNA_AUDIT").is_some() {
        eprintln!(
            "live={} workers={}",
            unsafe { dna_live },
            workers.iter().flatten().count()
        )
    }
    if env::var_os("DNA_TIMINGS").is_some() {
        eprintln!(
            "ns pack={} spawn={} first_rpc={} warm_rpc={} rust={}",
            TOTALS[0].load(Relaxed),
            TOTALS[1].load(Relaxed),
            TOTALS[2].load(Relaxed),
            TOTALS[3].load(Relaxed),
            TOTALS[4].load(Relaxed)
        );
    }
    let code = unsafe { dna_error };
    if code != 0 {
        let reason = match code {
            1 => "overflow",
            2 => "invalid input",
            3 => "worker IO",
            4 => "malformed IPC",
            5 => "deadline exceeded",
            6 => "adapter failure",
            _ => "DNA runtime check",
        };
        eprintln!("DNA error {code}: {reason}");
        std::process::exit(64 + code)
    }
    std::process::exit(exit)
}
"""
