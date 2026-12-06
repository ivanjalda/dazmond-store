"""Prueba EN SECO del camino de un pedido DAZMOND: pago (Stripe) → taller → envío → correo → Telegram.
Todo simulado: ningún pedido, pago ni correo real."""
import sys,os,json,copy,importlib,re,collections
SCRIPTS=sys.argv[1]; DATA=sys.argv[2]
sys.path.insert(0,SCRIPTS)
import dz_common as dz
ENV={'STRIPE_SECRET_KEY':'sk_test_x','PRINTIFY_TOKEN':'t','PRINTFUL_TOKEN':'t','PRINTFUL_TOKEN_API':'t','INTERESTPRINT_APPKEY':'k','INTERESTPRINT_APPSECRET':'s','INTERESTPRINT_STOREID':'1','BREVO_API_KEY':'b','TELEGRAM_CHAT_ID':'1','TELEGRAM_BOT_TOKEN':'x'}
dz.env=lambda k,d='':ENV.get(k,d)
STORE={}
def lj(n,d=None):
    if n in STORE: return copy.deepcopy(STORE[n])
    try: return json.load(open(os.path.join(DATA,n)))
    except Exception: return d
def sj(n,o): STORE[n]=copy.deepcopy(o)
dz.load_json=lj; dz.save_json=sj
P={p['id']:p for p in lj('products.json',{})['products']}
act=[p for p in P.values() if not p.get('hidden') and p.get('available')]
def pick(sup,cond=lambda p:True):
    return next(p for p in act if (p.get('supplier') or '').lower()==sup and cond(p))
pf_=pick('printify',lambda p:len(p.get('variant_map') or {})>1)
ip_=pick('interestprint',lambda p:p.get('sku_map'))
pful=next((p for p in act if (p.get('supplier') or '').lower()=='printful' and p.get('variant_map')),None)
LOG=collections.defaultdict(list)
class Stripe:
    def __init__(s): s.sessions={}; s.pis={}; s.fail_mark=0; s.fail_claim=0
    def add(s,sid,p,size_label=None,meta=True,email='cliente@example.com',dias=0):
        pi='pi_'+sid
        sv={v:k for k,v in (p.get('size_values') or {}).items()}
        val=None
        if size_label: val=next((k for k,v in (p.get('size_values') or {}).items() if v==size_label),size_label)
        import time; s.sessions[sid]={'id':sid,'created':int(time.time()-dias*86400),'payment_status':'paid','payment_intent':pi,'metadata':({'dazmond_id':p['id']} if meta else {}),
            'payment_link':p.get('stripe_link_id') or 'plink_x','amount_total':int(p['price_usd']*100),'currency':'usd',
            'customer_details':{'email':email,'name':'Ana Prueba','phone':'+15550000','address':{'line1':'1 Main St','city':'Austin','state':'TX','postal_code':'78701','country':'US'}},
            'custom_fields':([{'key':'talla','dropdown':{'value':val}}] if val else []),'line_items':{'data':[{'quantity':1}]}}
        s.pis[pi]={'id':pi,'metadata':{}}
    def __call__(s,path,form=None,method=None):
        LOG['stripe'].append((path,form))
        if path.startswith('/checkout/sessions?'): return {'data':list(s.sessions.values()),'has_more':False}
        if path.startswith('/checkout/sessions/'): return s.sessions[path.split('/')[3].split('?')[0]]
        if path.startswith('/payment_intents/'):
            pi=path.split('/')[2]
            if form:
                vals=list(form.values())
                if s.fail_claim and vals==['en-curso']: s.fail_claim-=1; raise RuntimeError('Stripe no responde (simulado)')
                if s.fail_mark and vals!=['en-curso']: s.fail_mark-=1; raise RuntimeError('Stripe no responde (simulado)')
                for k,v in form.items(): s.pis[pi]['metadata'][re.search(r'\[(.*)\]',k).group(1)]=v
            return s.pis[pi]
        if path.startswith('/payment_links'): return {'data':[]}
        return {}
ST=Stripe(); stripe=ST
SHIP={}
def printify(path,body=None,method=None):
    LOG['printify'].append((path,body))
    if path.endswith('/orders.json') and body: return {'id':'pfy'+str(len(LOG['printify']))}
    if '/orders/' in path and path.endswith('.json') and not body:
        oid=path.split('/')[-1][:-5]; return {'status':'fulfilled' if oid in SHIP else 'in-production','shipments':SHIP.get(oid,[])}
    return {}
def printful(path,body=None,method=None):
    LOG['printful'].append((path,body)); return {'result':{'id':777}}
def notify(t): LOG['telegram'].append(t)
def brevo(path,body): LOG['brevo'].append(body); return {'messageId':'m1'}
for m in ('stripe','printify','printful','notify','brevo'):
    setattr(dz,m,globals()[m])
dz.printify_shop_id=lambda:'999'
import urllib.request as ur
class FakeResp:
    def __init__(s,t): s.t=t
    def read(s): return s.t.encode()
    def __enter__(s): return s
    def __exit__(s,*a): pass
def fake_urlopen(req,timeout=None):
    LOG['http'].append(getattr(req,'full_url',str(req)))
    if 'interestprint' in getattr(req,'full_url',''): return FakeResp('{"code":0,"success":true}')
    raise RuntimeError('sin red en la prueba')
ur.urlopen=fake_urlopen
import order_router as orr, seguimiento_pedidos as sp
for mod in (orr,sp):
    for n in ('env','stripe','printify','printful','notify','brevo','load_json','save_json','printify_shop_id'):
        if hasattr(mod,n): setattr(mod,n,getattr(dz,n))
res=[]
def ok(n,c,x=''): res.append(bool(c)); print(('OK   ' if c else 'FALLO'),n,x)
# --- 1. venta Printify con talla
size=list((pf_.get('variant_map') or {}).keys())[1]
ST.add('cs_1',pf_,size); orr.main()
o=[b for p,b in LOG['printify'] if p.endswith('/orders.json') and b]
ok('1. pago Printify → pedido creado en Printify con la variante de la talla',len(o)==1 and o[0]['line_items'][0]['variant_id']==int(pf_['variant_map'][size]),f'(talla {size})')
ok('2. → mandado a producción',any('send_to_production' in p for p,_ in LOG['printify']))
ok('3. → pago marcado en Stripe para no repetir',ST.pis['pi_cs_1']['metadata'].get('dazmond_enviado','').startswith('printify:'))
ok('4. → aviso de venta a Telegram',any('NUEVA VENTA' in t and 'Printify' in t for t in LOG['telegram']))
n0=len(o); orr.main(); o=[b for p,b in LOG['printify'] if p.endswith('/orders.json') and b]
ok('5. la hora siguiente no lo vuelve a pedir',len(o)==n0)
# --- 6. el taller acepta pero Stripe falla al marcar
ST.add('cs_2',pf_,size); ST.fail_mark=2; orr.main(); ST.fail_mark=0; orr.main(); orr.main()
n2=sum(1 for p,b in LOG['printify'] if p.endswith('/orders.json') and b and b.get('external_id')=='cs_2')
ok('6. si Stripe falla justo después de pedir, NO se pide dos veces al taller',n2==1,f'(pedidos al taller: {n2})')
ok('6b. → y te avisa de que quedó sin marcar',any('no se repetirá' in t for t in LOG['telegram']))
ST.add('cs_2b',pf_,size); ST.fail_claim=1; orr.main(); n_a=sum(1 for p,b in LOG['printify'] if p.endswith('/orders.json') and b and b.get('external_id')=='cs_2b'); orr.main(); n_b=sum(1 for p,b in LOG['printify'] if p.endswith('/orders.json') and b and b.get('external_id')=='cs_2b')
ok('6c. si Stripe no deja reservar, espera y lo pide una sola vez la hora siguiente',n_a==0 and n_b==1)
# --- 7. pago sin la marca del producto (solo con el enlace de pago)
ST.add('cs_3',pf_,size,meta=False); before=len(LOG['printify']); orr.main()
ok('7. pago sin metadata: encuentra el producto por su enlace de pago',any(b and b.get('external_id')=='cs_3' for p,b in LOG['printify'][before:] if p.endswith('/orders.json')))
# --- 8. InterestPrint
isz=list((ip_.get('sku_map') or {}).keys())[0]
ST.add('cs_4',ip_,isz,dias=8); orr.main()
ok('8. pago InterestPrint → pedido por su API',any('interestprint' in u for u in LOG['http']) and ST.pis['pi_cs_4']['metadata'].get('dazmond_enviado','').startswith('interestprint:'))
# --- 9. confirmación al cliente
ok('9a. sin activar (como queda hoy): no se escribe a ningún cliente',not LOG['brevo'])
cfg=lj('config.json',{}); cfg.setdefault('orders',{})['correo_confirmacion']=True; sj('config.json',cfg)
ST.add('cs_5',pf_,size,email='nuevo@example.com'); orr.main(); orr.main()
mails=[b for b in LOG['brevo'] if 'nuevo@example.com' in json.dumps(b)]
ok('9b. activado: correo de «pedido recibido» al cliente, una sola vez, en español e inglés',len(mails)==1 and 'Hemos recibido' in mails[0]['subject'] and 'We have received' in mails[0]['subject'])
# --- 10. seguimiento: Printify da número de seguimiento
oid=ST.pis['pi_cs_1']['metadata']['dazmond_enviado'].split(':')[1]; SHIP[oid]=[{'carrier':'USPS','number':'9400','url':'https://t.example/9400'}]
nb=len(LOG['brevo']); sp.main()
ok('10. número de seguimiento → correo al cliente con el enlace',any('9400' in json.dumps(b) or 't.example' in json.dumps(b) for b in LOG['brevo'][nb:]))
ok('11. → aviso a Telegram y marcado como avisado',any('Pedido enviado al cliente' in t for t in LOG['telegram']) and ST.pis['pi_cs_1']['metadata'].get('dazmond_seguimiento')=='enviado')
nb=len(LOG['brevo']); sp.main(); ok('12. no repite el correo de seguimiento',len(LOG['brevo'])==nb)
# --- 13. seguimiento InterestPrint
ok('13. InterestPrint: a los 7 días sin seguimiento te llega un recordatorio',any('InterestPrint' in t and 'seguimiento' in t.lower() for t in LOG['telegram']))
nt=len(LOG['telegram']); sp.main(); ok('13b. → una sola vez',not any('Recordatorio' in t for t in LOG['telegram'][nt:]))
# --- 14. privacidad: nada personal en archivos guardados
ok('14. ningún dato del cliente en los archivos del repositorio',not any(w in json.dumps(STORE) for w in ('cliente@example.com','1 Main St','Ana Prueba')))
print('RESULTADO',sum(res),'de',len(res))
