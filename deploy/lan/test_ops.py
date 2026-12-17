import tempfile, unittest, sys, json, subprocess, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import release,inventory

class Campus(unittest.TestCase):
    def test_first_upgrade(self):
        cfg=Path(__file__).with_name('compose.yaml').read_bytes().replace(b'\r\n',b'\n')
        new=release.candidate(cfg,'a'*40)
        line=b'      - /srv/lums/config/tls:/run/lums-tls:ro\n'
        mounts=b''.join(b'      - /srv/lums/state/css-787aa65/app.css:/var/www/html/'+p+b'assets/app.css:ro\n' for p in (b'',b'public/'))
        self.assertEqual(release.candidate(cfg.replace(line,line+mounts),'a'*40),new)
        self.assertEqual(release.candidate(new,'b'*40),release.candidate(cfg,'b'*40))
        self.assertRaises(RuntimeError,release.candidate,cfg+b'app.css:rw','a'*40)
        self.assertRaises(RuntimeError,release.candidate,b'other','a'*40)
        spec=json.loads(subprocess.check_output(['docker','compose','-p','lums-production','-f','-','config','--format','json'],
            input=new,env={**os.environ,'LUMS_BIND':'10.0.0.1'}))
        self.assertEqual(spec['volumes']['lums_storage']['name'],'lums-production_lums_storage')
        self.assertEqual(spec['services']['app']['image'],'lums-app:'+'a'*40)
        self.assertEqual(len(spec['services']['app']['volumes']),2)

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'compose.yaml'
            path.write_bytes(b'old')
            history=[]
            def check():
                history.append(path.read_bytes())
                if history[-1]==b'bad':raise ValueError()
            self.assertRaises(ValueError,release.switch,path,b'old',b'bad',check)
            self.assertEqual(history,[b'bad',b'old'])
            self.assertEqual(path.read_bytes(),b'old')
            release.switch(path,b'old',b'good',check)
            self.assertEqual(path.read_bytes(),b'good')

    def test_labels(self):
        from unittest.mock import Mock,patch
        conn=Mock()
        res=conn.getresponse.return_value
        res.status=200
        res.read.return_value=b'room-flow__header<h1>A</h1><p class="room-flow__room">A &amp; B</p>'
        row=dict(qr_token='a'*32,code='A',name='A & B')
        data=dict(rooms=[row],classes=[])
        with patch.object(inventory,'target',return_value=('base',conn)):
            self.assertEqual(inventory.verify(data),'base')
            data['rooms'].append(row)
            self.assertRaises(ValueError,inventory.verify,data)
            row['code']='B'
            self.assertRaises(ValueError,inventory.verify,data)

if __name__=='__main__':unittest.main()
