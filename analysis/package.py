#!/usr/bin/env python3
"""Package stopped, audited study files and the exact inference dependencies."""
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import shutil
import subprocess
import time
import zipfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
PROJECT=pathlib.Path('/home/nerona/edge-wasm-scheduler')


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while block:=f.read(2**20):h.update(block)
    return h.hexdigest()


def main():
    assert json.loads((ROOT/'results/heldout/progress.json').read_text())['status']=='complete'
    assert json.loads((ROOT/'results/extensions-progress.json').read_text())['status']=='complete'
    assert json.loads((ROOT/'results/batch4-state-progress.json').read_text())['status']=='complete'
    assert (ROOT/'analysis/results.json').exists()
    assert 'ringbuf_drops=' in (ROOT/'results/live-observer.log').read_text(),'Stop observer before packaging'
    assert '"stats_fd_released":true' in (ROOT/'results/bpf-stats.jsonl').read_text()
    assert (ROOT/'results/host-monitor-stop').exists(),'Stop diagnostic writer before packaging'
    revision=ROOT/'refinement'
    if revision.exists():
        assert json.loads((revision/'results/progress.json').read_text())['status']=='complete'
        if (revision/'results/confirmation-progress.json').exists():
            assert json.loads((revision/'results/confirmation-progress.json').read_text())['status']=='complete'
        assert (revision/'analysis/results.json').exists()
        assert 'ringbuf_drops=' in (revision/'results/live-observer.log').read_text(),'Stop revised observer before packaging'
        assert (revision/'results/host-monitor-stop').exists(),'Stop revised diagnostic writer before packaging'
    application=ROOT/'application';application.mkdir(exist_ok=True)
    names=['.tools/wasmtime','.build/inference.wasm','configs/models/mnist-mlp-v1.bin',
        'configs/models/mnist-mlp-v1.json','.build/mnist/t10k-images-idx3-ubyte.gz','.build/mnist/t10k-labels-idx1-ubyte.gz']
    dependencies={}
    for name in names:
        original=PROJECT/name;target=application/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(original,target);dependencies[name]=digest(target)
    measured=json.loads((ROOT/'results/heldout/shared-100ms-batch1/metadata.json').read_text())
    assert dependencies['.build/inference.wasm']==measured['model_sha256'],'Application binary changed after measurement'
    assert digest(ROOT/'results/mnist-test.npz')==measured['dataset_sha256'],'Test dataset changed after measurement'
    source_commit=subprocess.check_output(['git','-C',str(PROJECT),'rev-parse','HEAD'],text=True).strip()
    dirty=subprocess.check_output(['git','-C',str(PROJECT),'status','--porcelain','--untracked-files=no'],text=True).strip()
    subprocess.run(['git','-C',str(PROJECT),'archive','--format=tar.gz',f'--output={application / "source.tar.gz"}',source_commit],check=True)
    evidence=dict(created_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),platform=platform.uname()._asdict(),
        python=platform.python_version(),numpy=importlib.metadata.version('numpy'),matplotlib=importlib.metadata.version('matplotlib'),
        application_source_commit=source_commit,application_tracked_changes=dirty,dependencies_sha256=dependencies,
        artifact_scope='Original and revised real-quota studies, interrupted runs, development attempts, declared extensions, raw outcomes and exact inference runtime/model dependencies; no external publishing')
    (ROOT/'BUILD-ENVIRONMENT.json').write_text(json.dumps(evidence,indent=2))
    (ROOT/'requirements-versions.txt').write_text(f"numpy=={evidence['numpy']}\nmatplotlib=={evidence['matplotlib']}\n")
    (application/'README.md').write_text('Exact measured runtime and model dependencies. Pass `--project /absolute/path/to/application` to src/run.py after extraction. source.tar.gz is the tracked application project snapshot; extract here to rebuild. The runtime ELF is x86-64 Linux; the frozen CPU map assumes the documented 16-logical-CPU host. No source changes in the original application are made by packaging.\n')
    files={str(p.relative_to(ROOT)):p for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc' and p.name!='MANIFEST.sha256'}
    # Materialize two tiny runtime dependencies behind comparison/build's
    # directory symlink so extraction does not depend on symlink support.
    for name in ['observer','observer.bpf.o']:
        files[f'comparison/build/{name}']=ROOT/'build'/name
        if revision.exists():files[f'refinement/build/{name}']=ROOT/'build'/name
    manifest=ROOT/'MANIFEST.sha256'
    manifest.write_text(''.join(f'{digest(path)}  {name}\n' for name,path in sorted(files.items())))
    files['MANIFEST.sha256']=manifest
    archive=ROOT.parent/'real-quota-routing-reproducibility.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
        for name,path in sorted(files.items()):z.write(path,'real-quota-routing/'+name)
    with zipfile.ZipFile(archive) as z:
        bad=z.testzip();assert bad is None,bad
        for line in manifest.read_text().splitlines():
            expected,name=line.split('  ',1)
            with z.open('real-quota-routing/'+name) as f:
                h=hashlib.sha256()
                while block:=f.read(2**20):h.update(block)
            assert h.hexdigest()==expected,name
    receipt=dict(archive=str(archive),sha256=digest(archive),bytes=archive.stat().st_size,files=len(files),
                 crc_verified=True,all_manifest_content_verified=True)
    (ROOT.parent/'real-quota-routing-bundle.json').write_text(json.dumps(receipt,indent=2))
    (ROOT.parent/'real-quota-routing-reproducibility.sha256').write_text(f"{receipt['sha256']}  {archive.name}\n")
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':main()
