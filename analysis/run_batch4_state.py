#!/usr/bin/env python3
"""Repeat the observed-state control on real four-image MNIST jobs."""
import json
import pathlib
import time
from run_extensions import ROOT,block


def main():
    output=ROOT/'results/batch4-state-progress.json'
    progress=dict(status='waiting_for_other_extensions');output.write_text(json.dumps(progress))
    deadline=time.monotonic()+1200
    while time.monotonic()<deadline:
        previous=json.loads((ROOT/'results/extensions-progress.json').read_text())
        if previous['status']=='failed':raise RuntimeError('Earlier extension failed; not substituted')
        if previous['status']=='complete' and '"stats_fd_released":true' in (ROOT/'results/bpf-stats.jsonl').read_text():break
        time.sleep(.2)
    else:raise RuntimeError('Earlier extensions did not finish')
    progress['status']='running';output.write_text(json.dumps(progress))
    try:
        block('state-control-batch4',ROOT/'comparison/src/run.py',['--layout','shared','--period-ms','100',
              '--batch','4','--seconds','15','--seeds','7161','7162','7163','7164','7165',
              '--policies','least_queue','ready_gate','budget'])
        progress['status']='complete'
    except BaseException as e:progress.update(status='failed',error=repr(e));raise
    finally:output.write_text(json.dumps(progress,indent=2))


if __name__=='__main__':main()
