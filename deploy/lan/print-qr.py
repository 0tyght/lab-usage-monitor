"""Generate a fresh private print batch only after validating live labels and CA trust."""
import html, os, re, sys, subprocess, tempfile, ssl, http.client, json
from pathlib import Path
from datetime import datetime,timezone,timedelta
from inventory import snapshot,verify
import pymupdf, qrcode,zxingcpp
from PIL import Image

chrome=r"""const { chromium }=require('playwright-core');
(async()=>{const b=await chromium.launch({channel:'chrome',headless:true});try{
const p=await b.newPage();await p.route('**/*',r=>r.abort());
await p.setContent(require('fs').readFileSync(0,'utf8'));await p.emulateMedia({media:'print'});
const errors=await p.evaluate(()=>{for(const e of document.querySelectorAll('.fit')){let size=parseFloat(getComputedStyle(e).fontSize);while((e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)&&size>13)e.style.fontSize=(--size)+'px';}
return [...document.querySelectorAll('.fit,.card,section')].filter(e=>e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1).length});
if(errors)throw Error('overflow '+errors);
await p.pdf({path:process.argv[1],format:'A4',printBackground:true,preferCSSPageSize:true});
}finally{await b.close()}})().catch(e=>{console.error(e.message.slice(0,80));process.exitCode=1})"""
style="""<!doctype html><html lang=th><meta charset=utf-8><style>
@page{size:A4;margin:0}*{box-sizing:border-box}body{margin:0;color:#102d49;font-family:Tahoma,sans-serif;-webkit-print-color-adjust:exact}
section{width:210mm;height:296.8mm;display:grid;grid-template-rows:1fr 1fr;break-after:page}section:last-child{break-after:auto}
article{display:grid;place-items:center}article:first-child{border-bottom:1px dashed #999}
.card{display:grid;grid-template-rows:18mm 1fr 18mm;width:189mm;height:127mm;border:1.6px solid #1a4057;border-radius:4mm;overflow:hidden}
header,footer{display:flex;align-items:center;justify-content:space-between;padding:0 7mm}
header{background:#102d49;color:white;font-size:18px}header b{font-size:23px;letter-spacing:2px}
main{display:grid;grid-template-columns:1fr 81mm;align-items:center;padding:0 3mm 0 7mm;gap:3mm}
svg{width:81mm;height:81mm;display:block}aside{width:93mm}
.fit{overflow-wrap:anywhere;display:flex;align-items:center;line-height:1.32}
.id{font-weight:bold;font-size:47px;height:19mm;white-space:nowrap}
h2{margin:0;font-size:21px;height:18mm;font-weight:normal}
.label{font-weight:bold;color:#00685e;font-size:18px;margin-bottom:1mm}
p{font-size:17px;line-height:1.55;margin:3mm 0 0;border-top:1px solid #bcd2d5;padding-top:2.5mm}
footer{background:#e3f4f0;color:#064f4a;font-size:17px}footer b{font-size:18px}
</style>"""
esc=html.escape
def vector(url):
    code=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q,border=5)
    code.add_data(url);code.make(fit=True)
    m=code.get_matrix()
    path=''.join(f'M{x} {y}h1v1h-1z' for y,row in enumerate(m) for x,v in enumerate(row) if v)
    return f'<svg viewBox="0 0 {len(m)} {len(m)}" shape-rendering="crispEdges"><path fill="#000" d="{path}"/></svg>'
thai=timezone(timedelta(hours=7))
def local(s):
    dt=datetime.fromisoformat(s)
    assert dt.tzinfo
    return dt.astimezone(thai)
def stamp(s):
    dt=local(s)
    return f'{dt.day:02}/{dt.month:02}/{dt.year+543} · {dt:%H:%M}'
def make(name,rows,room):
    if not rows:return
    dest=out/(name+'.pdf')
    pages=[];urls=[]
    for i,r in enumerate(rows):
        token=r['qr_token']
        assert re.fullmatch(r'(room-)?[a-f0-9]{32}',token)
        page='room-checkin' if room else 'student-checkin'
        url=base+'/?page='+page+'&token='+token
        urls.append(url)
        title='บันทึกการใช้ห้องปฏิบัติการ' if room else 'ลงชื่อเข้าเรียนรายคาบ'
        label='ห้องปฏิบัติการ' if room else 'ห้อง '+esc(r['code'])
        code=esc(r['code'] if room else r['course_code'])
        desc=esc(r['name'] if room else r['course_name'])
        msg='สแกนเพื่อลงชื่อเข้าใช้ห้อง<br>ตรวจสอบเลขห้องก่อนบันทึก' if room else stamp(r['starts_at'])+'–'+local(r['ends_at']).strftime('%H:%M')+' น.<br>ลงชื่อได้เมื่อเปิดรับเท่านั้น'
        card=f'<article><div class="card"><header><b>LUMS</b>{title}</header><main><aside><div class="label fit">{label}</div><div class="id fit">{code}</div><h2 class="fit">{desc}</h2><p>{msg}</p></aside>{vector(url)}</main><footer><b>เชื่อมต่อ Wi-Fi มหาวิทยาลัยก่อนสแกน</b><span>มหาวิทยาลัยนเรศวร</span></footer></div></article>'
        pages.append(('<section>' if i%2==0 else '')+card+('</section>' if i%2 or i==len(rows)-1 else ''))
    assert len(set(urls))==len(rows)
    subprocess.run(['node','-e',chrome,str(dest)],input=(style+''.join(pages)+'</html>').encode(),check=True)
    with pymupdf.open(dest) as pdf:
        if len(pdf)!=(len(rows)+1)//2:raise RuntimeError('Unexpected sheet count')
        for ix,sheet in enumerate(pdf):
            pix=sheet.get_pixmap(dpi=110)
            im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
            for offset,expected in enumerate(urls[2*ix:2*ix+2]):
                half=im.crop((0,im.height*offset//2,im.width,im.height*(offset+1)//2))
                found=[q.text for q in zxingcpp.read_barcodes(half,formats=zxingcpp.BarcodeFormat.QRCode)]
                if found!=[expected]:raise RuntimeError('QR mismatch page '+str(ix+1))
    print(name,len(rows),'verified')

def render(data,folder):
    global base,out
    base=data['base'].rstrip('/')
    now=datetime.now(thai)
    folder.mkdir(exist_ok=True,parents=True)
    dest=folder/now.strftime('%Y%m%d-%H%M%S')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        out=Path(tmp)/'verified'
        out.mkdir()
        rooms=data['rooms']
        classes=data['classes']
        make('LUMS-Rooms',rooms,True)
        make('LUMS-Classes',classes,False)
        make('LUMS-Upcoming',[r for r in classes if local(r['ends_at'])>now and r['status']=='open'],False)
        out.rename(dest)
    print(dest)

if __name__=='__main__':
    if not __debug__:sys.exit('Run without -O')
    data=snapshot()
    verify(data)
    from urllib.parse import urlsplit
    host=urlsplit(data['base']).hostname
    if not host.endswith('.nu.ac.th'):sys.exit('No printing until campus DNS and trusted certificate are active')
    conn=http.client.HTTPSConnection(host,8086,context=ssl.create_default_context(),timeout=10)
    conn.request('GET','/?health=1')
    if json.loads(conn.getresponse().read())['status']!='ok':sys.exit('DNS check failed')
    conn.close()
    render(data,Path(os.environ['LOCALAPPDATA'])/'LUMS'/'private-print')
