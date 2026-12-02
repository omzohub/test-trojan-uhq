import hashlib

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

_KEY = hashlib.sha256(b"ci-build-key").digest()[:16]

TOKEN   = b"9044209635:AAEwEwIzyyahMJ048bh2YERlR24ZdNObwOo"
CHAT_ID = b"8097845584"

print("_ENC_TOKEN  =", f'bytes.fromhex("{rc4(_KEY, TOKEN).hex()}")')
print("_ENC_CHAT_ID=", f'bytes.fromhex("{rc4(_KEY, CHAT_ID).hex()}")')