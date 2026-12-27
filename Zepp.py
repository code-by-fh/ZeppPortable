from viewer import Viewer
from archive import *
import os,sys,threading,queue,webbrowser,win32crypt,tempfile
import tkinter as tk
from tkinter import ttk,messagebox,filedialog,simpledialog
from contextlib import closing
BASE=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
PORTAL='https://user.huami.com/privacy2/index.html?loginPlatform=web&platform_app=com.xiaomi.hm.health'
def protect(token):
    return win32crypt.CryptProtectData(token.encode(),'Zepp',None,None,None,1)
def reveal(blob):
    return win32crypt.CryptUnprotectData(blob,None,None,None,1)[1].decode()
class App:
    def __init__(self,r,base):
        self.r=r
        self.base=base
        self.folder=base/'Daten'
        self.secret=self.folder/'Sitzung.bin'
        self.busy=False
        self.q=queue.Queue()
        self.stop=threading.Event()
        self.timer=None
        r.title('Zepp  |  All-in-One Downloader 1.5')
        r.geometry('900x690')
        r.minsize(790,630)
        bg='#edf3f4'
        ink='#132f3d'
        teal='#006f67'
        r.configure(bg=bg)
        r.option_add('*Font','{Segoe UI} 10')
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('TButton',background='#e3eeef',foreground=ink,borderwidth=0,padding=(11,8))
        style.map('TButton',background=[('active','#cddfe1')])
        style.configure('Main.TButton',background=teal,foreground='white')
        style.map('Main.TButton',background=[('active','#005952')])
        style.configure('TCheckbutton',background='white',foreground=ink)
        style.map('TCheckbutton',background=[('active','white')])
        style.configure('TEntry',padding=6)
        bar=tk.Frame(r,bg=ink,padx=24,pady=16)
        bar.pack(fill='x')
        tk.Label(bar,text='Zepp  /  Datenarchiv',font=('Segoe UI',18,'bold'),bg=ink,fg='white').pack(side='left')
        tk.Label(bar,text='PORTABLE    •    WINDOWS',font=('Segoe UI',9,'bold'),bg=ink,fg='#84ded0').pack(side='right')
        main=tk.Frame(r,bg=bg)
        main.pack(fill='both',expand=True,padx=16,pady=16)
        main.columnconfigure(0,weight=1,uniform='a')
        main.columnconfigure(1,weight=1,uniform='a')
        main.rowconfigure(0,weight=1)
        def panel(i):
            f=tk.Frame(main,bg='white',padx=18,pady=14)
            f.grid(row=0,column=i,sticky='nsew',padx=(0,7) if not i else (7,0))
            return f
        l,h=panel(0),panel(1)
        def label(p,t,b=False):
            a=tk.Label(p,text=t,bg='white',fg=ink,font=('Segoe UI',13,'bold') if b else ('Segoe UI',10),anchor='w',justify='left')
            a.pack(fill='x',pady=(5,3))
            return a
        def line(p):
            a=tk.Frame(p,bg='white')
            a.pack(fill='x',pady=4)
            return a
        def btn(p,t,f,strong=False):
            a=ttk.Button(p,text=t,command=f,style='Main.TButton' if strong else 'TButton')
            a.pack(side='left',padx=(0,6))
            return a
        label(l,'01   Zepp verbinden',True)
        a=line(l)
        btn(a,'Zepp-Portal öffnen',lambda:webbrowser.open(PORTAL))
        btn(a,'Token & ID finden',self.help)
        label(l,'App-Token aus deiner Zepp-Sitzung')
        self.tokenvar=tk.StringVar()
        self.token=ttk.Entry(l,show='•',textvariable=self.tokenvar)
        self.token.pack(fill='x')
        self.keep=tk.BooleanVar()
        a=line(l)
        ttk.Checkbutton(a,text='Für Windows-Konto merken',variable=self.keep).pack(side='left')
        btn(a,'Vergessen',self.forget)
        a=line(l)
        for t,k,v in [('Zepp-ID (automatisch)','uid',''),('Historie ab','start','2014-01-01')]:
            b=tk.Frame(a,bg='white')
            b.pack(side='left',fill='x',expand=True,padx=(0,6))
            label(b,t)
            e=ttk.Entry(b,width=14)
            e.pack(fill='x')
            e.insert(0,v)
            setattr(self,k,e)
        self.tokenvar.trace_add('write',lambda *_:self.uid.delete(0,'end'))
        self.settings=self.folder/'startdatum.txt'
        if self.settings.is_file():
            try:
                saved=date.fromisoformat(self.settings.read_text(encoding='ascii').strip())
                self.start.delete(0,'end')
                self.start.insert(0,saved.isoformat())
            except (OSError,ValueError):pass
        self.details=tk.BooleanVar(value=True)
        ttk.Checkbutton(l,text='Trainingsdetails inklusive GPS abrufen',variable=self.details).pack(anchor='w',pady=4)
        a=line(l)
        self.auto=tk.BooleanVar()
        ttk.Checkbutton(a,text='Automatisch alle',variable=self.auto,command=self.schedule).pack(side='left')
        self.interval=ttk.Combobox(a,values=['1 Stunde','6 Stunden','24 Stunden'],state='readonly',width=12)
        self.interval.current(2)
        self.interval.pack(side='left',padx=5)
        self.interval.bind('<<ComboboxSelected>>',lambda _:self.schedule())
        label(l,'Erst Historie, danach Lücken und letzte 7 Tage')
        a=line(l)
        btn(a,'Synchronisieren',lambda:self.run('sync'),True)
        btn(a,'Nur Gewicht',lambda:self.run('weight'))
        ttk.Separator(l).pack(fill='x',pady=10)
        label(l,'Offizielles Zepp-Archiv ergänzen',True)
        btn(line(l),'ZIP oder CSV importieren',self.choose)
        self.viewer=None
        self.categories=[]
        a=line(h)
        btn(a,'Alle',lambda:self.select_all(True))
        btn(a,'Keine',lambda:self.select_all(False))
        self.count=tk.Label(a,bg='white',fg=ink,font=('Segoe UI',10,'bold'))
        self.count.pack(side='right')
        box=line(h)
        box.pack_configure(fill='both',expand=True)
        self.summary=tk.Listbox(box,bg='#f2f7f7',fg=ink,relief='flat',height=7,highlightthickness=0,font=('Segoe UI',10),selectmode='multiple',exportselection=False,selectbackground=teal,selectforeground='white')
        scroll=ttk.Scrollbar(box,command=self.summary.yview)
        scroll.pack(side='right',fill='y')
        self.summary.configure(yscrollcommand=scroll.set)
        self.summary.pack(side='left',fill='both',expand=True)
        self.summary.bind('<<ListboxSelect>>',lambda _:self.selection_count())
        a=line(h)
        self.formats={f:tk.BooleanVar(value=True) for f in ('Excel','CSV','JSON')}
        for f,v in self.formats.items():ttk.Checkbutton(a,text=f,variable=v).pack(side='left',padx=4)
        a=line(h)
        btn(a,'Exportieren',lambda:self.run('export'),True)
        btn(a,'Meine Exporte',self.exports)
        btn(a,'Ordner öffnen',lambda:os.startfile(self.base))
        label(h,'Verlauf',True)
        self.log=tk.Text(h,height=7,wrap='word',relief='flat',bg='#f2f7f7',fg=ink,padx=8,pady=6,state='disabled')
        self.log.pack(fill='both',expand=True)
        a=line(h)
        self.progress=ttk.Progressbar(a,mode='indeterminate')
        self.progress.pack(side='left',fill='x',expand=True,padx=(0,10))
        btn(a,'Abbrechen',self.stop.set)
        self.note('Bereit. Archiv und Exporte liegen unverschlüsselt neben der EXE. Pro Konto einen eigenen Ordner verwenden.')
        if self.secret.exists():
            try:
                self.token.insert(0,reveal(self.secret.read_bytes()))
                self.keep.set(True)
            except Exception:self.note('Gespeicherte Sitzung nicht lesbar. Bitte neu anmelden.')
        self.refresh()
        self.poll()
        r.protocol('WM_DELETE_WINDOW',self.close)
    def help(self):
        messagebox.showinfo('App-Token und Zepp-ID','App-Token (apptoken)\n1. „Zepp-Portal öffnen“ anklicken. Im Browser „Daten exportieren“ wählen und bei Zepp anmelden.\n2. F12 drücken und „Netzwerk“ öffnen. Erneut „Daten exportieren“ wählen. Eine Zepp-Anfrage anklicken und unter „Anfrageheader“ oder „Cookies“ nach apptoken suchen.\n3. Nur den Wert ins Feld „App-Token“ kopieren. Zwischenablage und Verlauf leeren. Den Token wie ein Passwort schützen.\n\nZepp-ID (Benutzer-ID)\nDas Feld zunächst leer lassen und „Synchronisieren“ wählen. Die App erkennt die ID beim Abruf. Falls sie fehlt, in der Zepp-App auf der Startseite oben rechts das Profil öffnen. Die Zahl unter dem Profilbild eintragen und erneut synchronisieren.\n\nEine separate App-ID brauchst du nicht.',parent=self.r)
    def close(self):
        if self.busy:
            self.stop.set()
            self.note('Abbruch angefordert. Nach Abschluss erneut schließen.')
        else:self.r.destroy()
    def forget(self):
        try:self.secret.unlink(missing_ok=True)
        except OSError:return self.note('Sitzungsdatei konnte nicht gelöscht werden.')
        self.keep.set(False)
        self.token.delete(0,'end')
        self.auto.set(False)
        self.schedule()
        self.note('Lokale Anmeldung entfernt.')
    def schedule(self):
        if self.timer:self.r.after_cancel(self.timer)
        self.timer=None
        if self.auto.get():
            delay=int(self.interval.get().split()[0])*3600000
            self.timer=self.r.after(delay,self.tick)
            self.note('Nächster Abruf um '+(datetime.now()+timedelta(milliseconds=delay)).strftime('%d.%m. %H:%M'))
    def tick(self):
        self.timer=None
        if not self.busy:self.run('sync')
        self.schedule()
    def note(self,t):
        self.log.configure(state='normal')
        self.log.insert('end',time.strftime('%H:%M  ')+t+'\n')
        if int(self.log.index('end').split('.')[0])>500:self.log.delete('1.0','50.0')
        self.log.see('end')
        self.log.configure(state='disabled')
    def exports(self,new=False):
        if self.viewer is None or not self.viewer.win.winfo_exists():
            self.viewer=Viewer(self.r,self.base)
        else:
            if new:self.viewer.term.set('')
            self.viewer.reload()
            self.viewer.win.deiconify()
            self.viewer.win.lift()
    def selected_categories(self):
        return [self.categories[i] for i in self.summary.curselection() if i<len(self.categories)]
    def selection_count(self):
        self.count.configure(text=f'{len(self.selected_categories())} von {len(self.categories)} Kategorien')
    def select_all(self,enabled):
        if enabled and self.categories:self.summary.selection_set(0,'end')
        else:self.summary.selection_clear(0,'end')
        self.selection_count()
    def refresh(self):
        selected=set(self.selected_categories())
        all_selected=len(selected)==len(self.categories)
        self.summary.delete(0,'end')
        self.categories=[]
        if (self.folder/'Archiv.sqlite').exists():
            try:
                with closing(connect(self.folder)) as db:
                    for k,n in db.execute('SELECT kind,count(*) FROM records GROUP BY kind ORDER BY kind'):
                        self.categories.append(k)
                        self.summary.insert('end',f'  {k}     {n:,}'.replace(',','.')+(' Tage' if k=='Herzfrequenz' else ''))
                        if all_selected or k in selected:self.summary.selection_set('end')
            except Exception:self.note('Archiv nicht lesbar.')
        if not self.categories:self.summary.insert('end','  Noch keine Daten')
        self.selection_count()
    def poll(self):
        for i in range(100):
            try:t=self.q.get_nowait()
            except queue.Empty:break
            if isinstance(t,Path):
                self.exports(new=True)
            elif isinstance(t,tuple):
                if self.token.get().strip()==t[0]:
                    self.uid.delete(0,'end')
                    self.uid.insert(0,t[1])
            elif t is None:
                self.busy=False
                self.progress.stop()
                self.refresh()
            else:self.note(t)
        self.r.after(100,self.poll)
    def choose(self):
        if self.busy:return
        p=filedialog.askopenfilename(filetypes=[('Zepp-Export','*.zip *.csv')])
        if not p:return
        pw=''
        if p.lower().endswith('.zip'):
            pw=simpledialog.askstring('ZIP','Archivpasswort, falls erforderlich',show='•')
            if pw is None:return
        self.run('import',Path(p),pw)
    def run(self,mode,path=None,pw=''):
        if self.busy:return self.note('Ein Vorgang läuft bereits.')
        token=self.token.get().strip()
        uid=self.uid.get().strip()
        details=self.details.get()
        formats=[f for f,v in self.formats.items() if v.get()]
        categories=self.selected_categories()
        if mode=='export' and not categories:return self.note('Bitte mindestens eine Kategorie auswählen.')
        if mode=='export' and not formats:return self.note('Bitte ein Format wählen.')
        if mode in ('sync','weight'):
            if not token or not token.isascii() or not token.isprintable():return self.note('Gültigen App-Token eingeben.')
            if uid and not uid.isdigit():return self.note('Zepp-ID muss numerisch sein.')
            try:
                start=date.fromisoformat(self.start.get()) if mode=='sync' else date.today()
                if start>date.today():raise ValueError
            except ValueError:return self.note('Startdatum prüfen · JJJJ-MM-TT')
            try:
                self.folder.mkdir(exist_ok=True)
                if mode=='sync':self.settings.write_text(start.isoformat(),encoding='ascii')
                if self.keep.get():self.secret.write_bytes(protect(token))
                else:self.secret.unlink(missing_ok=True)
            except Exception:return self.note('Sitzung nicht speicherbar. Ordnerrechte prüfen.')
        self.busy=True
        self.stop.clear()
        self.progress.start()
        def check():
            if self.stop.is_set():raise Cancel()
        def task():
            warnings=False
            def log(t):
                nonlocal warnings
                if '⚠' in t:warnings=True
                self.q.put(t)
            try:
                with closing(connect(self.folder)) as db:
                    if mode=='import':log(str(ingest(db,path,pw,check))+' CSV-Zeilen verarbeitet.')
                    elif mode=='export':
                        dest=self.base/'Exporte'/datetime.now().strftime('%Y-%m-%d_%H-%M-%S-%f')
                        partial=dest.with_name(dest.name+'.unvollständig')
                        export(db,partial,formats,log,check,categories)
                        partial.rename(dest)
                        self.q.put(dest)
                        log('Exporte / '+dest.name)
                    else:sync(db,client(token),start,uid,log,check,details,lambda u:self.q.put((token,u)),only_weight=mode=='weight')
                log('Mit Warnungen beendet. Verlauf prüfen.' if warnings else 'Vorgang beendet.')
            except Cancel:log('Abgebrochen. Bereits gespeicherte Abschnitte bleiben erhalten.')
            except Exception as e:log('Fehler · '+explain(e)+(' · ZIP-Passwort prüfen' if mode=='import' else ''))
            finally:self.q.put(None)
        threading.Thread(target=task,daemon=True).start()

if __name__=='__main__':
    test='--selftest' in sys.argv
    if test:
        from checks import run_tests
        with tempfile.TemporaryDirectory() as td:
            root=tk.Tk()
            app=App(root,Path(td))
            root.update()
            run_tests(app)
            root.destroy()
        (BASE/'Selbsttest.txt').write_text('OK: GUI, DPAPI, simulierte API, SQLite, ZIP, CSV, JSON, XLSX, Timer',encoding='utf8')
    else:
        root=tk.Tk()
        app=App(root,BASE)
        root.mainloop()
