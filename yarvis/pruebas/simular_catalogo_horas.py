import json,os,re,shutil,subprocess,sys,collections
REPO='/home/claude/ivanjalda/dazmond-store'; SB='/tmp/simD'
CH={'interestprint-design-yoga-zipper-vest','interestprint-design-yoga-zipper-vest-2'}
def run(d,code):
    r=subprocess.run(['env','-i','PATH=/usr/bin:/bin','HOME=/tmp','python3','-I','-c',code],cwd=d,capture_output=True,text=True)
    if r.returncode: print('ERROR',r.stderr[-1200:]); sys.exit(1)
MOTOR="import sys;sys.path.insert(0,'scripts');import autonomous_store_engine as m;d=m._lj('products.json',{});cfg=m._lj('config.json',{})\nfor p in d['products']:\n    p['available']=p.get('price_usd',0)>0 and p.get('stock',1)!=0\nm.cleanup(d['products'],cfg);m._sj('products.json',d)"
VIG="import runpy,sys;sys.path.insert(0,'scripts');import vigilante as v;v.url_ok=lambda u,s: True;sys.argv=['x'];v.main()"
FEEDS="import runpy,sys;sys.path.insert(0,'scripts');sys.argv=['x'];runpy.run_path('scripts/feeds_and_pages.py',run_name='__main__')"
CUR="import runpy,sys;sys.path.insert(0,'scripts');sys.argv=['x'];runpy.run_path('scripts/curador.py',run_name='__main__')"
def esc(nombre,vig_path,rev='origin/main'):
    d=f'{SB}/{nombre}'; shutil.rmtree(d,ignore_errors=True); os.makedirs(f'{d}/scripts'); os.makedirs(f'{d}/data')
    for s in ('dz_common','ai_vision','curador','autonomous_store_engine','feeds_and_pages','vigilante'):
        open(f'{d}/scripts/{s}.py','w').write(subprocess.run(['git','-C',REPO,'show',f'{rev}:scripts/{s}.py'],capture_output=True,text=True).stdout)
    if vig_path: shutil.copy(vig_path,f'{d}/scripts/vigilante.py')
    for f in subprocess.run(['git','-C',REPO,'ls-tree','--name-only',rev,'data/'],capture_output=True,text=True).stdout.split():
        if f.endswith('.json'): open(f'{d}/{f}','w').write(subprocess.run(['git','-C',REPO,'show',f'{rev}:{f}'],capture_output=True,text=True).stdout)
    base={p['id']:p for p in json.load(open(f'{d}/data/products.json'))['products']}
    print(f'== {nombre}: hora | piezas en catálogo | a la venta tras curador (visibles y disponibles) | catálogo=venta | chalecos | dup/collage/deporte marcados')
    for h in (1,2,3,4):
        run(d,MOTOR); run(d,VIG); run(d,FEEDS)
        feed=set(re.findall(r'dazmond\.com/p/([^/]+)/',open(f'{d}/feeds/catalogo-en.xml').read()))
        run(d,CUR); P=json.load(open(f'{d}/data/products.json'))['products']
        venta={p['id'] for p in P if not p.get('hidden') and p.get('available')}
        c=collections.Counter(p.get('hidden_reason') for p in P)
        print('   ',h,len(feed),len(venta),feed==venta,CH<=feed,(c['duplicado'],c['solo fotos digitales o collage'],c['deporte: pasa a DAZ Premium Fit']))
    sens=('price_usd','cost_usd','stripe_payment_link','stripe_price_cents','stripe_link_id','sku_map','supplier','supplier_id','archived')
    print('    cambios en precio/coste/Stripe/proveedor/archivo:',dict(collections.Counter(k for p in P for k in sens if p.get(k)!=base[p['id']].get(k))))
esc('HOY (main)',None)
esc('CON ARREGLO',sys.argv[1])
