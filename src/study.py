#!/usr/bin/env python3
"""Sequential frozen study. Never run blocks concurrently on the same host."""
import hashlib
import json
import pathlib
import subprocess
import sys
import time

ROOT=pathlib.Path(__file__).resolve().parents[1]


def main():
    study=ROOT/'results/heldout';study.mkdir(exist_ok=False)
    files=[p for p in (ROOT/'src').iterdir() if p.suffix in ['.py','.c','.sh']]+[ROOT/'PROTOCOL.md',ROOT/'build/observer',ROOT/'build/observer.bpf.o']
    frozen={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    (study/'freeze.json').write_text(json.dumps(dict(frozen_at=time.time(),sha256=frozen),indent=2))
    policies=['least_queue','group_work','latency','hcl_direct','prequal','budget_no_shared','budget']
    seeds=['7101','7102','7103','7104','7105']
    blocks=[
        ('shared-100ms-batch1',['--layout','shared','--period-ms','100','--batch','1','--seconds','18','--seeds',*seeds,'--policies',*policies]),
        ('shared-25ms-batch1',['--layout','shared','--period-ms','25','--batch','1','--seconds','18','--seeds',*seeds,'--policies',*policies]),
        ('independent-100ms-batch1',['--layout','independent','--period-ms','100','--batch','1','--seconds','18','--seeds',*seeds,'--policies',*policies]),
        ('shared-100ms-batch4',['--layout','shared','--period-ms','100','--batch','4','--seconds','18','--seeds',*seeds,'--policies',*policies]),
        ('monitoring',['--layout','shared','--seconds','10','--seeds',*seeds,'--policies','least_queue','least_queue_monitor_on']),
        ('unrestricted',['--layout','none','--seconds','5','--seeds','7111','7112','7113','--policies','least_queue','latency','budget']),
        ('longer-primary',['--layout','shared','--seconds','45','--seeds','7121','7122','--policies','least_queue','budget']),
    ]
    progress=dict(status='running',completed=[],blocks=[name for name,_ in blocks],started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
    try:
        for name,args in blocks:
            for filename,digest in frozen.items():
                if hashlib.sha256((ROOT/filename).read_bytes()).hexdigest()!=digest:raise RuntimeError(f'Frozen source changed: {filename}')
            progress['current']=name;(study/'progress.json').write_text(json.dumps(progress,indent=2))
            command=[sys.executable,str(ROOT/'src/run.py'),'--output',str(study/name),'--load','.75','--rprobe','.5','--rremove','.1',*args]
            with (study/f'{name}.log').open('w') as log:
                subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
            subprocess.run([sys.executable,str(ROOT/'src/audit.py'),str(study/name)],check=True)
            progress['completed'].append(name)
        progress['status']='complete'
    except BaseException as e:
        progress.update(status='failed',error=repr(e));raise
    finally:
        progress['updated_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
        (study/'progress.json').write_text(json.dumps(progress,indent=2))


if __name__=='__main__':main()
