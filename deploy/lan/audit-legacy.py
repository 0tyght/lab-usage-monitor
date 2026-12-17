"""Audit a previous printed batch. Never infer live inventory size from a PDF."""
from pathlib import Path
import http.client, json, re, ssl, sys, urllib.parse
import pymupdf,zxingcpp
from PIL import Image
from inventory import remote

def audit(folder,cert):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=str(cert))
    ip=json.loads(remote('ip -j -4 address show dev enp2s0'))[0]['addr_info'][0]['local']
    dest='https://'+ip+':8086/'
    conn=http.client.HTTPSConnection(ip,8086,context=ctx,timeout=10)
    def read(name,page):
        urls=set()
        with pymupdf.open(folder/('LUMS-'+name+'.pdf')) as doc:
            for i,sheet in enumerate(doc):
                p=sheet.get_pixmap(dpi=110)
                im=Image.frombytes('RGB',(p.width,p.height),p.samples)
                for offset in range(2):
                    half=im.crop((0,p.height*offset//2,p.width,p.height*(offset+1)//2))
                    codes=zxingcpp.read_barcodes(half,formats=zxingcpp.BarcodeFormat.QRCode)
                    if not codes and offset and i+1==len(doc) and half.convert('L').getextrema()[0]>235:continue
                    if len(codes)!=1:raise ValueError(f'{name} page {i+1} unreadable')
                    url=codes[0].text
                    prefix=dest+'?page='+page+'&token='
                    if url in urls or not url.startswith(prefix) or not re.fullmatch(r'(room-)?[a-f0-9]{32}',url[len(prefix):]):
                        raise ValueError('Duplicate or unexpected destination')
                    urls.add(url)
        if not urls:raise ValueError('Empty PDF')
        return urls
    try:
        rooms=read('Rooms','room-checkin')
        classes=read('Classes','student-checkin')
        if (folder/'LUMS-Upcoming.pdf').exists():
            upcoming=read('Upcoming','student-checkin')
            if not upcoming<=classes:raise ValueError('Unknown class')
            print('Printed subset',len(upcoming))
        for links,marker in [(rooms,'room-flow__header'),(classes,'id="attendance-title"')]:
            for url in sorted(links):
                conn.request('GET','/?'+urllib.parse.urlsplit(url).query)
                res=conn.getresponse()
                if res.status!=200 or marker not in res.read().decode():raise ValueError('Printed link no longer valid')
            print('Printed links verified',len(links))
    finally:conn.close()

if __name__=='__main__':audit(Path(sys.argv[1]),Path(sys.argv[2]))
