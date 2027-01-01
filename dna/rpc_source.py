"""Native transport extension for projects with generated bindings."""

RPC = r"""use std::collections::HashSet;
use std::ffi::CString;
use std::sync::atomic::AtomicBool;

const MAX: usize = 8_000_016;
static DROP_ERROR: AtomicU64 = AtomicU64::new(0);
static NEXT: AtomicU64 = AtomicU64::new(1);
static CANCELLED: AtomicBool = AtomicBool::new(false);
static V2: Mutex<[Option<Worker>; 3]> = Mutex::new([None, None, None]);
// Strings may escape through ordinary DNA value returns. Intern them for the
// invocation with an explicit memory budget, then drop them after dna_entry.
static TEXT: Mutex<Option<(HashSet<CString>, usize)>> = Mutex::new(None);

fn exchange2(w: &mut impl Write, r: &mut impl Read, p: &[u8]) -> Reply {
    w.write_all(&(p.len() as u32).to_le_bytes())
        .and_then(|_| w.write_all(p))
        .and_then(|_| w.flush())
        .map_err(|_| IO)?;
    let mut h = [0; 4];
    r.read_exact(&mut h).map_err(|_| IO)?;
    let n = u32::from_le_bytes(h) as usize;
    if !(7..=MAX).contains(&n) {
        return Err(PROTOCOL);
    }
    let mut b = vec![0; n];
    r.read_exact(&mut b).map_err(|_| IO)?;
    if b[..5] != p[..5] {
        return Err(PROTOCOL);
    }
    if b[5] != 0 {
        if !matches!(b[5], 1 | 2 | 6) || b[6] != 0 || n > 4103 {
            return Err(PROTOCOL);
        }
        let message = std::str::from_utf8(&b[7..]).map_err(|_| PROTOCOL)?;
        eprintln!("foreign exception: {:?}", message);
        return Err(b[5] as i32);
    }
    Ok(b)
}
fn launch2(lang: usize) -> Result<Worker, i32> {
    // Rebinding can change numeric call IDs. Never start a newer worker
    // with an executable built against an older installation receipt.
    let receipt = env!("DNA_RECEIPT");
    let expected = include_bytes!(env!("DNA_RECEIPT"));
    if std::path::Path::new(receipt)
        .with_file_name("installing")
        .exists()
        || std::fs::metadata(receipt).map_err(|_| IO)?.len() != expected.len() as u64
        || std::fs::read(receipt).map_err(|_| IO)?.as_slice() != expected
    {
        eprintln!("DNA package installation changed; rebuild this program");
        return Err(PROTOCOL);
    }
    let mut cmd = match lang {
        0 => {
            let mut cmd = Command::new(env!("DNA_PY"));
            cmd.env("DNA_MAP_ROOT",std::env::temp_dir());
            cmd.args(["-I", "-u", env!("DNA_V2_PY")]);
            cmd
        }
        1 => Command::new(env!("DNA_V2_GO")),
        2 => Command::new(env!("DNA_V2_RS")),
        _ => return Err(PROTOCOL),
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
                let result = exchange2(&mut input, &mut output, &msg);
                let stop = result.is_err();
                if replies.send(result).is_err() || stop {
                    break;
                }
            }
        })
        .map_err(|_| {
            let _ = child.kill();
            let _ = child.wait();
            IO
        })?;
    Ok(Worker {
        child,
        tx: Some(tx),
        rx,
        thread: Some(handle),
    })
}
struct Files(Vec<std::path::PathBuf>);
impl Drop for Files {
    fn drop(&mut self) {
        for path in self.0.drain(..) {
            if std::fs::remove_file(&path).is_err(){
                if let Ok(mut paths)=RETIRED.lock(){ paths.push(path); }
            }
        }
    }
}
static RETIRED: Mutex<Vec<std::path::PathBuf>>=Mutex::new(Vec::new());
fn mapped_file(bytes:&[u8], files:&mut Files)->std::io::Result<String>{
    let name=format!("{}{}{}",std::process::id(),std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_nanos(),files.0.len());
    let path=std::env::temp_dir().join(&name);
    let mut opts=std::fs::OpenOptions::new();
    opts.create_new(true).write(true);
    #[cfg(unix)] {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut file=opts.open(&path)?;
    files.0.push(path);
    file.write_all(bytes)?;
    Ok(name)
}
unsafe fn pack(p: &mut Vec<u8>, arg: &[u64; 3], map:bool, files:&mut Files) -> Result<(), i32> {
    let [tag, value, len] = *arg;
    if p[0]==3 && matches!(tag,1..=3|5..=7) {
        let scalar=value.to_le_bytes();
        let bytes=if tag>=6 {
            if !(1..=1_000_000).contains(&len){return Err(2)}
            std::slice::from_raw_parts(value as *const u8,len as usize*8)
        } else {&scalar[..]};
        if p.len()+5+bytes.len()>MAX{return Err(2)}
        if map && tag>=6 && bytes.len()>=65536 {
            if let Ok(name)=mapped_file(bytes,files){
                p.push(tag as u8+128);
                p.extend((name.len() as u32).to_le_bytes());
                p.extend(name.as_bytes());
                if std::env::var_os("DNA_PROFILE").is_some(){eprintln!("mapped_bytes={}",bytes.len());}
                return Ok(())
            }
        }
        p.push(tag as u8);
        p.extend((bytes.len() as u32).to_le_bytes());
        p.extend(bytes);
        return Ok(())
    }
    let field = match tag {
        1 | 5 => (value as i64).to_string(),
        2 => f64::from_bits(value).to_string(),
        3 => (value != 0).to_string(),
        4 | 8..=11 => CStr::from_ptr(value as *const std::ffi::c_char)
            .to_str()
            .map_err(|_| 2)?
            .to_owned(),
        6 | 7 => {
            if len > 1000000 {
                return Err(2);
            }
            let mut s = String::from("[");
            for (i, &word) in std::slice::from_raw_parts(value as *const u64, len as usize)
                .iter()
                .enumerate()
            {
                if i != 0 {
                    s.push(',')
                }
                if tag == 6 {
                    s.push_str(&(word as i64).to_string())
                } else {
                    s.push_str(&f64::from_bits(word).to_string())
                }
                if s.len() > MAX {
                    return Err(2);
                }
            }
            s.push(']');
            s
        }
        _ => return Err(PROTOCOL),
    };
    if p.len() + 5 + field.len() > MAX {
        return Err(2);
    }
    p.push(tag as u8);
    p.extend((field.len() as u32).to_le_bytes());
    p.extend(field.as_bytes());
    Ok(())
}
fn intern(s: &str) -> Result<u64, i32> {
    let mut pool = TEXT.lock().map_err(|_| 6)?;
    let (texts, size) = pool.get_or_insert_with(|| (HashSet::new(), 0));
    let text = CString::new(s).map_err(|_| PROTOCOL)?;
    if let Some(old) = texts.get(&text) {
        return Ok(old.as_ptr() as u64);
    }
    *size += s.len() + 32;
    if *size > 16 * 1024 * 1024 {
        return Err(2);
    }
    let ptr = text.as_ptr() as u64;
    texts.insert(text);
    Ok(ptr)
}
// Parse the entire payload before acquiring an owner. calloc/free use the
// same C allocator as ordinary DNA heap arrays on the host.
extern "C" {
    fn calloc(count: usize, size: usize) -> *mut u64;
}
unsafe fn copy_array(s: &str, tag: u32, out: *mut u64) -> Result<(), i32> {
    let body = s
        .strip_prefix('[')
        .and_then(|b| b.strip_suffix(']'))
        .ok_or(PROTOCOL)?;
    let mut values = Vec::new();
    for field in body.split(',') {
        if values.len() == 1_000_000 {
            return Err(2);
        }
        let value = if tag == 6 {
            field.parse::<i64>().map_err(|_| PROTOCOL)? as u64
        } else {
            let x = field.parse::<f64>().map_err(|_| PROTOCOL)?;
            if !x.is_finite() {
                return Err(1);
            }
            x.to_bits()
        };
        values.push(value);
    }
    let buf = calloc(values.len(), 8);
    if buf.is_null() {
        return Err(7);
    }
    std::ptr::copy_nonoverlapping(values.as_ptr(), buf, values.len());
    out.write(buf as u64);
    out.add(1).write(values.len() as u64);
    Ok(())
}
unsafe fn rpc(
    lang: usize,
    op: u32,
    n: usize,
    argv: *const [u64; 3],
    tag: u32,
    out: *mut u64,
) -> Result<(), i32> {
    if CANCELLED.load(Relaxed) {
        return Err(IO);
    }
    let start = Instant::now();
    if n > 32 || op > 65535 || lang > 2 {
        return Err(PROTOCOL);
    }
    let id = NEXT.fetch_add(1, Relaxed);
    if id > u32::MAX as u64 {
        return Err(PROTOCOL);
    }
    let binary=lang==0 && cfg!(target_endian="little") && env!("DNA_PROTOCOL")=="3"
        && std::env::var("DNA_IPC").as_deref()!=Ok("2");
    let map=binary && std::env::var("DNA_MAP").as_deref()==Ok("1")
        && env!("DNA_MAPPED_OPS").split(',').any(|s|s.parse::<u32>()==Ok(op));
    let mut files=Files(Vec::new());
    let mut p = vec![if binary {3} else {2}];
    p.extend((id as u32).to_le_bytes());
    p.extend((op as u16).to_le_bytes());
    if n > 0 {
        for arg in std::slice::from_raw_parts(argv, n) {
            pack(&mut p, arg,map,&mut files)?
        }
    }
    mark(0, start);
    let mut workers = V2.lock().map_err(|_| 6)?;
    let slot = &mut workers[lang];
    let cold = slot.is_none();
    if cold {
        let launch = Instant::now();
        *slot = Some(launch2(lang)?);
        mark(1, launch)
    }
    let ipc = Instant::now();
    let b = slot.as_ref().unwrap().request(p)?;
    mark(if cold { 2 } else { 3 }, ipc);
    if b[6] as u32 != tag {
        return Err(PROTOCOL);
    }
    if binary && matches!(tag,1..=3|5..=7) {
        let data=&b[7..];
        if data.is_empty() || data.len()%8!=0 || data.len()>8_000_000 || (tag<6 && data.len()!=8) {
            return Err(PROTOCOL)
        }
        if matches!(tag,2|7) && data.chunks_exact(8).any(|s|!f64::from_le_bytes(s.try_into().unwrap()).is_finite()){
            return Err(1)
        }
        if tag>=6 {
            let ptr=calloc(data.len()/8,8);
            if ptr.is_null(){return Err(7)}
            std::ptr::copy_nonoverlapping(data.as_ptr(),ptr.cast::<u8>(),data.len());
            out.write(ptr as u64);
            out.add(1).write((data.len()/8) as u64);
        } else {
            let v=u64::from_le_bytes(data.try_into().unwrap());
            if tag==3 && v>1 || tag==5 && (v as i64)<=0{return Err(PROTOCOL)}
            out.write(v);
        }
        return Ok(())
    }
    let s = std::str::from_utf8(&b[7..]).map_err(|_| PROTOCOL)?;
    let word = match tag {
        0 if s.is_empty() => return Ok(()),
        1 => s.parse::<i64>().map_err(|_| PROTOCOL)? as u64,
        2 => {
            let f = s.parse::<f64>().map_err(|_| PROTOCOL)?;
            if !f.is_finite() {
                return Err(1);
            }
            f.to_bits()
        }
        3 => s.parse::<bool>().map_err(|_| PROTOCOL)? as u64,
        6 | 7 => return copy_array(s, tag, out),
        4 | 8..=11 => intern(s)?,
        5 => s.parse::<i64>().ok().filter(|x| *x > 0).ok_or(PROTOCOL)? as u64,
        _ => return Err(PROTOCOL),
    };
    out.write(word);
    Ok(())
}
#[no_mangle]
pub unsafe extern "C" fn dna_rpc(
    lang: usize,
    op: u32,
    n: usize,
    argv: *const [u64; 3],
    tag: u32,
    out: *mut u64,
) -> i32 {
    let code = match std::panic::catch_unwind(|| rpc(lang, op, n, argv, tag, out)) {
        Ok(Ok(())) => 0,
        Ok(Err(e)) => e,
        Err(_) => 6,
    };
    if code != 0 {
        eprintln!("DNA worker {} operation {} failed (status {})",lang,op,code);
        CANCELLED.store(true, Relaxed)
    }
    code
}
#[no_mangle]
pub unsafe extern "C" fn dna_drop(lang: usize, id: u64) {
    let arg = [5, id, 0];
    let status = dna_rpc(lang, 0, 1, &arg, 0, std::ptr::null_mut());
    if status != 0 {
        let _ = DROP_ERROR.compare_exchange(0, status as u64, Relaxed, Relaxed);
    }
}
#[no_mangle]
pub extern "C" fn dna_end(status: i32) -> i32 {
    let shutdown = std::panic::catch_unwind(shutdown2);
    if status != 0 {
        status
    } else if shutdown.is_err() {
        6
    } else {
        DROP_ERROR.load(Relaxed) as i32
    }
}
fn shutdown2() {
    for slot in V2.lock().unwrap_or_else(|e| e.into_inner()).iter_mut() {
        slot.take();
    }
    for path in RETIRED.lock().unwrap_or_else(|e|e.into_inner()).drain(..){
        let _=std::fs::remove_file(path);
    }
    TEXT.lock().unwrap_or_else(|e| e.into_inner()).take();
}
"""
