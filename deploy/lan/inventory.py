"""Interactive only. No students, accounts, credentials or database copied."""
import html, http.client, ipaddress, json, re, shlex, ssl, subprocess, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit

SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10"]
PHP = r"""
$db=new PDO('sqlite:file:/var/www/html/storage/lums.sqlite?mode=ro');
$db->exec('PRAGMA query_only=ON');
$db->beginTransaction();
function rows($sql){global $db;return $db->query($sql)->fetchAll(PDO::FETCH_ASSOC);}
if($db->query('PRAGMA integrity_check')->fetchColumn()!=='ok' || rows('PRAGMA foreign_key_check'))exit(3);
echo json_encode([
 'base'=>getenv('APP_URL'),
 'counts'=>rows("SELECT (SELECT count(*) FROM users WHERE role='admin' and is_active=1) admins,
 (SELECT count(*) FROM attendance_records) attendance,(SELECT count(*) FROM room_visits) visits")[0],
 'rooms'=>rows("SELECT code,name,qr_token,status FROM rooms ORDER BY code"),
 'classes'=>rows("SELECT r.code,r.name,c.course_code,c.course_name,c.starts_at,c.ends_at,c.qr_token,c.status
 FROM class_sessions c JOIN rooms r ON r.id=c.room_id ORDER BY c.starts_at,r.code,c.id")
],JSON_THROW_ON_ERROR);
$db->rollBack();
"""

def remote(command):
    return subprocess.check_output(SSH+['-T','smart-building',command],timeout=35)

def snapshot():
    # Separate TTY for sudo. Only deploy can read the short-lived tmpfs directory.
    folder=remote('umask 077; mktemp -d /dev/shm/lums.XXXXXXXXXXXX').decode().strip()
    if not re.fullmatch(r'/dev/shm/lums\.[a-zA-Z0-9]{12}',folder):
        raise RuntimeError('Unexpected staging path')
    file=folder+'/qr'
    cleanup=f'rm -f -- {file}; rmdir -- {folder}'
    try:
        cmd=('umask 077; set -C; sudo -k /usr/bin/docker exec -u www-data lums-production-app-1 php -r '
             +shlex.quote(PHP.replace('\n',' '))+' > '+file)
        print('LUMS read-only inventory. Enter Ubuntu password only at the SSH sudo prompt.',flush=True)
        if subprocess.call(SSH+['-tt','smart-building',cmd],stdout=sys.stderr,timeout=180):
            raise RuntimeError('SSH inventory failed')
        return json.loads(remote('cat '+file))
    finally:
        remote(cleanup)

def target(data):
    base=data['base'].rstrip('/')
    url=urlsplit(base)
    if not url.hostname or base!='https://'+url.hostname+':8086':
        raise ValueError('Invalid APP_URL')
    ip=remote("ip -j -4 address show dev enp2s0")
    ip=json.loads(ip)[0]['addr_info'][0]['local']
    if ipaddress.ip_address(ip) not in ipaddress.ip_network('10.0.0.0/8'):
        raise ValueError('Unexpected bind address')
    if url.hostname==ip:
        pem=remote('openssl s_client -connect '+ip+':8086 </dev/null 2>/dev/null | openssl x509').decode()
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cadata=pem)
    else:
        if not re.fullmatch(r'[a-z0-9.-]+\.nu\.ac\.th',url.hostname):
            raise ValueError('Unapproved domain')
        ctx=ssl.create_default_context()
    # Always connect to the SSH-confirmed campus address, with the APP_URL identity.
    conn=http.client.HTTPSConnection(url.hostname,8086,timeout=12,context=ctx)
    import socket
    conn._create_connection=lambda addr,*a,**kw:socket.create_connection((ip,8086),*a,**kw)
    return base,conn

def verify(data):
    base,conn=target(data)
    seen=set()
    try:
        for key,page in [('rooms','room-checkin'),('classes','student-checkin')]:
            for i,r in enumerate(data[key],1):
                token=r['qr_token']
                if token in seen or not re.fullmatch(r'(room-)?[a-f0-9]{32}',token):
                    raise ValueError(f'Invalid or duplicate token {key} #{i}')
                seen.add(token)
                conn.request('GET','/?page='+page+'&token='+token)
                res=conn.getresponse()
                body=html.unescape(res.read().decode())
                if key=='rooms':
                    required=['room-flow__header','<h1>'+r['code']+'</h1>','class="room-flow__room">'+r['name']+'</p>']
                else:
                    def stamp(field,fmt):
                        return datetime.fromisoformat(r[field]).astimezone(timezone(timedelta(hours=7))).strftime(fmt)+' น.'
                    required=['id="attendance-title"','class="eyebrow">'+r['course_code'],
                        'id="student-class-title">'+r['course_name']+'</h1>',
                        '<dd>'+r['code']+' · '+r['name']+'</dd>',
                        stamp('starts_at','%d/%m/%Y %H:%M')+' – '+stamp('ends_at','%H:%M')]
                if res.status!=200 or not all(s in body for s in required):
                    raise ValueError(f'Label or page mismatch {key} #{i}')
            print(key,len(data[key]),'matched',flush=True)
    finally:
        conn.close()
    return base

if __name__=='__main__':
    data=snapshot()
    print('Integrity OK',data['counts'],flush=True)
    verify(data)
    print('Inventory verified')
    if '--browser' in sys.argv:
        base=data['base'].rstrip('/')
        host=urlsplit(base).hostname
        pem=remote('openssl s_client -connect '+host+':8086 -servername '+host+' </dev/null 2>/dev/null | openssl x509').decode()
        payload={'base':base,'pem':pem,'tokens':[next((r['qr_token'] for r in data[k]),None) for k in ('rooms','classes')]}
        subprocess.run(['node',str(Path(__file__).with_name('check-browser.cjs'))],input=json.dumps(payload).encode(),check=True)
