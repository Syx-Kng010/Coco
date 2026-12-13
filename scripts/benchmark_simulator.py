#!/usr/bin/env python3
"""Exercise the live simulator, including real STT, wake gate, audit, ACK and TTS."""
import argparse,json,sys,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from evaluation.metrics import percentile
from evaluation.evaluator import digest
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
base='http://127.0.0.1:7860'
def get(path):return json.load(urllib.request.urlopen(base+path,timeout=60))
def post(path,body):
 raw=json.dumps(body,ensure_ascii=False).encode() if isinstance(body,dict) else body
 return json.load(urllib.request.urlopen(urllib.request.Request(base+path,data=raw,headers={'Content-Type':'application/json' if isinstance(body,dict) else 'audio/wav'}),timeout=90))
def finish(job):
 deadline=time.monotonic()+90
 while time.monotonic()<deadline:
  result=get('/api/jobs/'+job)
  if result['status']=='done':return result['result']
  if result['status']=='error':raise RuntimeError(result['error'])
  time.sleep(.025)
 raise TimeoutError('job')
status=get('/api/status');cases=json.loads((ROOT/'evaluation/workflow_extra_cases.json').read_text());rows=[]
for repeat in range(1,4):
 for c in cases:
  start=time.perf_counter();result=finish(post('/api/jobs',{'text':c['transcript']})['job_id']);actual=result['final_output']
  correct=all(actual[k]==c['expected'][k] for k in ('intent','commands')) and all(t in actual['response'] for t in c.get('response_contains',[])) and not result.get('error')
  rows.append({'kind':'text','repeat':repeat,'id':c['id'],'request':c['transcript'],'expected':c['expected'],'correct':correct,'latency_ms':(time.perf_counter()-start)*1000,'result':result})
(a.output/'text.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
voice=[]
source=ROOT/'evaluation/results/khang-speech-20261212'
for clip in sorted(source.glob('synthetic-*-16k.wav'))+sorted(source.glob('human-*.wav')):
 start=time.perf_counter();r=post('/api/voice',clip.read_bytes());result=finish(r['job_id']) if r.get('job_id') else None
 voice.append({'audio':str(clip.relative_to(ROOT)),'latency_ms':(time.perf_counter()-start)*1000,'voice_gate':r,'result':result});print(clip.name,r['transcript'],r['accepted'],round(voice[-1]['latency_ms']),flush=True)
 (a.output/'voice.json').write_text(json.dumps(voice,ensure_ascii=False,indent=2))
summary={'status':status,'text_count':len(rows),'text_final_accuracy':sum(r['correct'] for r in rows)/len(rows),'text_p50_ms':percentile([r['latency_ms'] for r in rows],.5),'text_p95_ms':percentile([r['latency_ms'] for r in rows],.95),'voice_count':len(voice),'voice_p50_ms':percentile([r['latency_ms'] for r in voice],.5),'voice_p95_ms':percentile([r['latency_ms'] for r in voice],.95),'voice_accepted':sum(r['voice_gate']['accepted'] for r in voice),'note':'HTTP-to-WAV available. Voice includes wake gate; unannotated human clips have no accuracy score. Excludes browser VAD endpoint delay (~650ms), recording duration and playback.'}
(a.output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));(a.output/'manifest.json').write_text(json.dumps({'test_sha256':digest(cases),'models':json.loads((ROOT/'deploy/models.json').read_text()),'status':'complete'},indent=2));print(summary)
