import sys, time, struct, zlib, tempfile, hashlib
import requests
from pathlib import Path

def rc4(key, data):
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

_KEY     = hashlib.sha256(b"ci-build-key").digest()[:16]
_ENC_TOKEN  = bytes.fromhex("99414854785526714d10af4feb5b58a15d73095d642f5d8dba43b9ec1a7488aad0f840819a5306abd881312f0043")
_ENC_CHAT_ID = bytes.fromhex("e33e302c0f3a4b08307ad646eb4848aa57480b676f")

TOKEN   = rc4(_KEY, _ENC_TOKEN).decode()
CHAT_ID = rc4(_KEY, _ENC_CHAT_ID).decode()

BOT_URL = f"https://api.telegram.org/bot{TOKEN}"
sess    = requests.Session()
sess.headers.update({"User-Agent": "Mozilla/5.0"})
errors  = 0

def check(label, ok, detail=""):
    global errors
    print(f"  [{'OK' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    if not ok: errors += 1
    return ok

def section(t): print(f"\n--- {t} ---")

def minimal_png():
    def chunk(tag, data):
        c = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", c)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xFF\xFF\xFF"))
            + chunk(b"IEND", b""))

section("1 · Connectivite")
try:
    r = sess.get("https://api.telegram.org", timeout=5)
    check("Reach API", r.status_code == 200, f"HTTP {r.status_code}")
except Exception as e:
    check("Reach API", False, str(e)); sys.exit(1)

section("2 · Token")
r  = sess.get(f"{BOT_URL}/getMe", timeout=10).json()
ok = r.get("ok", False)
check("Token", ok, f"@{r['result']['username']}" if ok else r.get("description",""))
if not ok: sys.exit(1)

section("3 · Chat")
r  = sess.get(f"{BOT_URL}/getChat", params={"chat_id": CHAT_ID}, timeout=10).json()
ok = r.get("ok", False)
check("Chat", ok, r.get("description","") if not ok else f"id={r['result']['id']}")

section("4 · sendMessage")
r = sess.post(f"{BOT_URL}/sendMessage", json={
    "chat_id": CHAT_ID, "text": "*CI* — bot test", "parse_mode": "Markdown"
}, timeout=10).json()
check("sendMessage", r.get("ok"), r.get("description",""))

section("5 · sendDocument")
tmp = Path(tempfile.mktemp(suffix=".txt"))
tmp.write_text("ci test upload")
with open(tmp, "rb") as f:
    r = sess.post(f"{BOT_URL}/sendDocument",
                  data={"chat_id": CHAT_ID},
                  files={"document": f}, timeout=15).json()
check("sendDocument", r.get("ok"), r.get("description",""))
tmp.unlink(missing_ok=True)

section("6 · sendPhoto")
tmp_png = Path(tempfile.mktemp(suffix=".png"))
tmp_png.write_bytes(minimal_png())
with open(tmp_png, "rb") as f:
    r = sess.post(f"{BOT_URL}/sendPhoto",
                  data={"chat_id": CHAT_ID},
                  files={"photo": f}, timeout=15).json()
check("sendPhoto", r.get("ok"), r.get("description",""))
tmp_png.unlink(missing_ok=True)

section("7 · getUpdates")
r = sess.get(f"{BOT_URL}/getUpdates",
             params={"offset": 0, "timeout": 0}, timeout=10).json()
check("getUpdates", r.get("ok"), r.get("description",""))

section("8 · Latence")
times = []
for i in range(3):
    t0 = time.monotonic()
    sess.post(f"{BOT_URL}/sendMessage",
              json={"chat_id": CHAT_ID, "text": f"ping {i+1}/3"}, timeout=10)
    times.append((time.monotonic() - t0) * 1000)
    time.sleep(0.3)
avg = sum(times) / len(times)
check("Latence < 1500ms", avg < 1500, f"avg={avg:.0f}ms")

print(f"\n{'='*40}")
if errors:
    print(f"FAIL — {errors} check(s) echoues"); sys.exit(1)
else:
    print("PASS — build autorise"); sys.exit(0)