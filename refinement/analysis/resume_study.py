"""Resume the frozen study after the user-requested overnight pause."""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from study2 import run_block, POLICIES

state = ROOT / 'results/progress.json'
progress = dict(status='running', completed=['shared-batch1'])
frozen = json.loads((ROOT / 'results/freeze.json').read_text())['sha256']
blocks = [
    ('shared-batch4', ['--layout','shared','--batch','4','--seconds','12','--seeds','7201','7202','7203','7204','7205','--policies',*POLICIES]),
    ('independent', ['--layout','independent','--batch','1','--seconds','8','--seeds','7221','7222','7223','--policies',*POLICIES]),
    ('unrestricted', ['--layout','none','--batch','1','--seconds','5','--seeds','7231','7232','7233','--policies','least_queue','budget_compact','budget_guard']),
]
try:
    for name, args in blocks:
        assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h for p,h in frozen.items())
        progress['current'] = name
        state.write_text(json.dumps(progress, indent=2))
        run_block(name, args)
        progress['completed'].append(name)
    progress['status'] = 'complete'
except BaseException as error:
    progress.update(status='failed', error=repr(error))
    raise
finally:
    state.write_text(json.dumps(progress, indent=2))
