from archive import *
import zipfile,xml.etree.ElementTree as ET
def run_tests(app):
    from __main__ import protect,reveal
    assert reveal(protect('test'))=='test'
    assert app.r.winfo_reqheight()<=app.r.winfo_height(),(app.r.winfo_reqwidth(),app.r.winfo_reqheight())
    app.auto.set(True)
    app.schedule()
    assert app.timer
    app.auto.set(False)
    app.schedule()
    assert not app.timer
    app.q.put(('', '123'))
    app.r.after(200,app.r.quit)
    app.r.mainloop()
    assert app.uid.get()=='123'
    app.token.insert(0,'local-test')
    assert not app.uid.get()
    for path in ['/v1/data/band_data.json','/v1/sport/run/history.json','/v1/sport/run/detail.json']:
        assert validate(path,{'code':1,'data':[]})['data']==[]
        try:validate(path,{'code':-50000,'data':[]})
        except Issue:pass
        else:raise AssertionError()
    assert account({'items':[{'userId':'123'}]})=='123'
    assert account({'data':[{'uid':123}]})=='123'
    assert not account({'id':123})
    def fake(path,p,*args):
        if path.endswith('/profile'):raise Issue('unavailable')
        if path.endswith('events'):
            return dict(items=[dict(timestamp=1700000000000,value=dict(samples=[dict(foodLogId=str(i),foodName='Apfel',energy=95,protein=0.36,mealType=3) for i in range(2)]))])
        if 'history' in path:
            k=p.get('trackid',1700000000)
            return dict(data=dict(summary=[dict(trackid=k,source=1)],next=-1 if 'trackid' in p else k-1))
        if 'detail.json' in path:return dict(data={'gps':[]})
        if 'weight' in path:
            assert '/123/' in path
            return dict(items=[dict(generatedTime=1700000000,summary=dict(weight=78.5,fatRate=20))])
        obj=dict(stp=dict(ttl=8500),slp=dict(dp=60,lt=300,rhr=57))
        return dict(data=[dict(date_time='2024-01-02',uid=123,summary=base64.b64encode(js(obj).encode()).decode(),data_hr=base64.b64encode(bytes([255,0,66,72])).decode())])
    db=connect(app.folder)
    log=[]
    check=lambda:None
    for _ in range(2):sync(db,fake,date.today(),'',log.append,check)
    assert '⚠' not in str(log),log
    assert list(rows(db,'Tagessummen'))[0]['kcal']==190
    assert list(rows(db,'Aktivität'))[0]['Schritte']==8500
    assert list(rows(db,'Schlaf'))[0]['Ruhepuls']==57
    assert len(list(rows(db,'Trainingsdetails')))==2
    assert list(rows(db,'Körper'))[0]['Gewicht kg']==78.5
    arc=app.base/'archive.zip'
    with pyzipper.AESZipFile(arc,'w',encryption=pyzipper.WZ_AES) as z:
        z.setpassword(b'test')
        z.writestr('folder/BODY_2024.csv','Date;Value\n2024;=1+1\n')
    for _ in range(2):assert ingest(db,arc,'test',check)==1
    assert db.execute('select count(*) from records where kind like "Import%"').fetchone()[0]==1
    dest=app.base/'results'
    export(db,dest,['Excel','CSV','JSON'],log.append,check)
    assert len(json.loads((dest/'Herzfrequenz.json').read_text(encoding='utf8')))==2
    assert "'=1+1" in next(dest.glob('Import*.csv')).read_text(encoding='utf-8-sig')
    with zipfile.ZipFile(dest/'Zepp.xlsx') as z:
        assert not z.testzip()
        for f in z.namelist():
            if f.endswith('.xml'):ET.fromstring(z.read(f))
    db.close()
    app.refresh()
    assert app.summary.size()==9
    testdb=connect(app.base/'pages')
    def pages(path,params,server):
        assert params['limit']==200
        end=params.get('toTime',501)
        return dict(items=[dict(generatedTime=1700000000+i,summary=dict(weight=75)) for i in range(end,max(0,end-200),-1)],next=max(0,end-200))
    for _ in range(2):
        assert weights(testdb,pages,'123',log.append,check)==501
        assert testdb.execute('select count(*) from records').fetchone()[0]==501
    def stuck(path,params,server):return pages(path,{'limit':200},server)
    try:weights(testdb,stuck,'123',log.append,check)
    except Issue:pass
    else:raise AssertionError()
    testdb.close()

    history=connect(app.base/'history')
    today=date.today()
    first=today-timedelta(days=64)
    def intervals(stream,day=today):
        return list(pending(history,stream,first,day))
    assert len(intervals('summary'))==3 and len(intervals('detail'))==10
    def interrupted(path,p,*args):
        if p.get('query_type')=='detail' and p['to_date']==str(today-timedelta(days=14)):
            raise Issue('test')
        return fake(path,p,*args)
    sync(history,interrupted,first,'123',log.append,check)
    history.close()
    history=connect(app.base/'history')
    recent=(today-timedelta(days=6),today)
    assert intervals('summary')==[recent]
    assert intervals('detail')[1][1]==today-timedelta(days=14)
    sync(history,fake,first,'123',log.append,check)
    assert intervals('detail')==[recent]
    assert intervals('summary',today+timedelta(days=12))==[(today+timedelta(days=1),today+timedelta(days=12))]
    assert list(pending(history,'summary',first-timedelta(days=1),today))[-1]==(first-timedelta(days=1),first-timedelta(days=1))
    history.close()

    from contextlib import closing
    from viewer import preview
    from unittest.mock import patch
    app.select_all(False)
    app.run('export')
    assert not app.busy
    names=['Körper','Schlaf']
    for k in names:app.summary.selection_set(app.categories.index(k))
    app.refresh()
    assert app.selected_categories()==names
    dest=app.base/'Exporte'/'2025-01-02_12-00-00-000001'
    with closing(connect(app.folder)) as db:
        export(db,dest,['Excel','CSV','JSON'],log.append,check,names)
    assert sorted(p.name for p in dest.iterdir())==['Körper.csv','Körper.json','Schlaf.csv','Schlaf.json','Zepp.xlsx']
    assert preview(dest/'Zepp.xlsx',1)[0]==names
    for p in dest.iterdir():assert len(preview(p)[1])==2
    (dest/'ignore.exe').touch()
    dest.with_name(dest.name+'.unvollständig').mkdir()
    app.exports()
    app.r.update()
    view=app.viewer
    assert len(view.entries)==5 and len(view.table.get_children())==1
    view.term.set('Körper.csv')
    app.r.update()
    assert len(view.files.get_children())==1
    with patch('viewer.os.startfile') as launch:
        view.open()
        launch.assert_called_once_with(str(dest/'Körper.csv'),'open')
    view.win.destroy()

    meals=connect(app.base/'meals')
    ts=1700006400000
    def foods(path,p,host):
        stamp=p['from'] or ts
        samples=[dict(foodLogId='shared',energy=50,mealtime=ts-3600000,protein=2)]*2
        return dict(items=[dict(timestamp=stamp,value=dict(samples=samples))],next=ts+86400000 if stamp==ts else 0)
    put(meals,'Ernährung','shared','2023-11-14',{'kcal':50})
    for _ in range(2):
        with meals:food(meals,food_history(foods,lambda a:a,log.append,check))
    assert len(list(rows(meals,'Ernährung')))==4
    totals=list(rows(meals,'Tagessummen'))
    assert len(totals)==2 and all(r['kcal']==100 and r['Eiweiß g']==4 for r in totals)
    def repeat(path,p,host):return foods(path,{'from':0},host)
    try:
        with meals:food(meals,food_history(repeat,lambda a:a,log.append,check))
    except Issue:pass
    else:raise AssertionError()
    assert totals==list(rows(meals,'Tagessummen'))
    meals.close()
