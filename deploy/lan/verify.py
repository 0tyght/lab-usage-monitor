"""Run on Windows with the university VPN and SSH alias. No stored tokens."""
import hashlib
import http.client
import json
import re
import ssl
import subprocess
import sys

def ensure(condition, message):
    if not condition:
        raise RuntimeError(message)

def remote(command):
    return subprocess.check_output(["ssh", "-o", "BatchMode=yes", "-T", "smart-building", command],
                                   timeout=20, text=True).strip()

ip = remote("ip -j -4 address show dev enp2s0 | python3 -c 'import sys,json;print(json.load(sys.stdin)[0][\"addr_info\"][0][\"local\"])'")
ensure(re.fullmatch(r"10(?:\.\d{1,3}){3}", ip), "Unexpected address")
pem = remote("openssl s_client -connect "+ip+":8086 </dev/null 2>/dev/null | openssl x509 -outform PEM")
fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.load_verify_locations(cadata=pem)
def get(path):
    conn = http.client.HTTPSConnection(ip,8086,context=ctx,timeout=12)
    try:
        conn.request("GET",path)
        response=conn.getresponse()
        return response.status, response.read(), response.getheader("Set-Cookie","").lower()
    finally:
        conn.close()

code,raw,cookie=get("/")
ensure(code==200 and b'name="password"' in raw, "login")
ensure("secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie, "session cookie")
code,raw,_=get("/?health=1")
ensure(code==200 and json.loads(raw)["status"]=="ok", "database")
for url in ("/storage/lums.sqlite","/config.php","/.env","/src/database.php"):
    ensure(get(url)[0] in (403,404), "private resource")
print("TLS login, session, health and private file checks passed")
print("SHA256",fingerprint)
if "--certificate" in sys.argv:
    from pathlib import Path
    Path("storage").mkdir(exist_ok=True)
    Path("storage/lums-campus.crt").write_text(pem+"\n", encoding="ascii")
