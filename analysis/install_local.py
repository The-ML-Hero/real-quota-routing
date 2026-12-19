"""Install reviewable code/reports; link large local evidence without copying it."""
import json
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = pathlib.Path('/home/nerona/edge-wasm-scheduler/research/real-quota-routing')
assert json.loads((ROOT / 'refinement/results/progress.json').read_text())['status'] == 'complete'
assert (ROOT / 'VERDICT.md').exists()
assert not TARGET.exists(), 'Refusing to overwrite an existing research artifact'
TARGET.mkdir(parents=True)
for directory in ['src', 'build', 'analysis', 'comparison/src', 'refinement/src', 'refinement/analysis']:
    shutil.copytree(ROOT / directory, TARGET / directory, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
for path in ROOT.iterdir():
    if path.is_file():shutil.copy2(path, TARGET / path.name)
for variant in ['comparison', 'refinement']:
    for path in (ROOT / variant).iterdir():
        if path.is_file():shutil.copy2(path, TARGET / variant / path.name)
    (TARGET / variant / 'build').symlink_to('../build', target_is_directory=True)
    if (ROOT / variant / 'results').exists():
        (TARGET / variant / 'results').symlink_to(ROOT / variant / 'results', target_is_directory=True)
for name in ['results', 'application']:
    (TARGET / name).symlink_to(ROOT / name, target_is_directory=True)
(TARGET / 'LOCAL-INSTALL.md').write_text(
    'Code, observer binaries and reports are copied here. Large raw results and exact '
    'application dependencies link to the workspace artifact at ' + str(ROOT) + '. '
    'This local convenience installation is not standalone. The verified reproducibility '
    'ZIP beside the workspace artifact is standalone and materializes its dependencies.\n')
print(TARGET)
