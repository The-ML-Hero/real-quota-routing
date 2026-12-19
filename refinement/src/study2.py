#!/usr/bin/env python3
"""Functional development check, then a separately frozen guarded-forecast study."""
import hashlib
import json
import pathlib
import subprocess
import sys
import time

ROOT=pathlib.Path(__file__).resolve().parents[1]
POLICIES=['least_queue','ready_gate','budget_compact','budget_guard','budget_guard_no_shared']


def run_block(name,args):
    output=ROOT/'results'/name
    with (ROOT/'results'/f'{name}.log').open('w') as log:
        subprocess.run([sys.executable,str(ROOT/'src/run.py'),'--output',str(output),'--load','.75',
                        '--rprobe','.5','--rremove','.1',*args],stdout=log,stderr=subprocess.STDOUT,check=True)
    subprocess.run([sys.executable,str(ROOT/'src/audit.py'),str(output)],check=True)


def main():
    progress=dict(status='development',completed=[]);state=ROOT/'results/progress.json'
    state.write_text(json.dumps(progress,indent=2))
    try:
        run_block('development',['--layout','shared','--seconds','4','--seeds','7191','7192','--policies',*POLICIES])
        files=[p for p in (ROOT/'src').iterdir() if p.suffix in ['.py','.c','.sh']]+[ROOT/'PROTOCOL.md',ROOT/'build/observer',ROOT/'build/observer.bpf.o']
        frozen={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        (ROOT/'results/freeze.json').write_text(json.dumps(dict(frozen_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),sha256=frozen),indent=2))
        blocks=[
            ('shared-batch1',['--layout','shared','--batch','1','--seconds','12','--seeds','7201','7202','7203','7204','7205','--policies',*POLICIES]),
            ('shared-batch4',['--layout','shared','--batch','4','--seconds','12','--seeds','7201','7202','7203','7204','7205','--policies',*POLICIES]),
            ('independent',['--layout','independent','--batch','1','--seconds','8','--seeds','7221','7222','7223','--policies',*POLICIES]),
            ('unrestricted',['--layout','none','--batch','1','--seconds','5','--seeds','7231','7232','7233','--policies','least_queue','budget_compact','budget_guard'])]
        progress['status']='running'
        for name,args in blocks:
            assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in frozen.items())
            progress['current']=name;state.write_text(json.dumps(progress,indent=2));run_block(name,args)
            progress['completed'].append(name)
        progress['status']='complete'
    except BaseException as e:progress.update(status='failed',error=repr(e));raise
    finally:state.write_text(json.dumps(progress,indent=2))


if __name__=='__main__':main()
