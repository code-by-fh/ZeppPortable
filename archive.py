import base64,csv,hashlib,io,json,re,sqlite3,time
from pathlib import Path
from datetime import datetime,date,timedelta,UTC
import requests,pyzipper,xlsxwriter

def js(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def connect(folder):
    folder.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(folder/'Archiv.sqlite')
    db.execute('CREATE TABLE IF NOT EXISTS records(kind TEXT,k TEXT,d TEXT,v TEXT,PRIMARY KEY(kind,k)) WITHOUT ROWID')
    db.execute('CREATE INDEX IF NOT EXISTS chronology ON records(kind,d)')
    db.execute('CREATE TABLE IF NOT EXISTS coverage(stream TEXT,d TEXT,PRIMARY KEY(stream,d)) WITHOUT ROWID')
    return db

def pending(db,stream,start,today):
    # A successful query may include days without observations.
    recent=today-timedelta(days=6)
    done={d for d, in db.execute('SELECT d FROM coverage WHERE stream=? AND d<?',(stream,str(recent)))}
    width=7 if stream=='detail' else 30
    day=timedelta(days=1)
    end=today
    while end>=start:
        if str(end) in done:
            end-=day
            continue
        begin=end
        while begin>start and (end-begin).days+1<width and str(begin-day) not in done:
            begin-=day
        yield begin,end
        end=begin-day
def put(db,kind,key,day,row):
    db.execute('INSERT OR REPLACE INTO records VALUES (?,?,?,?)',(kind,str(key),str(day),js(row)))
def stamp(n):
    if not n:return ''
    n=float(n)
    return datetime.fromtimestamp(n/1000 if n>1e11 else n).isoformat(' ',timespec='seconds')
def unpack(x):
    return json.loads(base64.b64decode(x)) if isinstance(x,str) else x
class Issue(Exception):pass
class Cancel(Exception):pass
def explain(e):
    if isinstance(e,Issue):return str(e)
    if isinstance(e,requests.RequestException):return 'Verbindung fehlgeschlagen'
    if isinstance(e,PermissionError):return 'Schreibzugriff fehlt oder Datei geöffnet'
    if isinstance(e,OSError):return 'Dateifehler oder Speicherplatz prüfen'
    return 'Datenformat prüfen ('+type(e).__name__+')'

def validate(path,a):
    if not isinstance(a,dict):raise Issue('Unbekanntes Antwortformat')
    code=str(a.get('code',''))
    legacy=path.startswith('/v1/')
    if a.get('error') or code not in (('','1','0','200') if legacy else ('','0','200')):
        label=code if re.fullmatch(r'-?\d{1,6}',code) else 'unbekannt'
        raise Issue('Zepp-Fehlercode '+label)
    if legacy and not isinstance(a.get('data'),(list,dict,str)):
        raise Issue('Zepp liefert keine Nutzdaten')
    return a

def account(a):
    if isinstance(a,list):
        return next((u for row in a if (u:=account(row))), '')
    if not isinstance(a,dict):return ''
    for k in ('userId','uid','user_id','userid'):
        u=str(a.get(k,''))
        if re.fullmatch('[1-9][0-9]{0,19}',u):return u
    for k in ('items','data','summary','profile'):
        if isinstance(a.get(k),(list,dict)):
            u=account(a[k])
            if u:return u
    return ''

def client(token):
    s=requests.Session()
    s.trust_env=False
    def get(path,params,server='api-mifit.huami.com'):
        h={'apptoken':token,'appPlatform':'web','appname':'com.xiaomi.hm.health'}
        if path.endswith('/events'):
            h=dict(apptoken=token,appname='com.huami.midong',channel='appstore',tz='60',lang='de_DE',timezone='Europe/Berlin',country='DE',v='2.0',vn='10.0.8')
        time.sleep(.25)
        r=s.get('https://'+server+path,params=params,headers=h,timeout=(8,40),allow_redirects=False)
        if r.status_code!=200:raise Issue('HTTP '+str(r.status_code)+' · Sitzung und Zugriff prüfen')
        return validate(path,r.json())
    return get

nut={'kcal':'energy','Eiweiß g':'protein','Kohlenhydrate g':'carbohydrates','Fett g':'fatTotal','Ballaststoffe g':'fiber'}
def food_history(get,identify,log,check):
    cursor=0
    days={}
    while True:
        check()
        a=identify(get('/v2/users/me/events',{'eventType':'Food','from':cursor,'limit':100},'api-mifit-de2.zepp.com'))
        items=a['items']
        if not isinstance(items,list):raise Issue('Ungültige Ernährungsliste')
        for b in items:
            key=int(b['timestamp'])
            if key in days and days[key]!=b:raise Issue('Widersprüchliche Tagesdaten')
            days[key]=b
        nxt=a.get('next')
        if nxt in (None,'',0,'0',-1,'-1'):break
        if not str(nxt).isdigit() or int(nxt)<=cursor or not items or int(nxt)<=max(days):
            raise Issue('Seitenwechsel für Ernährung fehlgeschlagen')
        cursor=int(nxt)
        log(f'Ernährung · {len(days)} Tage geladen, weitere folgen …')
    check()
    return list(days.values())

def food(db,buckets):
    # Zepp timestamps name the diary day at UTC midnight. A foodLogId
    # identifies a meal and can be shared by multiple food components.
    n=0
    days=set()
    ids=set()
    for b in buckets:
        d=datetime.fromtimestamp(int(b['timestamp'])/1000,UTC).date().isoformat()
        if d in days:raise Issue('Doppelter Ernährungstag')
        days.add(d)
        samples=b['value']['samples']
        if not isinstance(samples,list):raise Issue('Ungültige Lebensmittel')
        ids.update(str(x['foodLogId']) for x in samples if x.get('foodLogId'))
    # Migrate legacy rows keyed by meal ID, including locally shifted dates.
    db.executemany("DELETE FROM records WHERE kind='Ernährung' AND k=?",((k,) for k in ids))
    db.executemany("DELETE FROM records WHERE kind='Ernährung' AND d=?",((d,) for d in days))
    for b in buckets:
        d=datetime.fromtimestamp(int(b['timestamp'])/1000,UTC).date().isoformat()
        for i,x in enumerate(b['value']['samples']):
            t=stamp(x.get('mealtime') or b['timestamp'])
            meal={'1':'Frühstück','2':'Vormittag','3':'Mittagessen','4':'Nachmittag','5':'Abendessen','6':'Abendsnack'}.get(str(x.get('mealType')),'')
            row={'Datum':d,'Zeit':t,'Lebensmittel':x.get('foodName'),'Mahlzeit':meal,'Portion g':x.get('measureWeight'),**{k:x.get(v) for k,v in nut.items()},'Original':x}
            put(db,'Ernährung',f'food:{d}:{i:08d}',d,row)
            n+=1
    db.execute("DELETE FROM records WHERE kind='Tagessummen'")
    for d,*values in db.execute("SELECT d,"+','.join(f"""sum(json_extract(v,'$."{k}"'))""" for k in nut)+" FROM records WHERE kind='Ernährung' GROUP BY d").fetchall():
        put(db,'Tagessummen',d,d,{'Datum':d,**dict(zip(nut,values))})
    return f'{n} Einträge an {len(days)} Tagen'

def band(db,a,detail):
    data=unpack(a['data'])
    if isinstance(data,dict):data=[dict(v,date_time=d) for d,v in data.items()]
    uid=''
    for x in data:
        d=str(x.get('date_time') or x['date'])[:10]
        date.fromisoformat(d)
        uid=str(x.get('uid') or uid)
        if detail:
            if x.get('data_hr'):
                raw=x['data_hr']
                base64.b64decode(raw,validate=True)
                put(db,'Herzfrequenz',d,d,raw)
            continue
        v=unpack(x.get('summary') or x)
        p=v.get('stp') or {}
        if p:put(db,'Aktivität',d,d,{'Datum':d,'Schritte':p.get('ttl'),'Distanz m':p.get('dis'),'Aktive kcal':p.get('cal'),'Original':p})
        z=v.get('slp') or {}
        if z:
            phases={4:0,5:0,7:0,8:0}
            for f in z.get('stage') or []:
                m=int(f.get('mode',0))
                if m in phases:phases[m]+=max(0,int(f.get('stop',f.get('end')))-int(f['start'])+1)
            if not sum(phases.values()):phases={4:z.get('lt'),5:z.get('dp'),7:z.get('wk'),8:None}
            put(db,'Schlaf',d,d,{'Datum':d,'Beginn':stamp(z.get('st')),'Ende':stamp(z.get('ed')),'Leicht min':phases[4],'Tief min':phases[5],'REM min':phases[8],'Wach min':phases[7],'Ruhepuls':z.get('rhr'),'Score':z.get('ss'),'Original':z})
    return uid

def weights(db,get,uid,log,check,size=200):
    if not uid or not uid.isdigit():raise Issue('Numerische Zepp-ID eintragen')
    params={'limit':size}
    seen=set()
    keys=set()
    while True:
        check()
        page=get('/users/'+uid+'/members/-1/weightRecords',params.copy(),'api-mifit.zepp.com')
        items=page['items']
        if not isinstance(items,list):raise Issue('Ungültige Seite für Körperwerte')
        before=len(keys)
        with db:
            for x in items:
                t=stamp(x['generatedTime'])
                k=str(x.get('id') or t)
                v=x['summary']
                put(db,'Körper',k,t[:10],{'Zeit':t,'Gewicht kg':v.get('weight'),'BMI':v.get('bmi'),'Körperfett %':v.get('fatRate'),'Wasser %':v.get('bodyWaterRate'),**v,'Original':x})
                keys.add(k)
        if items and len(keys)==before:
            raise Issue('Wiederholte Seite · Gewichtshistorie eventuell unvollständig')
        cursor=page.get('next')
        if cursor in (None,'',0,'0',-1,'-1'):
            if cursor is None and len(items)>=size:
                raise Issue('Volle Seite ohne Folgemarke · Vollständigkeit unklar')
            return len(keys)
        if not str(cursor).isdigit() or int(cursor) in seen:
            raise Issue('Ungültige Folgemarke · Gewichtshistorie unvollständig')
        seen.add(int(cursor))
        params['toTime']=int(cursor)
        log(f'Körperwerte · {len(keys)} geladen, suche ältere Messungen …')

def sync(db,get,start,uid,log,check,details=True,detected=lambda u:None,only_weight=False):
    def identify(a):
        nonlocal uid
        found=account(a)
        if found and not uid:
            uid=found
            detected(uid)
            log('Zepp-ID automatisch erkannt')
        elif found and uid!=found:
            raise Issue('Abweichende Zepp-ID · manuelle Eingabe prüfen')
        return a
    def attempt(label,fn):
        check()
        log(label+' …')
        try:
            with db:result=fn()
            log(label+' · '+str(result))
        except Cancel:raise
        except Exception as e:log('⚠ '+label+' · '+explain(e))
    if not only_weight:
        attempt('Ernährung',lambda:food(db,food_history(get,identify,log,check)))
    if not uid:
        check()
        try:identify(get('/users/-/profile',{},'api-mifit-de2.zepp.com'))
        except (Issue,requests.RequestException,ValueError):pass
    def sport():
        cursor=None
        seen=set()
        count=0
        while cursor not in (-1,'-1'):
            check()
            if cursor in seen:raise Issue('Seitenwechsel blockiert')
            seen.add(cursor)
            a=identify(get('/v1/sport/run/history.json',{} if cursor is None else {'trackid':cursor}))['data']
            for x in a['summary']:
                k=x['trackid']
                t=stamp(k)
                put(db,'Training',k,t[:10],{'Zeit':t,**x})
                count+=1
            db.commit()
            cursor=a.get('next',-1)
        return count
    if not only_weight:attempt('Training',sport)
    def days(detail):
        stream='detail' if detail else 'summary'
        for begin,end in pending(db,stream,start,date.today()):
            check()
            log(('Puls' if detail else 'Tagesdaten')+' ab '+begin.isoformat())
            params=dict(query_type='detail' if detail else 'summary',device_type='android_phone',from_date=str(begin),to_date=str(end))
            if uid:params['userid']=uid
            a=get('/v1/data/band_data.json',params)
            a['data']=unpack(a['data'])
            identify(a)
            band(db,a,detail)
            db.executemany('INSERT OR IGNORE INTO coverage VALUES (?,?)',
                           ((stream,str(begin+timedelta(days=i))) for i in range((end-begin).days+1)))
            db.commit()
        return 'Zeitraum abgefragt'
    if not only_weight:
        attempt('Schlaf und Schritte',lambda:days(False))
        attempt('Herzfrequenz',lambda:days(True))
    if not uid:
        def find_id():
            end=date.today()
            identify(get('/v1/data/band_data.json',dict(query_type='summary',device_type='android_phone',from_date=str(end-timedelta(days=29)),to_date=str(end))))
            return 'erkannt' if uid else 'nicht gefunden'
        attempt('Zepp-ID aus letzten 30 Tagen',find_id)
    if only_weight and not uid:
        check()
        try:identify(get('/v2/users/me/events',{'eventType':'Food','from':0,'limit':1},'api-mifit-de2.zepp.com'))
        except (Issue,requests.RequestException,ValueError):pass
    attempt('Körperwerte',lambda:weights(db,get,uid,log,check))
    if only_weight:return
    if details:
        def tracks():
            keys=db.execute("SELECT k,json_extract(v,'$.source') FROM records WHERE kind='Training' AND k NOT IN (SELECT k FROM records WHERE kind='Trainingsdetails') ORDER BY d DESC").fetchall()
            for i,(k,source) in enumerate(keys):
                check()
                if i%10==0:log(f'Trainingsdetails {i+1} / {len(keys)}')
                a=get('/v1/sport/run/detail.json',dict(trackid=k,source=source))
                put(db,'Trainingsdetails',k,stamp(k)[:10],{'Zeit':stamp(k),'Track':k,'Original':a['data']})
                db.commit()
            return len(keys)
        attempt('Trainingsdetails',tracks)

def ingest(db,path,password,check):
    def read(f,name):
        stream=io.TextIOWrapper(f,encoding='utf-8-sig',newline='')
        first=stream.readline()
        sep=max(',;\t',key=first.count)
        cols=next(csv.reader([first],delimiter=sep))
        if not cols or len(set(cols))!=len(cols):raise Issue('CSV-Spalten fehlen oder sind doppelt')
        kind='Import '+re.sub('[^a-zA-Z0-9_-]','_',Path(name).stem.split('_')[0])[:18]+'-'+hashlib.sha256(js(cols).encode()).hexdigest()[:4]
        n=0
        for row in csv.reader(stream,delimiter=sep):
            if not row:continue
            if len(row)!=len(cols):raise Issue('Abweichende Spaltenzahl in CSV')
            if n%500==0:check()
            put(db,kind,hashlib.sha256(js(row).encode()).hexdigest(),row[0],dict(zip(cols,row)))
            n+=1
        return n
    with db:
        if path.suffix.lower()=='.zip':
            with pyzipper.AESZipFile(path) as z:
                if password:z.setpassword(password.encode())
                n=0
                for item in z.infolist():
                    if item.filename.lower().endswith('.csv'):
                        with z.open(item) as f:n+=read(f,item.filename)
                if not n:raise Issue('Keine CSV-Daten im Archiv')
                return n
        with path.open('rb') as f:return read(f,path.name)

def rows(db,kind):
    for d,v in db.execute('SELECT d,v FROM records WHERE kind=? ORDER BY d',(kind,)):
        x=json.loads(v)
        if kind=='Herzfrequenz':
            start=datetime.fromisoformat(d)
            for i,b in enumerate(base64.b64decode(x)):
                if 30<=b<=240:yield {'Zeit':str(start+timedelta(minutes=i)),'BPM':b}
        else:yield x

def safe(x):
    if isinstance(x,(list,dict)):x=js(x)
    if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')):return "'"+x
    return x

def export(db,dest,formats,log,check,categories=None):
    kinds=[k for k, in db.execute('SELECT DISTINCT kind FROM records')]
    if categories is not None:kinds=[k for k in kinds if k in categories]
    if not kinds:raise Issue('Archiv ist leer')
    dest.mkdir(parents=True)
    book=xlsxwriter.Workbook(str(dest/'Zepp.xlsx'),dict(constant_memory=True,strings_to_formulas=False,strings_to_urls=False,tmpdir=str(dest))) if 'Excel' in formats else None
    if book:head=book.add_format(dict(bg_color='#155965',font_color='white',bold=True))
    try:
        for kind in kinds:
            check()
            log('Export · '+kind)
            cols=['Zeit','BPM'] if kind=='Herzfrequenz' else list(dict.fromkeys(k for v, in db.execute('SELECT v FROM records WHERE kind=?',(kind,)) for k in json.loads(v)))
            if book and len(cols)>16384:raise Issue('Zu viele Excel-Spalten')
            from contextlib import ExitStack
            with ExitStack() as stack:
                if 'CSV' in formats:
                    w=csv.writer(stack.enter_context((dest/(kind+'.csv')).open('w',encoding='utf-8-sig',newline='')),delimiter=';')
                    w.writerow(list(map(safe,cols)))
                if 'JSON' in formats:
                    j=stack.enter_context((dest/(kind+'.json')).open('w',encoding='utf8'))
                    j.write('[')
                def sheet(part):
                    s=book.add_worksheet(kind[:26]+('_'+str(part) if part else ''))
                    s.freeze_panes(1,0)
                    s.set_column(0,len(cols)-1,21)
                    s.write_row(0,0,cols,head)
                    return s
                if book:s=sheet(0)
                for i,row in enumerate(rows(db,kind)):
                    if i%1000==0:check()
                    if 'JSON' in formats:j.write((',' if i else '')+js(row)+'\n')
                    vals=[row.get(c) for c in cols]
                    if 'CSV' in formats:w.writerow([safe(x) for x in vals])
                    if book:
                        pos=i%1048575
                        if i and not pos:s=sheet(i//1048575)
                        vals=[js(x) if isinstance(x,(dict,list)) else x for x in vals]
                        if any(isinstance(x,str) and len(x)>32767 for x in vals):log('⚠ Excel kürzt lange Felder · JSON für vollständige Werte verwenden')
                        s.write_row(pos+1,0,vals)
                if 'JSON' in formats:j.write(']')
    finally:
        if book:book.close()
