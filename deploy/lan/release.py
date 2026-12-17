"""Loaded from verified bytes by deploy.py. No initial install or volume creation."""
import hashlib, http.client, json, os, re, secrets, signal, socket, ssl, subprocess, sys, tempfile, time
from pathlib import Path

def require(ok,msg):
    if not ok:raise RuntimeError(msg)

def run(*args,stdin=b'',timeout=120):
    return subprocess.run(args,input=stdin,check=True,stdout=subprocess.PIPE,timeout=timeout).stdout

def swap(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)

def candidate(old,rev):
    updated,n=re.subn(rb'(?m)^    image: lums-app:(?:\$\{LUMS_RELEASE:\?set revision\}|[0-9a-f]{40})$',
                      b'    image: lums-app:'+rev.encode(),old)
    require(n==1,'unexpected image')
    for sub in (b'',b'public/'):
        updated=updated.replace(b'      - /srv/lums/state/css-787aa65/app.css:/var/www/html/'+sub+b'assets/app.css:ro\n',b'')
    require(b'app.css:' not in updated,'unrecognized CSS override')
    return updated

def switch(path,old,new,activate):
    try:
        swap(path,new)
        activate()
    except BaseException:
        swap(path,old)
        activate()
        print('PREVIOUS APP RESTORED')
        raise

def main(raw,tar):
    import fcntl
    os.chdir('/')
    os.environ.clear()
    os.environ.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin',HOME='/root',LANG='C.UTF-8')
    os.umask(0o077)
    rev,mode=sys.argv[3:]
    require(os.geteuid()==0 and socket.gethostname()=='smart-building','wrong host')
    require(re.fullmatch('[0-9a-f]{40}',rev) and mode in ('apply','rollback','rehearse'),'invalid mode')
    root=Path('/srv/lums')
    cfg=root/'current/deploy/lan/compose.yaml'
    state=root/'state'
    env=root/'config/lan.env'
    project='lums-production'
    container=project+'-app-1'
    volume=project+'_lums_storage'
    ops='/usr/local/sbin/campus-ops'
    image='lums-app:'+rev
    require((root/'current').resolve()==root/'releases/d26ea3bbcfda492f827bcd736a83659cb68af15b','unexpected control path')
    for p in (root,state,cfg,env):
        st=p.lstat()
        require(not p.is_symlink() and st.st_uid==0 and not st.st_mode&0o022,'unsafe control file')
    deploy_lock=(state/'deploy.lock').open('a')
    fcntl.flock(deploy_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    old=cfg.read_bytes()
    previous=state/'previous-compose.yaml'
    spec=['docker','compose','--env-file',str(env),'-p',project,'-f']
    def validate(content):
        app=json.loads(run(*spec,'-','config','--format','json',stdin=content))
        require(list(app['services'])==['app'] and app['volumes']['lums_storage']['name']==volume,'invalid project')
        app=app['services']['app']
        mounts={m['target']:m for m in app['volumes']}
        m=mounts['/var/www/html/storage']
        require(m['type']=='volume' and m['source']=='lums_storage','storage missing')
        require(all(v.get('read_only') for k,v in mounts.items() if k!='/var/www/html/storage'),'unsafe mount')
        require(len(app['ports'])==1 and str(app['ports'][0]['published'])=='8086' and
                app['ports'][0]['host_ip'].startswith('10.'),'invalid port')
        require(app['environment']['APP_URL']=='https://'+app['ports'][0]['host_ip']+':8086','unexpected URL')
        require(re.fullmatch('lums-app:[0-9a-f]{40}',app['image']),'unexpected tag')
        return app
    live=validate(old)
    def check_mount():
        inspect=json.loads(run('docker','inspect',container))[0]
        require(any(v.get('Name')==volume and v['Destination']=='/var/www/html/storage' for v in inspect['Mounts']),'wrong volume')
        require(inspect['Config']['Labels']['com.docker.compose.project']==project,'wrong project')
        return inspect
    require(check_mount()['Config']['Image']==live['image'],'image drift')
    def check_web():
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile=str(root/'config/tls/lan.crt'))
        conn=http.client.HTTPSConnection(live['ports'][0]['host_ip'],8086,timeout=10,context=ctx)
        def get(path):
            conn.request('GET',path)
            res=conn.getresponse()
            require(res.status==200,'HTTP failure')
            return res.read()
        try:
            require(json.loads(get('/?health=1'))['status']=='ok' and b'name="password"' in get('/'),'health/login')
            require(get('/assets/app.css')==run('docker','exec',container,'cat','/var/www/html/public/assets/app.css'),'CSS mismatch')
        finally:conn.close()
    check_web()
    if mode=='rollback':
        new=previous.read_bytes()
    else:
        new=candidate(old,rev)
        require(new!=old,'already active')
        require(hashlib.sha256(tar.extractfile('assets/app.css').read()).hexdigest()=='15f206965b0203063527398ef81001a308c6703d94941692864765ece163966b'
                or b'css-787aa65' not in old,'first image must preserve campus CSS')
        run('docker','build','--network=none','-t',image,'-f','deploy/lan/Dockerfile','-',stdin=raw,timeout=600)
        # The rehearsal has no network, production secrets, volume or published port.
        run('docker','run','--rm','--network=none','--memory=512m','--cpus=1','--tmpfs','/var/www/html/storage',
            '--entrypoint','sh','-e','APP_ENV=production','-e','LUMS_ADMIN_EMAIL=test@example.invalid',
            '-e','LUMS_ADMIN_PASSWORD='+secrets.token_hex(24),image,'-ec',
            'find . -name "*.php" -print0 | xargs -0 -n1 php -l; php scripts/init.php; php scripts/close-expired.php; php -r \'exit(hash_file("sha256","assets/app.css")===hash_file("sha256","public/assets/app.css")?0:1);\'')
    target=validate(new)
    require(target['environment']==live['environment'] and target['ports']==live['ports'],'configuration change')
    for tag in (target['image'],live['image']):run('docker','image','inspect',tag)
    if mode=='rehearse':
        print('REHEARSAL ONLY - NO SWITCH')
        return
    print(run(ops,'backup-lums').decode(),flush=True)
    lock=(state/'ops.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    require(cfg.read_bytes()==old and check_mount()['Config']['Image']==live['image'],'state changed')
    swap(state/('compose-'+str(time.time_ns())+'.yaml'),old)
    def activate():
        run(*spec,str(cfg),'up','-d','--no-build','--pull','never','--wait','--wait-timeout','90','app',timeout=160)
        require(check_mount()['Config']['Image']==validate(cfg.read_bytes())['image'],'active image')
        check_web()
    signal.signal(signal.SIGHUP,signal.SIG_IGN)
    switch(cfg,old,new,activate)
    swap(previous,old)
    print('ACTIVE',target['image'])

if __name__=='__main__':main(raw,tar)
