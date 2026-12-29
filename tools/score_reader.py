"""score.py set.json [route]: '|' any of, '&' all, leading ! must not contain"""
import json,re,sys,os,time
os.environ.update(MORE_MINERS='1', READER_ROUTES='')
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'miner')); import server,reader
def text(a): return f"{a.get('verdict')} | "+str(a.get('summary') or a.get('explanation') or a.get('answer') or '')
def mark(a,w):
    s=text(a)
    if a['verdict']=='Unclear': return 'right' if w[0]=='!' or 'Unclear' in w.split('|') else 'unclear'  # 'no window is stated' must not count for a wanted 'no'
    has=lambda x: re.search(rf"(?<![\w,.]){re.escape(x)}(?![\w]|,\d|\.\d)",s,re.I)
    ok=not has(w[1:]) if w[0]=='!' else all(any(has(x) for x in p.split('|')) for p in w.split('&'))
    return 'right' if ok else 'unclear' if a['verdict']=='Unclear' else 'WRONG'
T=time.time()
for m,qs in json.load(open(sys.argv[1])).items():
    if len(sys.argv)>2 and m not in sys.argv[2]: continue
    old,new={},{}; print('==',m)
    for i,(q,w) in enumerate(qs,1):
        base=server.ROUTES['/'+m][1]
        os.environ.pop('READER_KEY',None); a=base(q); os.environ['READER_KEY']='token'; b=server.helped('/'+m,base)(q) 
        x,y=mark(a,w),mark(b,w); old.setdefault(x,[]).append(i); new.setdefault(y,[]).append(i)
        if '-v' in sys.argv or b.get('read_by') or y=='WRONG': print(i,q[:200],'|WANT',w,'\n  ',x,text(a)[:150],*(['\n  AI',y,text(b)[:170]] if b.get('read_by') else []))
    print(m,'rules',{k:len(v) for k,v in old.items()},old,'\n   with AI',{k:len(v) for k,v in new.items()},new)
if server.GUARD: print('USD %.4f'%server.GUARD.spent)
