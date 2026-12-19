#!/usr/bin/env python3
"""FIFO MNIST inference worker with server-side RIF-conditioned probe metrics.

Run this and its WASM child in the same cgroup; probes consume that group's CPU.
"""
import argparse
import collections
import concurrent.futures
import http.client
import json
import os
import pathlib
import queue
import socket
import statistics
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer


def backend(port,payload):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    try:
        c.request('POST','/v1/infer',json.dumps(payload),{'Content-Type':'application/json'})
        r=c.getresponse();b=r.read()
        if r.status!=200:raise RuntimeError(f'backend HTTP {r.status}: {b[:100]!r}')
        return json.loads(b)
    finally:c.close()


def main(args):
    with socket.socket() as s:s.bind(('127.0.0.1',0));inner=s.getsockname()[1]
    root=pathlib.Path(args.project)
    command=([str(root/'.tools/wasmtime'),'serve','-S','cli=y','--addr',f'127.0.0.1:{inner}',
              '--max-concurrent-requests','1',str(root/'.build/inference.wasm')]
             if args.runtime=='wasm' else [str(root/'.build/inference-native-musl')])
    child=subprocess.Popen(command,env=dict(os.environ,LISTEN_ADDR=f'127.0.0.1:{inner}',TOKIO_WORKER_THREADS='1'))
    lock=threading.Lock();jobs=queue.Queue(maxsize=1024);history=collections.deque(maxlen=4096)
    state=dict(rif=0,completed=0,active=None,active_started=None)
    until=time.monotonic()+60
    while True:
        try:
            c=http.client.HTTPConnection('127.0.0.1',inner,timeout=.5);c.request('GET','/readyz');r=c.getresponse();r.read();c.close()
            if r.status==200:break
        except OSError:pass
        if child.poll() is not None or time.monotonic()>until:raise RuntimeError('inference backend failed to start')
        time.sleep(.05)

    def execute():
        while True:
            item=jobs.get()
            if item is None:return
            received,arrival_rif,payload,future=item
            start=time.monotonic()
            with lock:state.update(active=payload['request_id'],active_started=start)
            try:
                outputs=[backend(inner,dict(request_id=f"{payload['request_id']}-{i}",features=pixels)) for i,pixels in enumerate(payload['images'])]
                end=time.monotonic();latency=end-received
                with lock:
                    state['rif']-=1;state['completed']+=1;state.update(active=None,active_started=None)
                    history.append((end,arrival_rif,latency))
                future.set_result(dict(results=outputs,received=received,started=start,finished=end,worker_latency_ms=latency*1000,arrival_rif=arrival_rif))
            except Exception as e:
                with lock:state['rif']-=1;state.update(active=None,active_started=None)
                future.set_exception(e)
    runner=threading.Thread(target=execute,daemon=True);runner.start()

    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*args):pass
        def send(self,code,payload):
            body=json.dumps(payload,separators=(',',':')).encode()
            self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path=='/healthz':self.send(200,dict(ready=child.poll() is None,runtime=args.runtime));return
            if self.path!='/probe':self.send(404,{});return
            now=time.monotonic()
            with lock:
                rif=state['rif'];samples=[x for x in history if now-x[0]<=.02]
                if not samples:samples=[x for x in history if now-x[0]<=.2]
                if not samples:samples=list(history)[-64:]
                if samples:
                    distance=min(abs(x[1]-rif) for x in samples)
                    estimate=statistics.median(x[2] for x in samples if abs(x[1]-rif)==distance)
                else:estimate=.003
                snapshot=dict(rif=rif,latency=estimate,completed=state['completed'],active=state['active'],active_started=state['active_started'])
            self.send(200,snapshot)
        def do_POST(self):
            if self.path!='/infer':self.send(404,{});return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=131072:raise ValueError('body too large')
                payload=json.loads(self.rfile.read(length))
                images=payload['images'];request_id=payload['request_id']
                if not isinstance(request_id,str) or not 0<len(request_id)<=80:raise ValueError('invalid request id')
                if not isinstance(images,list) or not 1<=len(images)<=16 or any(len(x)!=784 for x in images):raise ValueError('expected MNIST images')
                future=concurrent.futures.Future();received=time.monotonic()
                with lock:state['rif']+=1;arrival_rif=state['rif']
                try:jobs.put_nowait((received,arrival_rif,payload,future))
                except queue.Full:
                    with lock:state['rif']-=1
                    self.send(503,dict(error='worker queue full'));return
                try:self.send(200,future.result(timeout=30))
                except Exception as e:self.send(503,dict(error=repr(e)))
            except (ValueError,KeyError,TypeError) as e:self.send(400,dict(error=str(e)))
    class Server(ThreadingHTTPServer):
        request_queue_size=1024
        daemon_threads=True
    server=Server(('127.0.0.1',args.port),Handler)
    try:server.serve_forever()
    finally:
        server.server_close();child.terminate()
        try:child.wait(timeout=5)
        except subprocess.TimeoutExpired:child.kill();child.wait()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,required=True)
    p.add_argument('--runtime',choices=['wasm','native'],default='wasm')
    p.add_argument('--project',default='/home/nerona/edge-wasm-scheduler');main(p.parse_args())
