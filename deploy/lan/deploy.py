"""Windows launcher. Only committed files from the reviewed tree go into the tar."""
import hashlib
import io
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import tarfile

BASE='d26ea3bbcfda492f827bcd736a83659cb68af15b'
PATHS=['assets','public/index.php','index.php','config.php','src','views','scripts/*.php',
       'docker/entrypoint.sh','docker/php.ini','docker/servername.conf',
       'deploy/lan/Dockerfile','deploy/lan/site.conf','deploy/lan/release.py']
SSH=['ssh','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10']
def git(*args):
    return sp.check_output(['git',*args])

def package():
    rev=git('rev-parse','HEAD').decode().strip()
    if git('status','--porcelain','--untracked-files=no'):
        raise SystemExit('Commit tracked changes first')
    git('merge-base','--is-ancestor','787aa65',rev)
    if git('diff','--name-only',BASE,rev,'--','src/database.php','scripts/init.php','docker',
           'config.php','deploy/lan/Dockerfile','deploy/lan/site.conf'):
        raise SystemExit('Infrastructure or schema change requires separate review')
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w') as tar:
        for path in git('ls-tree','-r','--name-only',rev).decode().splitlines():
            if not (path in PATHS or path.startswith(('src/','assets/','views/')) or re.fullmatch('scripts/[^/]+[.]php',path)):
                continue
            if not re.fullmatch(r'[a-zA-Z0-9_./-]+[.](php|css|js|sh|ini|conf|svg|py|woff2)|deploy/lan/Dockerfile',path):
                raise SystemExit('Unexpected file '+path)
            raw=git('show',rev+':'+path)
            if b'PRIVATE KEY-----' in raw:
                raise SystemExit('Private key in '+path)
            info=tarfile.TarInfo(path)
            info.size=len(raw)
            tar.addfile(info,io.BytesIO(raw))
    if buf.tell()>16777216:sys.exit('Package too large')
    return rev,buf.getvalue()

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)==2 else 'package'
    if mode not in ('package','rehearse','apply','rollback'):
        sys.exit('package | rehearse | apply | rollback')
    rev,raw=package()
    digest=hashlib.sha256(raw).hexdigest()
    print(rev,digest,len(raw),flush=True)
    if mode=='package':sys.exit()
    # Send a tar to a private user-owned directory. Verify the same bytes before privileged execution.
    stage=sp.check_output(SSH+['-T','smart-building','umask 077; mktemp -d /tmp/lums.XXXXXXXXXXXX']).decode().strip()
    if not re.fullmatch(r'/tmp/lums\.[a-zA-Z0-9]{12}',stage):sys.exit('Unexpected staging path')
    path=stage+'/code.tar'
    loader="""import sys,hashlib,io,tarfile
raw=open(sys.argv[1],'rb').read(16777217)
if hashlib.sha256(raw).hexdigest()!=sys.argv[2]:sys.exit('Invalid package')
tar=tarfile.open(fileobj=io.BytesIO(raw))
exec(compile(tar.extractfile('deploy/lan/release.py').read(),'release.py','exec'))"""
    try:
        sp.run(SSH+['-T','smart-building','umask 077; set -C; cat > '+path],input=raw,check=True)
        loader='exec('+repr(loader)+')'
        cmd=shlex.join(['sudo','-k','/usr/bin/python3','-I','-B','-c',loader,path,digest,rev,mode])
        sp.run(SSH+['-tt','smart-building',cmd],check=True)
    finally:
        sp.run(SSH+['-T','smart-building','rm -f '+path+'; rmdir '+stage],check=True)
