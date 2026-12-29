//! A small D-Bus server on the session bus, written with std only.
//!
//! It owns a few well-known names that desktop tools look for:
//! - `org.freedesktop.ScreenSaver` (Lock, GetActive, SimulateUserActivity)
//! - `org.gnome.Shell.Screenshot` (Screenshot, PickColor)
//! - `org.gnome.Mutter.DisplayConfig` (GetCurrentState, ApplyMonitorsConfig)
//! - `org.a11y.Bus` (GetAddress, org.a11y.Status properties)
//! - `org.freedesktop.locale1` (read-only keyboard layout properties)

use std::io::{self, Read, Write};
use std::os::unix::net::UnixStream;
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use smithay::reexports::calloop::channel::Sender;

use crate::ipc::protocol::{Response, ScreenshotTarget};
use crate::state::{AsciiWm, PickKind, PickOutcome};

const METHOD_CALL: u8 = 1;
const METHOD_RETURN: u8 = 2;
const ERROR: u8 = 3;
const SIGNAL: u8 = 4;

const NAMES: &[&str] = &[
    "org.freedesktop.ScreenSaver",
    "org.gnome.Shell.Screenshot",
    "org.gnome.Mutter.DisplayConfig",
    "org.a11y.Bus",
    "org.freedesktop.locale1",
];

const MAX_MESSAGE: usize = 64 << 20;

/// A D-Bus value. The signature travels with the request or is fixed by the interface.
#[derive(Debug, Clone, PartialEq)]
pub enum Value {
    Bool(bool),
    I32(i32),
    U32(u32),
    U64(u64),
    F64(f64),
    Str(String),
    ObjectPath(String),
    Signature(String),
    Array(Vec<Value>),
    Dict(Vec<(Value, Value)>),
    Struct(Vec<Value>),
    Variant(String, Box<Value>),
}

#[derive(Debug, Clone)]
pub struct Message {
    pub msg_type: u8,
    pub serial: u32,
    pub path: Option<String>,
    pub interface: Option<String>,
    pub member: Option<String>,
    pub destination: Option<String>,
    pub sender: Option<String>,
    pub reply_serial: Option<u32>,
    pub signature: String,
    pub body: Vec<Value>,
}

/// A method call handed to the compositor thread, with the connection to answer on.
pub struct DbRequest {
    pub call: Message,
    pub conn: DbusConnection,
}

struct Writer {
    stream: UnixStream,
}

#[derive(Clone)]
pub struct DbusConnection {
    writer: Arc<Mutex<Writer>>,
    serial: Arc<AtomicU32>,
    address: Arc<String>,
}

impl DbusConnection {
    pub fn address(&self) -> &str {
        &self.address
    }

    fn next_serial(&self) -> u32 {
        let serial = self.serial.fetch_add(1, Ordering::Relaxed);
        if serial == 0 {
            self.serial.fetch_add(1, Ordering::Relaxed)
        } else {
            serial
        }
    }

    fn send(
        &self,
        msg_type: u8,
        serial: u32,
        fields: &[(u8, Value)],
        body_sig: &str,
        body: &[Value],
    ) -> io::Result<()> {
        let bytes = build_message(msg_type, serial, fields, body_sig, body)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidInput, e))?;
        let mut writer = self.writer.lock().unwrap();
        writer.stream.write_all(&bytes)?;
        writer.stream.flush()
    }

    pub fn reply(&self, call: &Message, body_sig: &str, body: &[Value]) {
        let serial = self.next_serial();
        let mut fields = vec![(5u8, Value::U32(call.serial))];
        if let Some(sender) = &call.sender {
            fields.push((6, Value::Str(sender.clone())));
        }
        if !body_sig.is_empty() {
            fields.push((8, Value::Signature(body_sig.to_string())));
        }
        if let Err(e) = self.send(METHOD_RETURN, serial, &fields, body_sig, body) {
            tracing::warn!("D-Bus: reply failed: {e}");
        }
    }

    pub fn reply_error(&self, call: &Message, name: &str, text: &str) {
        let serial = self.next_serial();
        let mut fields = vec![
            (4u8, Value::Str(name.to_string())),
            (5, Value::U32(call.serial)),
            (8, Value::Signature("s".to_string())),
        ];
        if let Some(sender) = &call.sender {
            fields.push((6, Value::Str(sender.clone())));
        }
        let body = [Value::Str(text.to_string())];
        if let Err(e) = self.send(ERROR, serial, &fields, "s", &body) {
            tracing::warn!("D-Bus: error reply failed: {e}");
        }
    }

    pub fn emit_signal(&self, path: &str, iface: &str, member: &str, sig: &str, body: &[Value]) {
        let serial = self.next_serial();
        let mut fields = vec![
            (1u8, Value::ObjectPath(path.to_string())),
            (2, Value::Str(iface.to_string())),
            (3, Value::Str(member.to_string())),
        ];
        if !sig.is_empty() {
            fields.push((8, Value::Signature(sig.to_string())));
        }
        if let Err(e) = self.send(SIGNAL, serial, &fields, sig, body) {
            tracing::warn!("D-Bus: signal {iface}.{member} failed: {e}");
        }
    }

    pub fn properties_changed(&self, path: &str, iface: &str, changed: Vec<(&str, Value)>) {
        let dict: Vec<(Value, Value)> = changed
            .into_iter()
            .map(|(name, value)| {
                let sig = value_sig(&value);
                (
                    Value::Str(name.to_string()),
                    Value::Variant(sig, Box::new(value)),
                )
            })
            .collect();
        let body = [
            Value::Str(iface.to_string()),
            Value::Dict(dict),
            Value::Array(Vec::new()),
        ];
        self.emit_signal(
            path,
            "org.freedesktop.DBus.Properties",
            "PropertiesChanged",
            "sa{sv}as",
            &body,
        );
    }
}

pub fn emit_active_changed(state: &AsciiWm, active: bool) {
    if let Some(conn) = &state.dbus {
        conn.emit_signal(
            "/org/freedesktop/ScreenSaver",
            "org.freedesktop.ScreenSaver",
            "ActiveChanged",
            "b",
            &[Value::Bool(active)],
        );
    }
}

fn value_sig(value: &Value) -> String {
    match value {
        Value::Bool(_) => "b".into(),
        Value::I32(_) => "i".into(),
        Value::U32(_) => "u".into(),
        Value::U64(_) => "t".into(),
        Value::F64(_) => "d".into(),
        Value::Str(_) => "s".into(),
        Value::ObjectPath(_) => "o".into(),
        Value::Signature(_) => "g".into(),
        Value::Array(items) => match items.first() {
            Some(first) => format!("a{}", value_sig(first)),
            None => "av".into(),
        },
        Value::Dict(_) => "a{sv}".into(),
        Value::Struct(fields) => {
            let inner: String = fields.iter().map(value_sig).collect();
            format!("({inner})")
        }
        Value::Variant(sig, _) => sig.clone(),
    }
}

/// Connect to the session bus, own our names and start the reader thread.
pub fn start(tx: Sender<DbRequest>) -> Option<DbusConnection> {
    let address = bus_address()?;
    start_with_address(&address, tx)
}

pub(crate) fn start_with_address(address: &str, tx: Sender<DbRequest>) -> Option<DbusConnection> {
    let address = address.to_string();
    let stream = connect_bus(&address).ok()?;
    stream.set_read_timeout(None).ok();
    let write_half = stream.try_clone().ok()?;
    let mut reader = stream;

    let uid = unsafe { libc::getuid() };
    if let Err(e) = authenticate(&mut reader, uid) {
        tracing::warn!("D-Bus: authentication failed: {e}");
        return None;
    }

    let hello = build_message(
        METHOD_CALL,
        1,
        &[
            (1, Value::ObjectPath("/org/freedesktop/DBus".into())),
            (2, Value::Str("org.freedesktop.DBus".into())),
            (3, Value::Str("Hello".into())),
            (6, Value::Str("org.freedesktop.DBus".into())),
        ],
        "",
        &[],
    )
    .ok()?;
    if let Err(e) = reader.write_all(&hello) {
        tracing::warn!("D-Bus: Hello failed: {e}");
        return None;
    }
    let mut unique = String::new();
    for _ in 0..8 {
        let Some(msg) = read_message(&mut reader).ok()? else {
            return None;
        };
        if msg.msg_type == METHOD_RETURN && msg.reply_serial == Some(1) {
            if let Some(Value::Str(name)) = msg.body.first() {
                unique = name.clone();
            }
            break;
        }
        if msg.msg_type == ERROR && msg.reply_serial == Some(1) {
            tracing::warn!("D-Bus: Hello refused: {:?}", msg.body);
            return None;
        }
    }
    if unique.is_empty() {
        tracing::warn!("D-Bus: no unique name from the bus");
        return None;
    }

    let conn = DbusConnection {
        writer: Arc::new(Mutex::new(Writer {
            stream: write_half,
        })),
        serial: Arc::new(AtomicU32::new(2)),
        address: Arc::new(address),
    };

    for (i, name) in NAMES.iter().enumerate() {
        let serial = 10 + i as u32;
        let request = build_message(
            METHOD_CALL,
            serial,
            &[
                (1, Value::ObjectPath("/org/freedesktop/DBus".into())),
                (2, Value::Str("org.freedesktop.DBus".into())),
                (3, Value::Str("RequestName".into())),
                (6, Value::Str("org.freedesktop.DBus".into())),
                (8, Value::Signature("su".into())),
            ],
            "su",
            &[Value::Str((*name).into()), Value::U32(0x4)],
        );
        if let Ok(bytes) = request
            && let Err(e) = conn.writer.lock().unwrap().stream.write_all(&bytes)
        {
            tracing::warn!("D-Bus: RequestName {name} failed: {e}");
        }
    }

    let thread_conn = conn.clone();
    std::thread::Builder::new()
        .name("asciiwm-dbus".into())
        .spawn(move || {
            loop {
                let msg = match read_message(&mut reader) {
                    Ok(Some(msg)) => msg,
                    Ok(None) => break,
                    Err(e) => {
                        tracing::debug!("D-Bus: read stopped: {e}");
                        break;
                    }
                };
                if msg.msg_type == METHOD_CALL {
                    let request = DbRequest {
                        call: msg,
                        conn: thread_conn.clone(),
                    };
                    if tx.send(request).is_err() {
                        break;
                    }
                }
            }
        })
        .ok()?;
    tracing::info!("D-Bus: session bus services started");
    Some(conn)
}

fn bus_address() -> Option<String> {
    if let Ok(address) = std::env::var("DBUS_SESSION_BUS_ADDRESS")
        && !address.is_empty()
    {
        return Some(address);
    }
    let runtime = std::env::var_os("XDG_RUNTIME_DIR")?;
    let path = std::path::Path::new(&runtime).join("bus");
    path.exists().then(|| format!("unix:path={}", path.display()))
}

fn connect_bus(address: &str) -> io::Result<UnixStream> {
    for part in address.split(';') {
        let Some(rest) = part.strip_prefix("unix:") else {
            continue;
        };
        for param in rest.split(',') {
            if let Some(path) = param.strip_prefix("path=") {
                let path = percent_decode(path);
                return UnixStream::connect(path);
            }
        }
    }
    Err(io::Error::new(
        io::ErrorKind::NotFound,
        "no unix:path= in DBUS_SESSION_BUS_ADDRESS",
    ))
}

fn percent_decode(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Ok(byte) = u8::from_str_radix(&input[i + 1..i + 3], 16) {
                out.push(byte);
                i += 3;
                continue;
            }
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn authenticate(stream: &mut UnixStream, uid: u32) -> io::Result<()> {
    let hex_uid: String = format!("{uid}")
        .bytes()
        .map(|b| format!("{b:02x}"))
        .collect();
    let auth = format!("\0AUTH EXTERNAL {hex_uid}\r\n");
    stream.write_all(auth.as_bytes())?;
    stream.flush()?;
    let mut line = Vec::new();
    let mut byte = [0u8; 1];
    loop {
        stream.read_exact(&mut byte)?;
        line.push(byte[0]);
        if line.ends_with(b"\r\n") {
            break;
        }
        if line.len() > 4096 {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "auth line too long"));
        }
    }
    if !line.starts_with(b"OK ") {
        return Err(io::Error::new(
            io::ErrorKind::PermissionDenied,
            String::from_utf8_lossy(&line).trim().to_string(),
        ));
    }
    stream.write_all(b"BEGIN\r\n")?;
    stream.flush()
}

// --- wire format ---------------------------------------------------------

fn align_up(n: usize, align: usize) -> usize {
    n.div_ceil(align) * align
}

fn align(buf: &mut Vec<u8>, n: usize) {
    let target = align_up(buf.len(), n);
    buf.resize(target, 0);
}

fn read_align(pos: &mut usize, n: usize) {
    *pos = align_up(*pos, n);
}

fn type_align(sig: &str) -> usize {
    match sig.as_bytes().first() {
        Some(b'y') | Some(b'b') | Some(b'g') | Some(b'v') => 1,
        Some(b'n') | Some(b'q') => 2,
        Some(b'i') | Some(b'u') | Some(b's') | Some(b'o') | Some(b'a') | Some(b'h') => 4,
        _ => 8,
    }
}

fn push_u32(buf: &mut Vec<u8>, v: u32) {
    buf.extend_from_slice(&v.to_le_bytes());
}

fn put_string(buf: &mut Vec<u8>, s: &str) {
    align(buf, 4);
    push_u32(buf, s.len() as u32);
    buf.extend_from_slice(s.as_bytes());
    buf.push(0);
}

fn put_signature(buf: &mut Vec<u8>, s: &str) {
    buf.push(s.len() as u8);
    buf.extend_from_slice(s.as_bytes());
    buf.push(0);
}

fn build_message(
    msg_type: u8,
    serial: u32,
    fields: &[(u8, Value)],
    body_sig: &str,
    body: &[Value],
) -> Result<Vec<u8>, String> {
    let mut buf = Vec::with_capacity(256);
    buf.push(b'l');
    buf.push(msg_type);
    buf.push(0);
    buf.push(1);
    push_u32(&mut buf, 0);
    push_u32(&mut buf, serial);

    align(&mut buf, 4);
    let fields_len_pos = buf.len();
    push_u32(&mut buf, 0);
    let fields_start = buf.len();
    for (code, value) in fields {
        align(&mut buf, 8);
        buf.push(*code);
        let sig = value_sig(value);
        put_signature(&mut buf, &sig);
        encode_value(&mut buf, &sig, value)?;
    }
    let fields_len = (buf.len() - fields_start) as u32;
    buf[fields_len_pos..fields_len_pos + 4].copy_from_slice(&fields_len.to_le_bytes());

    align(&mut buf, 8);
    let body_start = buf.len();
    let sigs = split_signature(body_sig)?;
    if sigs.len() != body.len() {
        return Err(format!(
            "body has {} values but signature '{body_sig}' has {}",
            body.len(),
            sigs.len()
        ));
    }
    for (sig, value) in sigs.iter().zip(body.iter()) {
        encode_value(&mut buf, sig, value)?;
    }
    let body_len = (buf.len() - body_start) as u32;
    buf[4..8].copy_from_slice(&body_len.to_le_bytes());
    Ok(buf)
}

fn encode_value(buf: &mut Vec<u8>, sig: &str, value: &Value) -> Result<(), String> {
    let first = *sig.as_bytes().first().ok_or("empty signature")?;
    match (first, value) {
        (b'y', Value::U32(v)) => buf.push(*v as u8),
        (b'b', Value::Bool(v)) => {
            align(buf, 4);
            push_u32(buf, u32::from(*v));
        }
        (b'i', Value::I32(v)) => {
            align(buf, 4);
            buf.extend_from_slice(&v.to_le_bytes());
        }
        (b'u', Value::U32(v)) => {
            align(buf, 4);
            push_u32(buf, *v);
        }
        (b't', Value::U64(v)) => {
            align(buf, 8);
            buf.extend_from_slice(&v.to_le_bytes());
        }
        (b'd', Value::F64(v)) => {
            align(buf, 8);
            buf.extend_from_slice(&v.to_bits().to_le_bytes());
        }
        (b's', Value::Str(s)) => put_string(buf, s),
        (b'o', Value::ObjectPath(s)) => put_string(buf, s),
        (b'g', Value::Signature(s)) => put_signature(buf, s),
        (b'v', Value::Variant(inner_sig, inner)) => {
            put_signature(buf, inner_sig);
            encode_value(buf, inner_sig, inner)?;
        }
        (b'a', Value::Dict(entries)) => {
            align(buf, 4);
            let len_pos = buf.len();
            push_u32(buf, 0);
            align(buf, 8);
            let start = buf.len();
            for (key, val) in entries {
                align(buf, 8);
                encode_value(buf, "s", key)?;
                encode_value(buf, "v", val)?;
            }
            let len = (buf.len() - start) as u32;
            buf[len_pos..len_pos + 4].copy_from_slice(&len.to_le_bytes());
        }
        (b'a', Value::Array(items)) => {
            let elem_sig = &sig[1..];
            align(buf, 4);
            let len_pos = buf.len();
            push_u32(buf, 0);
            align(buf, type_align(elem_sig));
            let start = buf.len();
            for item in items {
                encode_value(buf, elem_sig, item)?;
            }
            let len = (buf.len() - start) as u32;
            buf[len_pos..len_pos + 4].copy_from_slice(&len.to_le_bytes());
        }
        (b'(', Value::Struct(items)) => {
            align(buf, 8);
            let inner = &sig[1..sig.len() - 1];
            let field_sigs = split_signature(inner)?;
            if field_sigs.len() != items.len() {
                return Err(format!("struct has {} values for signature '{sig}'", items.len()));
            }
            for (field_sig, item) in field_sigs.iter().zip(items.iter()) {
                encode_value(buf, field_sig, item)?;
            }
        }
        _ => return Err(format!("value {value:?} does not fit signature '{sig}'")),
    }
    Ok(())
}

fn split_signature(sig: &str) -> Result<Vec<String>, String> {
    let mut out = Vec::new();
    let mut rest = sig;
    while !rest.is_empty() {
        let (ty, used) = complete_type(rest)?;
        out.push(ty);
        rest = &rest[used..];
    }
    Ok(out)
}

fn complete_type(sig: &str) -> Result<(String, usize), String> {
    let bytes = sig.as_bytes();
    match bytes.first() {
        Some(b'a') => {
            if bytes.get(1) == Some(&b'{') {
                let close = sig.find('}').ok_or("unclosed dict entry")?;
                Ok((sig[..=close].to_string(), close + 1))
            } else {
                let (inner, used) = complete_type(&sig[1..])?;
                Ok((format!("a{inner}"), 1 + used))
            }
        }
        Some(b'(') => {
            let mut depth = 0usize;
            for (i, ch) in sig.char_indices() {
                match ch {
                    '(' => depth += 1,
                    ')' => {
                        depth -= 1;
                        if depth == 0 {
                            return Ok((sig[..=i].to_string(), i + 1));
                        }
                    }
                    _ => {}
                }
            }
            Err("unclosed struct".into())
        }
        Some(c) if b"ybnqiuxtdsogvh".contains(c) => Ok((sig[..1].to_string(), 1)),
        _ => Err(format!("bad signature '{sig}'")),
    }
}

fn read_u32(data: &[u8], pos: &mut usize) -> Result<u32, String> {
    read_align(pos, 4);
    let end = *pos + 4;
    let slice = data.get(*pos..end).ok_or("message too short")?;
    *pos = end;
    Ok(u32::from_le_bytes(slice.try_into().unwrap()))
}

fn read_string(data: &[u8], pos: &mut usize) -> Result<String, String> {
    read_align(pos, 4);
    let len = read_u32(data, pos)? as usize;
    let end = *pos + len;
    let slice = data.get(*pos..end + 1).ok_or("message too short")?;
    *pos = end + 1;
    Ok(String::from_utf8_lossy(&slice[..len]).into_owned())
}

fn read_signature(data: &[u8], pos: &mut usize) -> Result<String, String> {
    let len = *data.get(*pos).ok_or("message too short")? as usize;
    let start = *pos + 1;
    let end = start + len;
    let slice = data.get(start..end + 1).ok_or("message too short")?;
    *pos = end + 1;
    Ok(String::from_utf8_lossy(&slice[..len]).into_owned())
}

fn decode_value(data: &[u8], pos: &mut usize, sig: &str) -> Result<Value, String> {
    let first = *sig.as_bytes().first().ok_or("empty signature")?;
    Ok(match first {
        b'y' => {
            let v = *data.get(*pos).ok_or("message too short")?;
            *pos += 1;
            Value::U32(v as u32)
        }
        b'b' => Value::Bool(read_u32(data, pos)? != 0),
        b'i' => {
            read_align(pos, 4);
            let slice = data.get(*pos..*pos + 4).ok_or("message too short")?;
            *pos += 4;
            Value::I32(i32::from_le_bytes(slice.try_into().unwrap()))
        }
        b'u' => Value::U32(read_u32(data, pos)?),
        b't' => {
            read_align(pos, 8);
            let slice = data.get(*pos..*pos + 8).ok_or("message too short")?;
            *pos += 8;
            Value::U64(u64::from_le_bytes(slice.try_into().unwrap()))
        }
        b'd' => {
            read_align(pos, 8);
            let slice = data.get(*pos..*pos + 8).ok_or("message too short")?;
            *pos += 8;
            Value::F64(f64::from_bits(u64::from_le_bytes(slice.try_into().unwrap())))
        }
        b's' => Value::Str(read_string(data, pos)?),
        b'o' => Value::ObjectPath(read_string(data, pos)?),
        b'g' => Value::Signature(read_signature(data, pos)?),
        b'v' => {
            let inner_sig = read_signature(data, pos)?;
            let inner = decode_value(data, pos, &inner_sig)?;
            Value::Variant(inner_sig, Box::new(inner))
        }
        b'a' => {
            let elem_sig = &sig[1..];
            read_align(pos, 4);
            let len = read_u32(data, pos)? as usize;
            read_align(pos, type_align(elem_sig));
            let end = *pos + len;
            if end > data.len() {
                return Err("array past the message".into());
            }
            if elem_sig == "{sv}" {
                let mut entries = Vec::new();
                while *pos < end {
                    read_align(pos, 8);
                    let key = decode_value(data, pos, "s")?;
                    let val = decode_value(data, pos, "v")?;
                    entries.push((key, val));
                }
                Value::Dict(entries)
            } else {
                let mut items = Vec::new();
                while *pos < end {
                    items.push(decode_value(data, pos, elem_sig)?);
                }
                if *pos != end {
                    return Err("array element overran its length".into());
                }
                Value::Array(items)
            }
        }
        b'(' => {
            read_align(pos, 8);
            let inner = &sig[1..sig.len() - 1];
            let mut fields = Vec::new();
            for field_sig in split_signature(inner)? {
                fields.push(decode_value(data, pos, &field_sig)?);
            }
            Value::Struct(fields)
        }
        _ => return Err(format!("unsupported signature '{sig}'")),
    })
}

fn read_exact_or_eof(stream: &mut UnixStream, buf: &mut [u8]) -> io::Result<bool> {
    let mut filled = 0;
    while filled < buf.len() {
        match stream.read(&mut buf[filled..]) {
            Ok(0) if filled == 0 => return Ok(false),
            Ok(0) => {
                return Err(io::Error::new(
                    io::ErrorKind::UnexpectedEof,
                    "short D-Bus message",
                ));
            }
            Ok(n) => filled += n,
            Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
            Err(e) => return Err(e),
        }
    }
    Ok(true)
}

fn read_message(stream: &mut UnixStream) -> io::Result<Option<Message>> {
    let mut fixed = [0u8; 16];
    if !read_exact_or_eof(stream, &mut fixed)? {
        return Ok(None);
    }
    if fixed[0] != b'l' {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "big-endian D-Bus messages are not supported",
        ));
    }
    let msg_type = fixed[1];
    let body_len = u32::from_le_bytes(fixed[4..8].try_into().unwrap()) as usize;
    let serial = u32::from_le_bytes(fixed[8..12].try_into().unwrap());
    let fields_len = u32::from_le_bytes(fixed[12..16].try_into().unwrap()) as usize;
    if body_len > MAX_MESSAGE || fields_len > MAX_MESSAGE {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "D-Bus message too large",
        ));
    }
    let header_total = align_up(16 + fields_len, 8);
    let mut rest = vec![0u8; header_total - 16 + body_len];
    if !read_exact_or_eof(stream, &mut rest)? {
        return Err(io::Error::new(
            io::ErrorKind::UnexpectedEof,
            "short D-Bus message",
        ));
    }
    let mut data = Vec::with_capacity(16 + rest.len());
    data.extend_from_slice(&fixed);
    data.extend_from_slice(&rest);

    let mut msg = Message {
        msg_type,
        serial,
        path: None,
        interface: None,
        member: None,
        destination: None,
        sender: None,
        reply_serial: None,
        signature: String::new(),
        body: Vec::new(),
    };
    let fields_end = 16 + fields_len;
    let mut pos = 16;
    while pos < fields_end {
        read_align(&mut pos, 8);
        if pos >= fields_end {
            break;
        }
        let code = data[pos];
        pos += 1;
        let sig = read_signature(&data, &mut pos)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        let value = decode_value(&data, &mut pos, &sig)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        match code {
            1 => msg.path = value_string(value),
            2 => msg.interface = value_string(value),
            3 => msg.member = value_string(value),
            5 => {
                if let Value::U32(v) = value {
                    msg.reply_serial = Some(v);
                }
            }
            6 => msg.destination = value_string(value),
            7 => msg.sender = value_string(value),
            8 => {
                if let Value::Signature(s) = value {
                    msg.signature = s;
                }
            }
            _ => {}
        }
    }
    let body_start = header_total;
    let body_end = body_start + body_len;
    let mut pos = body_start;
    for sig in split_signature(&msg.signature)
        .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?
    {
        let value = decode_value(&data[..body_end], &mut pos, &sig)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        msg.body.push(value);
    }
    Ok(Some(msg))
}

fn value_string(value: Value) -> Option<String> {
    match value {
        Value::Str(s) | Value::ObjectPath(s) => Some(s),
        _ => None,
    }
}

// --- method handling -----------------------------------------------------

impl AsciiWm {
    pub fn handle_dbus_request(&mut self, request: DbRequest) {
        let DbRequest { call, conn } = request;
        let path = call.path.clone().unwrap_or_default();
        let iface = call.interface.clone().unwrap_or_default();
        let member = call.member.clone().unwrap_or_default();
        match (iface.as_str(), member.as_str()) {
            ("org.freedesktop.DBus.Properties", "Get") => self.dbus_get_property(&call, &conn),
            ("org.freedesktop.DBus.Properties", "GetAll") => self.dbus_get_all(&call, &conn),
            ("org.freedesktop.DBus.Properties", "Set") => self.dbus_set_property(&call, &conn),
            ("org.freedesktop.DBus.Introspectable", "Introspect") => {
                conn.reply(&call, "s", &[Value::Str("<node/>".into())]);
            }
            ("org.freedesktop.ScreenSaver", "Lock") => {
                if self.session_lock.is_locked() {
                    conn.reply(&call, "b", &[Value::Bool(false)]);
                } else {
                    crate::state::spawn_command("awm lock", &self.config.child_env);
                    conn.reply(&call, "b", &[Value::Bool(true)]);
                }
            }
            ("org.freedesktop.ScreenSaver", "GetActive") => {
                conn.reply(&call, "b", &[Value::Bool(self.session_lock.is_locked())]);
            }
            ("org.freedesktop.ScreenSaver", "GetActiveTime") => {
                conn.reply(&call, "u", &[Value::U32(0)]);
            }
            ("org.freedesktop.ScreenSaver", "SimulateUserActivity") => {
                self.idle_notifier_state.notify_activity(&self.seat);
                conn.reply(&call, "", &[]);
            }
            ("org.gnome.Shell.Screenshot", "Screenshot") => {
                self.dbus_screenshot(&call, &conn);
            }
            ("org.gnome.Shell.Screenshot", "PickColor") => {
                self.dbus_pick_color(&call, &conn);
            }
            ("org.gnome.Mutter.DisplayConfig", "GetCurrentState") => {
                self.dbus_display_state(&call, &conn);
            }
            ("org.gnome.Mutter.DisplayConfig", "ApplyMonitorsConfig") => {
                self.dbus_apply_monitors(&call, &conn);
            }
            ("org.a11y.Bus", "GetAddress") => {
                conn.reply(&call, "s", &[Value::Str(conn.address().to_string())]);
            }
            _ => conn.reply_error(
                &call,
                "org.freedesktop.DBus.Error.UnknownMethod",
                &format!("no method {iface}.{member} on {path}"),
            ),
        }
    }

    fn dbus_prop(&self, iface: &str, name: &str) -> Option<(String, Value)> {
        match (iface, name) {
            ("org.a11y.Status", "IsEnabled") => Some(("b".into(), Value::Bool(self.a11y_enabled))),
            ("org.a11y.Status", "ScreenReaderEnabled") => {
                Some(("b".into(), Value::Bool(self.a11y_screen_reader)))
            }
            ("org.freedesktop.locale1", "X11Layout") => Some((
                "s".into(),
                Value::Str(self.config.keyboard_layout.layout.clone()),
            )),
            ("org.freedesktop.locale1", "X11Model") => Some((
                "s".into(),
                Value::Str(self.config.keyboard_layout.model.clone()),
            )),
            ("org.freedesktop.locale1", "X11Variant") => Some((
                "s".into(),
                Value::Str(self.config.keyboard_layout.variant.clone()),
            )),
            ("org.freedesktop.locale1", "X11Options") => Some((
                "s".into(),
                Value::Str(
                    self.config
                        .keyboard_layout
                        .options
                        .clone()
                        .unwrap_or_default(),
                ),
            )),
            ("org.freedesktop.locale1", "VConsoleKeymap") => Some((
                "s".into(),
                Value::Str(self.config.keyboard_layout.layout.clone()),
            )),
            _ => None,
        }
    }

    fn dbus_get_property(&self, call: &Message, conn: &DbusConnection) {
        let (Some(Value::Str(iface)), Some(Value::Str(name))) =
            (call.body.first(), call.body.get(1))
        else {
            conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.InvalidArgs",
                "Get takes (interface, property)",
            );
            return;
        };
        match self.dbus_prop(iface, name) {
            Some((sig, value)) => {
                let variant = Value::Variant(sig, Box::new(value));
                conn.reply(call, "v", &[variant]);
            }
            None => conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.UnknownProperty",
                &format!("no property {iface}.{name}"),
            ),
        }
    }

    fn dbus_get_all(&self, call: &Message, conn: &DbusConnection) {
        let Some(Value::Str(iface)) = call.body.first() else {
            conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.InvalidArgs",
                "GetAll takes (interface)",
            );
            return;
        };
        let names: &[&str] = match iface.as_str() {
            "org.a11y.Status" => &["IsEnabled", "ScreenReaderEnabled"],
            "org.freedesktop.locale1" => &[
                "X11Layout",
                "X11Model",
                "X11Variant",
                "X11Options",
                "VConsoleKeymap",
            ],
            _ => &[],
        };
        let mut entries = Vec::new();
        for name in names {
            if let Some((sig, value)) = self.dbus_prop(iface, name) {
                entries.push((
                    Value::Str((*name).into()),
                    Value::Variant(sig, Box::new(value)),
                ));
            }
        }
        conn.reply(call, "a{sv}", &[Value::Dict(entries)]);
    }

    fn dbus_set_property(&mut self, call: &Message, conn: &DbusConnection) {
        let (Some(Value::Str(iface)), Some(Value::Str(name)), Some(Value::Variant(_, value))) =
            (call.body.first(), call.body.get(1), call.body.get(2))
        else {
            conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.InvalidArgs",
                "Set takes (interface, property, variant)",
            );
            return;
        };
        let Value::Bool(on) = **value else {
            conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.InvalidArgs",
                "the value must be a boolean",
            );
            return;
        };
        match (iface.as_str(), name.as_str()) {
            ("org.a11y.Status", "ScreenReaderEnabled") => {
                self.a11y_screen_reader = on;
            }
            ("org.a11y.Status", "IsEnabled") => {
                self.a11y_enabled = on;
            }
            _ => {
                conn.reply_error(
                    call,
                    "org.freedesktop.DBus.Error.PropertyReadOnly",
                    &format!("property {iface}.{name} is read-only"),
                );
                return;
            }
        }
        conn.reply(call, "", &[]);
        conn.properties_changed(
            "/org/a11y/bus",
            "org.a11y.Status",
            vec![(name.as_str(), Value::Bool(on))],
        );
    }

    fn dbus_screenshot(&mut self, call: &Message, conn: &DbusConnection) {
        let filename = match call.body.get(2) {
            Some(Value::Str(name)) if !name.is_empty() => name.clone(),
            _ => default_screenshot_path(),
        };
        let reply = crate::ipc::dispatch(
            crate::ipc::protocol::Request::Screenshot {
                target: ScreenshotTarget::Viewport,
                scale: 1.0,
                path: filename,
            },
            self,
        );
        match reply {
            Ok(Response::Screenshot { path, .. }) => {
                conn.reply(call, "bs", &[Value::Bool(true), Value::Str(path)]);
            }
            _ => {
                conn.reply(call, "bs", &[Value::Bool(false), Value::Str(String::new())]);
            }
        }
    }

    fn dbus_pick_color(&mut self, call: &Message, conn: &DbusConnection) {
        let conn_clone = conn.clone();
        let call_clone = call.clone();
        let started = crate::ipc::begin_pick(
            self,
            PickKind::Color,
            Box::new(move |outcome| {
                let (ok, value) = match outcome {
                    PickOutcome::Color(Ok(color)) => {
                        let argb = ((color.r as u32) << 24)
                            | ((color.g as u32) << 16)
                            | ((color.b as u32) << 8)
                            | 0xff;
                        (true, argb as f64 / 4_294_967_295.0)
                    }
                    _ => (false, 0.0),
                };
                conn_clone.reply(&call_clone, "bd", &[Value::Bool(ok), Value::F64(value)]);
            }),
        );
        if !started {
            conn.reply(call, "bd", &[Value::Bool(false), Value::F64(0.0)]);
        }
    }

    fn dbus_display_state(&self, call: &Message, conn: &DbusConnection) {
        let mut monitors = Vec::new();
        let mut logical = Vec::new();
        let active = self.active_output();
        for output in self.space.outputs() {
            let name = output.name();
            let identity = Value::Struct(vec![
                Value::Str(name.clone()),
                Value::Str("asciiwm".into()),
                Value::Str(name.clone()),
                Value::Str("0".into()),
            ]);
            let scale = output.current_scale().fractional_scale();
            let modes: Vec<Value> = output
                .modes()
                .into_iter()
                .map(|mode| {
                    let refresh = mode.refresh as f64 / 1000.0;
                    Value::Struct(vec![
                        Value::Str(format!("{}x{}@{refresh:.3}", mode.size.w, mode.size.h)),
                        Value::I32(mode.size.w),
                        Value::I32(mode.size.h),
                        Value::F64(refresh),
                        Value::F64(scale),
                        Value::Array(vec![Value::F64(scale)]),
                        Value::Dict(Vec::new()),
                    ])
                })
                .collect();
            monitors.push(Value::Struct(vec![
                identity.clone(),
                Value::Array(modes),
                Value::Dict(Vec::new()),
            ]));
            let location = output.current_location();
            logical.push(Value::Struct(vec![
                Value::I32(location.x),
                Value::I32(location.y),
                Value::F64(scale),
                Value::U32(transform_to_u32(output.current_transform())),
                Value::Bool(active.as_ref() == Some(output)),
                Value::Array(vec![identity]),
                Value::Dict(Vec::new()),
            ]));
        }
        let body = [
            Value::U32(self.display_config_serial),
            Value::Array(monitors),
            Value::Array(logical),
            Value::Dict(Vec::new()),
        ];
        conn.reply(
            call,
            "ua((ssss)a(siiddada{sv})a{sv})a(iiduba(ssss)a{sv})a{sv}",
            &body,
        );
    }

    fn dbus_apply_monitors(&mut self, call: &Message, conn: &DbusConnection) {
        use asciiwm::protocols::output_management::{OutputManagementHandler, RequestedHeadConfig};
        let Some(Value::Array(logical)) = call.body.get(2) else {
            conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.InvalidArgs",
                "ApplyMonitorsConfig takes (serial, method, logical_monitors, properties)",
            );
            return;
        };
        let mut configs = Vec::new();
        let mut seen = Vec::new();
        for monitor in logical {
            let Value::Struct(fields) = monitor else {
                continue;
            };
            if fields.len() < 4 {
                continue;
            }
            let (Value::I32(x), Value::I32(y), Value::F64(scale), Value::U32(transform)) =
                (&fields[0], &fields[1], &fields[2], &fields[3])
            else {
                continue;
            };
            let Some(Value::Array(outputs)) = fields.get(5) else {
                continue;
            };
            let Some(Value::Struct(identity)) = outputs.first() else {
                continue;
            };
            let Some(Value::Str(output_name)) = identity.first() else {
                continue;
            };
            let Some(transform) = transform_from_u32(*transform) else {
                continue;
            };
            seen.push(output_name.clone());
            configs.push(RequestedHeadConfig {
                output_name: output_name.clone(),
                enabled: true,
                mode_index: None,
                custom_mode: None,
                position: Some((*x, *y)),
                transform: Some(transform),
                scale: Some(*scale),
            });
        }
        for output in self.space.outputs() {
            let name = output.name();
            if !seen.contains(&name) {
                configs.push(RequestedHeadConfig {
                    output_name: name,
                    enabled: false,
                    mode_index: None,
                    custom_mode: None,
                    position: None,
                    transform: None,
                    scale: None,
                });
            }
        }
        if self.apply_output_config(configs) {
            self.display_config_serial = self.display_config_serial.wrapping_add(1).max(1);
            conn.reply(call, "", &[]);
            let path = call
                .path
                .clone()
                .unwrap_or_else(|| "/org/gnome/Mutter/DisplayConfig".into());
            conn.emit_signal(&path, "org.gnome.Mutter.DisplayConfig", "MonitorsChanged", "", &[]);
            self.mark_all_dirty();
        } else {
            conn.reply_error(
                call,
                "org.freedesktop.DBus.Error.Failed",
                "the monitor configuration was refused",
            );
        }
    }
}

fn default_screenshot_path() -> String {
    let secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let dir = std::env::var("XDG_PICTURES_DIR")
        .ok()
        .filter(|s| !s.is_empty())
        .map(std::path::PathBuf::from)
        .or_else(|| {
            std::env::var_os("HOME").map(|h| std::path::PathBuf::from(h).join("Pictures"))
        })
        .unwrap_or_else(std::env::temp_dir);
    let dir = if dir.is_absolute() {
        dir
    } else {
        std::env::temp_dir()
    };
    dir.join(format!("Screenshot-{secs}.png"))
        .to_string_lossy()
        .into_owned()
}

fn transform_to_u32(transform: smithay::utils::Transform) -> u32 {
    use smithay::utils::Transform;
    match transform {
        Transform::Normal => 0,
        Transform::_90 => 1,
        Transform::_180 => 2,
        Transform::_270 => 3,
        Transform::Flipped => 4,
        Transform::Flipped90 => 5,
        Transform::Flipped180 => 6,
        Transform::Flipped270 => 7,
    }
}

fn transform_from_u32(value: u32) -> Option<smithay::utils::Transform> {
    use smithay::utils::Transform;
    Some(match value {
        0 => Transform::Normal,
        1 => Transform::_90,
        2 => Transform::_180,
        3 => Transform::_270,
        4 => Transform::Flipped,
        5 => Transform::Flipped90,
        6 => Transform::Flipped180,
        7 => Transform::Flipped270,
        _ => return None,
    })
}

/// Wait for a reply with a timeout; used by tests.
#[allow(dead_code)]
fn read_reply(stream: &mut UnixStream) -> io::Result<Message> {
    stream.set_read_timeout(Some(Duration::from_secs(5)))?;
    match read_message(stream)? {
        Some(msg) => Ok(msg),
        None => Err(io::Error::new(
            io::ErrorKind::UnexpectedEof,
            "connection closed",
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn messages_round_trip_through_the_wire_format() {
        let body = [
            Value::U32(7),
            Value::Array(vec![Value::Struct(vec![
                Value::I32(1),
                Value::I32(2),
                Value::F64(1.5),
                Value::U32(0),
                Value::Bool(true),
                Value::Array(vec![Value::Struct(vec![
                    Value::Str("DP-1".into()),
                    Value::Str("asciiwm".into()),
                    Value::Str("DP-1".into()),
                    Value::Str("0".into()),
                ])]),
                Value::Dict(vec![(
                    Value::Str("k".into()),
                    Value::Variant("b".into(), Box::new(Value::Bool(true))),
                )]),
            ])]),
            Value::Dict(vec![(
                Value::Str("x".into()),
                Value::Variant("s".into(), Box::new(Value::Str("y".into()))),
            )]),
        ];
        let sig = "ua(iiduba(ssss)a{sv})a{sv}";
        let bytes = build_message(
            METHOD_CALL,
            9,
            &[
                (1, Value::ObjectPath("/org/gnome/Mutter/DisplayConfig".into())),
                (2, Value::Str("org.gnome.Mutter.DisplayConfig".into())),
                (3, Value::Str("ApplyMonitorsConfig".into())),
                (8, Value::Signature(sig.into())),
            ],
            sig,
            &body,
        )
        .unwrap();
        let (mut a, mut b) = UnixStream::pair().unwrap();
        let writer = std::thread::spawn(move || {
            a.write_all(&bytes).unwrap();
            a.flush().unwrap();
        });
        let msg = read_message(&mut b).unwrap().unwrap();
        writer.join().unwrap();
        assert_eq!(msg.msg_type, METHOD_CALL);
        assert_eq!(msg.serial, 9);
        assert_eq!(msg.member.as_deref(), Some("ApplyMonitorsConfig"));
        assert_eq!(msg.signature, sig);
        assert_eq!(msg.body, body);
    }

    #[test]
    fn signatures_split_into_complete_types() {
        assert_eq!(split_signature("sub").unwrap(), vec!["s", "u", "b"]);
        assert_eq!(
            split_signature("a(ssss)a{sv}").unwrap(),
            vec!["a(ssss)", "a{sv}"]
        );
        assert!(split_signature("a(").is_err());
    }

    #[test]
    fn transform_codes_match_wl_output() {
        for code in 0..=7 {
            let t = transform_from_u32(code).unwrap();
            assert_eq!(transform_to_u32(t), code);
        }
        assert!(transform_from_u32(8).is_none());
    }
}
