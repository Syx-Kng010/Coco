#!/usr/bin/env python3
"""Paired STT tests; human recordings have no invented reference transcript."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import wave
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from config.settings import Settings
from ai.tts_engine import synthesize
from ai.whisper_engine import transcribe
from evaluation.metrics import percentile,word_error_rate

out=ROOT/'evaluation/results/khang-speech-20261212'
out.mkdir(parents=True,exist_ok=False)
settings=Settings(tts_backend='piper')
refs=['Cô cô, tiến lên trước hai mươi xăng ti mét.', 'Cô cô, quay trái chín mươi độ.', 'Cô cô, bật đèn phòng khách.',
      'Cô cô, tắt quạt.', 'Cô cô, bật camera.', 'Đây là vật gì?', 'Đừng tiến lên.', 'Cô cô, mấy giờ rồi?']
clips=[]
for i,text in enumerate(refs):
 source=out/f'synthetic-{i}.wav';synthesize(text,str(source),settings)
 dest=out/f'synthetic-{i}-16k.wav'
 subprocess.run(['ffmpeg','-v','error','-y','-i',str(source),'-ar','16000','-ac','1',str(dest)],check=True)
 clips.append((dest,text,'synthetic_piper'))
for i,source in enumerate(sorted((ROOT/'voice').glob('*.wav'))):
 dest=out/f'human-{i}.wav'
 subprocess.run(['ffmpeg','-v','error','-y','-i',str(source),'-ar','16000','-ac','1',str(dest)],check=True)
 clips.append((dest,None,'human_unannotated'))
rows=[]
for name,model,url,prompt in [('whisper-medium-q5','models/whisper/ggml-medium-q5_0.bin','',''),
                              ('phowhisper-small','models/whisper/ggml-phowhisper-small.bin','http://127.0.0.1:8178','')]:
 selected=replace(settings,whisper_model=model,whisper_url=url,whisper_prompt=prompt)
 for clip,reference,kind in clips:
  start=perf_counter()
  try:text=transcribe(str(clip),selected);error=None
  except Exception as exc:text='';error=str(exc)
  row={'model':name,'audio':str(clip.relative_to(ROOT)),'kind':kind,'reference':reference,'transcript':text,
       'latency_ms':(perf_counter()-start)*1000,'error':error}
  if reference:row['wer']=word_error_rate(reference,text)
  rows.append(row);print(name,clip.name,row['transcript'],round(row['latency_ms']),flush=True)
  (out/'requests.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
summary={}
for model in {r['model'] for r in rows}:
 selected=[r for r in rows if r['model']==model];synthetic=[r for r in selected if r.get('reference')]
 summary[model]={'count':len(selected),'p50_ms':percentile([r['latency_ms'] for r in selected],.5),
                 'p95_ms':percentile([r['latency_ms'] for r in selected],.95),'synthetic_mean_wer':sum(r['wer'] for r in synthetic)/len(synthetic)}
(out/'summary.json').write_text(json.dumps(summary,indent=2))
(out/'manifest.json').write_text(json.dumps({'settings':str(settings),'models':json.loads((ROOT/'deploy/models.json').read_text()),'note':'Same 16 audio clips. CLI medium vs resident PhoWhisper: model and residency both differ. Greedy, no initial prompt for both. No human WER without human references.'},indent=2))
print(summary,flush=True)
