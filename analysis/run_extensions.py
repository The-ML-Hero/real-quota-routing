#!/usr/bin/env python3
"""Run declared validation extensions after the original study, sequentially."""
import hashlib
import json
import pathlib
import subprocess
import sys
import time

ROOT=pathlib.Path(__file__).resolve().parents[1]


def block(name,script,args):
    output=ROOT/'results'/name
    command=[sys.executable,str(script),'--output',str(output),
        '--data',str(ROOT/'results/mnist-test.npz'),'--events',str(ROOT/'results/live-events.jsonl'),
        '--mode',str(ROOT/'results/monitor-mode.txt'),'--load','.75','--rprobe','.5','--rremove','.1',*args]
    with (ROOT/'results'/f'{name}.log').open('w') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
    subprocess.run([sys.executable,str(ROOT/'src/audit.py'),str(output)],check=True)


def main():
    progress=dict(status='waiting_for_original_study',completed=[])
    state=ROOT/'results/extensions-progress.json'
    def save():state.write_text(json.dumps(progress,indent=2))
    save();deadline=time.monotonic()+1800
    while True:
        original=json.loads((ROOT/'results/heldout/progress.json').read_text())
        if original['status']=='complete':break
        if original['status']=='failed':raise RuntimeError('Original study failed; extensions not substituted')
        if time.monotonic()>deadline:raise RuntimeError('Original study did not finish before extension wait deadline')
        time.sleep(2)
    try:
        frozen=json.loads((ROOT/'results/heldout/freeze.json').read_text())['sha256']
        assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in frozen.items())
        progress.update(status='running',current='max-fan-primary');save()
        block('max-fan-primary',ROOT/'src/run.py',['--layout','shared','--period-ms','100','--batch','1',
              '--seconds','15','--seeds','7131','7132','7133','7134','7135','--policies','least_queue','budget'])
        progress['completed'].append('max-fan-primary');progress['current']='state-control';save()
        plan=json.loads((ROOT/'comparison/PLAN.json').read_text())
        assert all(hashlib.sha256((ROOT/'comparison/src'/p).read_bytes()).hexdigest()==h for p,h in plan['sha256'].items())
        block('state-control',ROOT/'comparison/src/run.py',['--layout','shared','--period-ms','100','--batch','1',
              '--seconds','15','--seeds','7141','7142','7143','7144','7145','--policies','least_queue','ready_gate','budget'])
        progress['completed'].append('state-control');progress['current']='kernel-cost';save()
        (ROOT/'results/bpf-stats-control.txt').write_text('on\n')
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            if '"stats_enabled":true' in (ROOT/'results/bpf-stats.jsonl').read_text():break
            time.sleep(.1)
        else:raise RuntimeError('Kernel CPU diagnostic did not enable: inspect bpf-stats.log')
        block('kernel-cost',ROOT/'src/run.py',['--layout','shared','--period-ms','100','--batch','1',
              '--seconds','10','--seeds','7151','7152','7153','--policies','least_queue_monitor_on'])
        progress['completed'].append('kernel-cost');progress['status']='complete'
    except BaseException as e:progress.update(status='failed',error=repr(e));raise
    finally:
        (ROOT/'results/bpf-stats-control.txt').write_text('quit\n');save()


if __name__=='__main__':main()
