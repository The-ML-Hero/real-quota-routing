"""Prepare genuine MNIST test images and reference predictions; no training."""
import argparse
import gzip
import hashlib
import json
import pathlib
import struct
import numpy as np


def prepare(project,out):
    project=pathlib.Path(project);out=pathlib.Path(out)
    raw=gzip.decompress((project/'.build/mnist/t10k-images-idx3-ubyte.gz').read_bytes())
    magic,n,h,w=struct.unpack('>IIII',raw[:16]);assert (magic,h,w)==(2051,28,28)
    pixels=np.frombuffer(raw[16:],dtype=np.uint8).reshape(n,784)
    labels=np.frombuffer(gzip.decompress((project/'.build/mnist/t10k-labels-idx1-ubyte.gz').read_bytes())[8:],dtype=np.uint8)
    model=(project/'configs/models/mnist-mlp-v1.bin').read_bytes()
    assert model[:8]==b'EMLPv1\0\0';dims=struct.unpack('<IIII',model[8:24]);assert dims==(784,512,256,10)
    values=np.frombuffer(model[24:],dtype='<f4');offset=0;x=pixels.astype(np.float32)/255
    for layer,(inputs,outputs) in enumerate(zip(dims,dims[1:])):
        weights=values[offset:offset+inputs*outputs].reshape(outputs,inputs);offset+=inputs*outputs
        biases=values[offset:offset+outputs];offset+=outputs
        x=x@weights.T+biases
        if layer<2:x=np.maximum(x,0)
    predictions=x.argmax(axis=1).astype(np.uint8)
    probabilities=np.exp(x-x.max(axis=1,keepdims=True));probabilities/=probabilities.sum(axis=1,keepdims=True)
    np.savez_compressed(out,pixels=pixels,labels=labels,predictions=predictions,confidence=probabilities.max(axis=1))
    info=dict(images=n,architecture=list(dims),test_accuracy=float(np.mean(predictions==labels)),
              model_sha256=hashlib.sha256(model).hexdigest(),input_kind='original MNIST test set; all images retained')
    out.with_suffix('.json').write_text(json.dumps(info,indent=2)+'\n');print(json.dumps(info))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--project',default='/home/nerona/edge-wasm-scheduler');p.add_argument('--output',required=True)
    args=p.parse_args();prepare(args.project,args.output)
