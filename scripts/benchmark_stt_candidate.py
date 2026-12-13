#!/usr/bin/env python3
"""Measure a resident CTranslate2 candidate against the same saved clips."""
import argparse,json,sys
from pathlib import Path
from time import perf_counter
from dataclasses import asdict
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ai.whisper_engine import transcribe,faster_model
from config.settings import Settings
from evaluation.metrics import percentile,word_error_rate
from benchmark.performance import hardware_info
p=argparse.ArgumentParser();p.add_argument('--model',required=True);p.add_argument('--name',required=True);p.add_argument('--beam',type=int,default=1);p.add_argument('--prompt',action='store_true');a=p.parse_args()
s=Settings(stt_backend='faster_whisper',whisper_model=a.model,stt_beam_size=a.beam,whisper_prompt=Settings.whisper_prompt if a.prompt else '')
out=ROOT/'evaluation/results/khang-speech-20261212';dest=out/(a.name+'.json')
if dest.exists():raise ValueError('Results already exist')
refs={Path(r['audio']).name:r['reference'] for r in json.loads((out/'requests.json').read_text())}
t=perf_counter();faster_model(str(ROOT/a.model),4);load_ms=(perf_counter()-t)*1000
rows=[]
for clip in sorted(out.glob('synthetic-*-16k.wav'))+sorted(out.glob('human-*.wav')):
 t=perf_counter()
 try:text=transcribe(str(clip),s);error=None
 except Exception as exc:text='';error=str(exc)
 row={'file':clip.name,'reference':refs[clip.name],'transcript':text,'error':error,'latency_ms':(perf_counter()-t)*1000}
 if row['reference']:row['wer']=word_error_rate(row['reference'],text)
 rows.append(row);print(a.name,row,flush=True)
 dest.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
summary={'settings':asdict(s),'hardware':hardware_info(),'load_ms':load_ms,'count':len(rows),'p50_ms':percentile([r['latency_ms'] for r in rows],.5),'p95_ms':percentile([r['latency_ms'] for r in rows],.95),'synthetic_mean_wer':sum(r['wer'] for r in rows if 'wer' in r)/8}
(out/(a.name+'-summary.json')).write_text(json.dumps(summary,indent=2));print(summary,flush=True)
