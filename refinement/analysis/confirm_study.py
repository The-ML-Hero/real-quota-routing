"""One prospectively recorded fresh-seed, longer-run confirmation."""
import hashlib
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from study2 import run_block

assert json.loads((ROOT/'results/progress.json').read_text())['status']=='complete'
frozen=json.loads((ROOT/'results/freeze.json').read_text())['sha256']
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in frozen.items())
state=ROOT/'results/confirmation-progress.json'
assert not state.exists(), 'Refusing to overwrite confirmation results'
plan=ROOT/'CONFIRMATION.md'
progress=dict(status='running',declared_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
              plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
              runner_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
              frozen_sources_verified=True)
state.write_text(json.dumps(progress,indent=2))
try:
    run_block('confirmation-batch4',['--layout','shared','--batch','4','--seconds','30',
        '--seeds','7301','7302','7303','7304','7305',
        '--policies','least_queue','ready_gate','budget_guard','budget_guard_no_shared'])
    progress['status']='complete'
except BaseException as error:
    progress.update(status='failed',error=repr(error))
    raise
finally:
    state.write_text(json.dumps(progress,indent=2))
