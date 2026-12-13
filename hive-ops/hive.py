#!/usr/bin/env python3
"""Local-only operational event board; no trading, agent execution or config writes."""
import argparse, datetime as dt, json, os, re, shutil, sqlite3, subprocess, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT=Path(__file__).resolve().parent
STATES=('queued','working','waiting_owner','waiting_dependency','review','rework','blocked','done','failed')
CATEGORIES=('engineering','routine','validation','review','deployment','research','coordination')
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}\Z')
# All labels are opaque references, not command lines, logs, or secrets.
def ident(s):
    if not ID.fullmatch(s): raise argparse.ArgumentTypeError('Use a short identifier (letters, digits, . _ : -)')
    return s

def connect(db):
    db=Path(db); db.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(db,timeout=5)
    c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, t REAL NOT NULL, task TEXT NOT NULL, actor TEXT NOT NULL, kind TEXT NOT NULL, state TEXT NOT NULL, category TEXT NOT NULL, ref TEXT NOT NULL)')
    c.commit(); return c

def add(db,task,actor,kind,state,category,ref,now=None):
    for value in (task,actor,ref): ident(value)
    if kind not in ('state','heartbeat','evidence','verification','probe'): raise ValueError('invalid kind')
    if state not in STATES or category not in CATEGORIES: raise ValueError('invalid state or category')
    with connect(db) as c:
        previous=c.execute('SELECT state,category FROM events WHERE task=? AND kind=\'state\' ORDER BY seq DESC LIMIT 1',(task,)).fetchone()
        if kind not in ('state','probe') and not previous: raise ValueError('register task with a state event first')
        if kind not in ('state','probe'): state,category=previous['state'],previous['category']
        c.execute('INSERT INTO events(t,task,actor,kind,state,category,ref) VALUES (?,?,?,?,?,?,?)',(time.time() if now is None else now,task,actor,kind,state,category,ref))

def snapshot(db, now=None):
    now=time.time() if now is None else now
    with connect(db) as c: rows=[dict(r) for r in c.execute('SELECT * FROM events ORDER BY seq')]
    groups={}; probe=None
    for r in rows:
        if r['kind']=='probe': probe=r; continue
        groups.setdefault(r['task'],[]).append(r)
    tasks=[]; by_actor={}
    for task,rs in groups.items():
        ss=[r for r in rs if r['kind']=='state']; last=ss[-1]; totals={k:0 for k in STATES}
        for i,r in enumerate(ss):
            until=ss[i+1]['t'] if i+1<len(ss) else now
            if r['state'] not in ('done','failed'):
                elapsed=max(0,until-r['t']); totals[r['state']]+=elapsed
                key=(r['actor'],r['category']); bucket=by_actor.setdefault(key,{k:0 for k in STATES}); bucket[r['state']]+=elapsed
        progress=max([last['t']]+[r['t'] for r in rs if r['kind']=='evidence' and r['actor']==last['actor']])
        pulse=max([last['t']]+[r['t'] for r in rs if r['kind'] in ('heartbeat','evidence') and r['actor']==last['actor']])
        active=last['state'] in ('working','review','rework')
        evidence=[r for r in rs if r['kind']=='evidence']; verified=[r for r in rs if r['kind']=='verification']
        # Matching artifact labels are attestations, not cryptographic identity verification.
        attest=bool(evidence and any(v['ref']==evidence[-1]['ref'] and v['actor']!=evidence[-1]['actor'] and v['seq']>evidence[-1]['seq'] for v in verified))
        tasks.append(dict(task=task,actor=last['actor'],state=last['state'],category=last['category'],ref=last['ref'],seconds={k:round(v) for k,v in totals.items()},age=round(max(0,now-last['t'])),pulse_age=round(max(0,now-pulse)),progress_age=round(max(0,now-progress)),alert=('STALE HEARTBEAT' if active and now-pulse>300 else 'NO REPORTED PROGRESS' if active and now-progress>600 else ''),attestation=attest,evidence=evidence[-1]['ref'] if evidence else None))
    return {'now':now,'tasks':tasks,'actors':[{'actor':a,'category':c,'seconds':{k:round(v) for k,v in s.items()}} for (a,c),s in sorted(by_actor.items())],'probe':probe,'recent':list(reversed(rows[-60:])),'source':'local self-reported event ledger; gateway probe is local CLI exit status only'}

def probe(db):
    exe=shutil.which('openclaw')
    if not exe: ref='cli_missing'; rc=2
    else:
        try:
            p=subprocess.run([exe,'gateway','status','--require-rpc'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20,check=False)
            rc=p.returncode; ref='rpc_probe_exit_'+str(rc).replace('-','neg')
        except subprocess.TimeoutExpired: ref='rpc_probe_timeout'; rc=124
        except OSError: ref='rpc_probe_exec_error'; rc=2
    add(db,'gateway','local_probe','probe','done' if rc==0 else 'failed','validation',ref)
    print(ref); return rc if 0<=rc<=125 else 1

def serve(db,port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{port}',f'localhost:{port}'):
                self.send_error(403); return
            if self.path=='/': data=(ROOT/'index.html').read_bytes(); typ='text/html; charset=utf-8'
            elif self.path=='/api': data=json.dumps(snapshot(db)).encode(); typ='application/json'
            else: self.send_error(404); return
            self.send_response(200); self.send_header('Content-Type',typ); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"); self.end_headers(); self.wfile.write(data)
        def log_message(self,*args): pass
    print(f'Hive Ops: http://127.0.0.1:{port}/',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',type=Path,default=ROOT/'state'/'events.sqlite3'); sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('event'); a.add_argument('--task',required=True,type=ident); a.add_argument('--actor',required=True,type=ident); a.add_argument('--kind',choices=('state','heartbeat','evidence','verification'),default='state'); a.add_argument('--state',choices=STATES,default='queued'); a.add_argument('--category',choices=CATEGORIES,default='routine'); a.add_argument('--ref',required=True,type=ident)
    s=sub.add_parser('serve'); s.add_argument('--port',type=int,default=8765)
    sub.add_parser('probe'); sub.add_parser('report'); w=sub.add_parser('watch'); w.add_argument('--interval',type=int,default=60); args=p.parse_args()
    if args.cmd=='event': add(args.db,args.task,args.actor,args.kind,args.state,args.category,args.ref)
    elif args.cmd=='serve': serve(args.db,args.port)
    elif args.cmd=='probe': return probe(args.db)
    elif args.cmd=='watch':
        if args.interval<30: p.error('interval must be at least 30 seconds')
        try:
            while True: probe(args.db); time.sleep(args.interval)
        except KeyboardInterrupt: return 0
    else: print(json.dumps(snapshot(args.db),indent=2))
    return 0
if __name__=='__main__': raise SystemExit(main())
