from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
from itertools import islice
from contextlib import closing
from datetime import datetime
import csv,json,os,re
from openpyxl import load_workbook

def allowed(root,path):
    try:
        return (path.suffix.lower() in ('.csv','.json','.xlsx') and not path.name.startswith('~$')
                and path.is_file() and not path.is_symlink() and not path.parent.is_symlink()
                and not root.is_symlink() and not root.is_junction()
                and path.resolve(strict=True).parent==root.resolve()/path.parent.name
                and re.fullmatch(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-\d{6}',path.parent.name))
    except (OSError,RuntimeError):return False

def preview(path,index=0):
    if path.suffix.lower()=='.xlsx':
        with closing(load_workbook(path,read_only=True,data_only=True,keep_links=False)) as book:
            sheet=book.worksheets[index]
            return book.sheetnames,list(sheet.iter_rows(max_row=min(sheet.max_row or 51,51),max_col=min(sheet.max_column or 1,80),values_only=True))
    with path.open(encoding='utf-8-sig',newline='') as f:
        if path.suffix.lower()=='.csv':
            return [],list(islice(csv.reader(f,delimiter=';'),51))
        data=[]
        for _ in range(50):
            line=f.readline(1024*1024).strip()
            if line in ('',']','[]'):break
            data.append(json.loads(line[1:] if line[0] in '[,' else line))
        fields=list(dict.fromkeys(k for row in data for k in row))
        return [],[fields]+[[row.get(k) for k in fields] for row in data] if fields else []

class Viewer:
    def __init__(self,parent,base):
        self.root=base/'Exporte'
        self.win=w=tk.Toplevel(parent)
        w.title('Zepp  /  Meine Exporte')
        w.geometry('960x625')
        w.minsize(720,460)
        w.configure(bg='white',padx=16,pady=14)
        w.columnconfigure(0,weight=1)
        w.rowconfigure(1,weight=2)
        w.rowconfigure(3,weight=3)
        def bar(row):
            a=tk.Frame(w,bg='white')
            a.grid(row=row,column=0,sticky='ew',pady=6)
            return a
        top=bar(0)
        tk.Label(top,text='Meine Exporte',font=('Segoe UI',15,'bold'),bg='white',fg='#132f3d').pack(side='left')
        ttk.Button(top,text='Neu einlesen',command=self.reload).pack(side='right')
        self.term=tk.StringVar()
        ttk.Entry(top,textvariable=self.term,width=24).pack(side='right',padx=8)
        tk.Label(top,text='Datei oder Datum suchen',bg='white').pack(side='right')
        def grid(row,height):
            frame=tk.Frame(w)
            frame.grid(row=row,column=0,sticky='nsew')
            frame.rowconfigure(0,weight=1)
            frame.columnconfigure(0,weight=1)
            t=ttk.Treeview(frame,show='headings',selectmode='browse',height=height)
            t.grid(row=0,column=0,sticky='nsew')
            for axis in ('x','y'):
                b=ttk.Scrollbar(frame,orient='horizontal' if axis=='x' else 'vertical',command=getattr(t,axis+'view'))
                b.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
                t.configure(**{axis+'scrollcommand':b.set})
            return t
        self.files=t=grid(1,7)
        t['columns']=('file','date','type','size')
        for k,title,width in zip(t['columns'],['Datei','Exportiert am','Format','Größe'],[330,170,90,90]):
            t.heading(k,text=title,anchor='w')
            t.column(k,width=width)
        t.bind('<<TreeviewSelect>>',self.show)
        t.bind('<Double-1>',lambda e:self.open() if t.identify_row(e.y) else None)
        t.bind('<Return>',lambda e:self.open())
        tools=bar(2)
        self.title=tk.Label(tools,bg='white',fg='#006f67',font=('Segoe UI',11,'bold'))
        self.title.pack(side='left')
        self.sheet=ttk.Combobox(tools,state='readonly',width=22)
        self.sheet.bind('<<ComboboxSelected>>',lambda _:self.show(index=self.sheet.current()))
        ttk.Button(tools,text='Datei öffnen',style='Main.TButton',command=self.open).pack(side='right')
        ttk.Button(tools,text='Exportordner',command=lambda:self.open(True)).pack(side='right',padx=6)
        self.table=grid(3,10)
        self.hint=tk.Label(w,bg='white',anchor='w',fg='#415d67')
        self.hint.grid(row=4,column=0,sticky='ew',pady=(8,0))
        self.term.trace_add('write',lambda *_:self.filter())
        self.reload()

    def reload(self):
        self.entries=[]
        try:
            if self.root.is_dir():
                for folder in sorted(self.root.iterdir(),reverse=True):
                    if not folder.is_dir() or folder.name.endswith('.unvollständig'):continue
                    try:date=datetime.strptime(folder.name,'%Y-%m-%d_%H-%M-%S-%f').strftime('%d.%m.%Y %H:%M:%S')
                    except ValueError:continue
                    for p in sorted(folder.iterdir(),key=lambda x:(x.suffix!='.xlsx',x.name)):
                        if allowed(self.root,p):
                            size=p.stat().st_size
                            self.entries.append((p,(p.name,date,p.suffix[1:].upper(),f'{size/1024:.1f} KB')))
        except OSError:messagebox.showwarning('Exporte','Ein Exportordner konnte nicht gelesen werden.',parent=self.win)
        self.filter()

    def filter(self):
        t=self.files
        t.delete(*t.get_children())
        term=self.term.get().strip().casefold()
        for i,(p,values) in enumerate(self.entries):
            if term in (' '.join(values)+' '+p.parent.name).casefold():t.insert('','end',iid=str(i),values=values)
        ids=t.get_children()
        if ids:
            t.selection_set(ids[0])
            t.focus(ids[0])
            t.see(ids[0])
        else:self.show()

    def selected(self):
        sel=self.files.selection()
        if sel:
            path=self.entries[int(sel[0])][0]
            if allowed(self.root,path):return path

    def open(self,folder=False):
        p=self.selected()
        if not p:return messagebox.showinfo('Exporte','Bitte eine vorhandene Datei auswählen.',parent=self.win)
        try:os.startfile(str(p.parent if folder else p),'open')
        except OSError:messagebox.showerror('Öffnen fehlgeschlagen','Datei oder Windows-Standardprogramm prüfen.',parent=self.win)

    def show(self,event=None,index=0):
        t=self.table
        t.delete(*t.get_children())
        t['columns']=()
        self.sheet.pack_forget()
        p=self.selected()
        self.title.configure(text='Vorschau')
        if not p:
            self.hint.configure(text='Keine passenden Dateien.' if self.entries else 'Noch keine Exporte. Kategorien wählen und auf „Exportieren“ klicken.')
            return
        try:
            names,rows=preview(p,index)
            if names:
                self.sheet.configure(values=names)
                self.sheet.current(index)
                self.sheet.pack(side='left',padx=10)
            if not rows:
                self.hint.configure(text='Keine Datenzeilen vorhanden.')
                return
            t['columns']=tuple(f'c{i}' for i in range(min(80,len(rows[0]))))
            for key,head in zip(t['columns'],rows[0]):
                t.heading(key,text=str(head)[:70],anchor='w')
                t.column(key,width=max(130,min(260,10*len(str(head))+30)),stretch=False)
            for row in rows[1:]:
                t.insert('','end',values=['' if v is None else str(v)[:250].replace('\n',' ') for v in row[:80]])
            t.xview_moveto(0)
            self.hint.configure(text='Vorschau bis 50 Zeilen und 80 Spalten · Doppelklick oder Eingabetaste öffnet die vollständige Datei.')
        except Exception:
            self.hint.configure(text='Vorschau nicht verfügbar. Über „Datei öffnen“ im Standardprogramm ansehen.')
