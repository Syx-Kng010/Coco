#!/usr/bin/env python3
"""Measure the actual browser API through STT, workflow, ACK and downloadable TTS.

Expected outcomes are scored after inference; they are never sent to the server.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
import time
import wave

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmark.stt import canonical, critical_terms, load_cases
from benchmark.performance import hardware_info
from evaluation.metrics import percentile, word_error_rate


def response_correct(case, response):
    response=response.lower()
    required=all(term.lower() in response for term in case.get('response_contains',[]))
    alternatives=case.get('response_any',[])
    return required and (not alternatives or any(all(term.lower() in response for term in group) for group in alternatives))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:7860')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--text-only', action='store_true')
    parser.add_argument('--voice-only', action='store_true', help='Run only the annotated voice_new clips')
    parser.add_argument('--reference-only', action='store_true', help='Run only exact voice_new transcripts as text')
    parser.add_argument('--reset-memory', action='store_true',
                        help='Clear simulator memory before each independent case')
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    if sum((args.text_only, args.voice_only, args.reference_only)) > 1:
        parser.error('Choose at most one case filter')
    args.output.mkdir(parents=True, exist_ok=False)
    expectations = {row['id']:row for row in json.loads((ROOT/'evaluation/voice_workflow_cases.json').read_text())}
    voice = [{**case,**expectations[case['id']], 'kind':'voice'} for case in load_cases(ROOT/'voice_new')]
    text = [{**case,'kind':'text'} for name in ['test_cases.json','workflow_extra_cases.json']
            for case in json.loads((ROOT/'evaluation'/name).read_text())]
    # Also test exact reference text separately to locate acoustic vs workflow errors.
    text += [{**case,'id':f"V{case['id']:02}",'transcript':case['reference'],'kind':'reference_text'} for case in voice]
    if args.voice_only:
        text = []
    elif args.reference_only:
        text = [case for case in text if case['kind']=='reference_text']
    cases = text if args.text_only or args.reference_only else text + voice
    rows=[]
    with httpx.Client(base_url=args.base_url,timeout=180) as client:
        def get(path):
            r=client.get(path);r.raise_for_status();return r.json()
        def post(path,**kwargs):
            r=client.post(path,**kwargs);r.raise_for_status();return r.json()
        def finish(job):
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                result=get('/api/jobs/'+job)
                if result['status']=='done':return result['result']
                if result['status']=='error':raise RuntimeError(result['error'])
                time.sleep(.025)
            raise TimeoutError(job)
        files=[*ROOT.glob('ai/*.py'),*ROOT.glob('workflow/*.py'),*ROOT.glob('config/prompts/**/*.txt'),
               ROOT/'deploy/models.json',ROOT/'config/coco_schema.json',ROOT/'simulation/web.py',ROOT/'simulation/index.html',
               ROOT/'config/settings.py',ROOT/'config/stt/command-lm.json',ROOT/'evaluation/voice_workflow_cases.json',
               ROOT/'evaluation/test_cases.json',ROOT/'evaluation/workflow_extra_cases.json',Path(__file__)]
        manifest={'status':get('/api/status'),'harness_hardware':hardware_info(),
                  'cases':cases,'repeats':args.repeats,'reset_memory':args.reset_memory,
                  'hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                  'note':'HTTP upload -> generated WAV available; excludes recording duration, browser VAD delay and playback. '
                         'Voice camera requests use no image: expected to request explicit activation, never invent objects. '
                         'Mixed target batches remain clarification under the existing schema. 15 recordings, not 45 independent samples.'}
        (args.output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
        for case in cases:
            for repeat in range(args.repeats):
                post('/api/camera/stop',json={})
                if args.reset_memory:
                    post('/api/memory/clear',json={})
                start=time.perf_counter()
                gate=None
                fixture=bool(case.get('detections'))
                if fixture:
                    # The baseline fixture is detector JSON (tomato is not a
                    # COCO class). Test that adapter through the same graph;
                    # never expose arbitrary detection-file paths in the UI API.
                    from ai.llama_client import LlamaClient
                    from ai.camera import CameraSession
                    from config.settings import Settings
                    from workflow.graph import build_graph
                    llm=LlamaClient(Settings.from_env())
                    camera=CameraSession(schedule=False)
                    try:
                        graph=build_graph(llm,Settings.from_env(),camera=camera)
                        graph.invoke({'transcript':'cô cô bật camera'})
                        result=graph.invoke({'transcript':case['transcript'],
                            'detections_path':str(ROOT/case['detections']),
                            'tts_output':str(args.output/f'fixture-{case["id"]}-{repeat}.wav')})
                    finally:
                        camera.stop();llm.close()
                elif case['kind']=='voice':
                    gate=post('/api/voice',content=Path(case['source']).read_bytes(),headers={'Content-Type':'audio/wav'})
                    result=finish(gate['job_id']) if gate.get('job_id') else None
                else:
                    reply=post('/api/jobs',json={'text':case['transcript']})
                    result=finish(reply['job_id']) if reply.get('job_id') else None
                elapsed=(time.perf_counter()-start)*1000
                actual=result['final_output'] if result else {}
                expected=case['expected']
                contract=all(actual.get(k)==expected[k] for k in ['intent','commands'])
                response=actual.get('response','')
                content=response_correct(case,response)
                tts_valid=False
                if result and (result.get('audio_url') or result.get('audio_output')):
                    if fixture:
                        data=Path(result['audio_output']).read_bytes()
                    else:
                        wav=client.get(result['audio_url']);wav.raise_for_status();data=wav.content
                    with wave.open(BytesIO(data)) as audio:
                        tts_valid=audio.getnframes()>0
                commands=actual.get('commands',[])
                execution=result.get('execution_results',[]) if result else []
                ack=not commands or (len(execution)==len(commands) and all(e['status']=='success' for e in execution))
                row={'kind':case['kind'],'id':case['id'],'repeat':repeat,'expected':expected,
                     'transport':'graph_detector_fixture' if fixture else 'http',
                     'contract_correct':contract,'response_correct':content,'tts_valid':tts_valid,'ack_valid':ack,
                     'correct':contract and content and tts_valid and ack and not (result or {}).get('error'),
                     'latency_ms':elapsed,'voice':gate,'result':result}
                if case['kind']=='voice':
                    heard=gate.get('transcript','') if gate else ''
                    row.update(heard_transcript=heard,
                        raw_wer=word_error_rate(case['reference'],heard),
                        canonical_wer=word_error_rate(canonical(case['reference']),canonical(heard)),
                        critical_terms_exact=critical_terms(case['reference'])==critical_terms(heard),
                        wake_detected=bool(gate and gate.get('wake_detected')))
                rows.append(row)
                (args.output/'requests.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
                print(case['kind'],case['id'],repeat,row['correct'],f'{elapsed:.0f}ms',response,flush=True)
        summary={}
        for kind in ['text','reference_text','voice']:
            selected=[row for row in rows if row['kind']==kind]
            if not selected:continue
            summary[kind]={'count':len(selected),**{key:sum(row[key] for row in selected)/len(selected)
                for key in ['correct','contract_correct','response_correct','tts_valid','ack_valid']},
                'p50_ms':percentile([row['latency_ms'] for row in selected],.5),
                'p95_ms':percentile([row['latency_ms'] for row in selected],.95),
                'llm_calls':sum((row['result'] or {}).get('attempts',0) for row in selected)}
            if kind=='voice':
                summary[kind].update(raw_mean_wer=sum(row['raw_wer'] for row in selected)/len(selected),
                    canonical_mean_wer=sum(row['canonical_wer'] for row in selected)/len(selected),
                    critical_terms_exact=sum(row['critical_terms_exact'] for row in selected)/len(selected),
                    wake_recall=sum(row['wake_detected'] for row in selected)/len(selected),
                    stt_p50_ms=percentile([row['voice']['stt_ms'] for row in selected if row['voice']],.5),
                    stt_p95_ms=percentile([row['voice']['stt_ms'] for row in selected if row['voice']],.95))
        (args.output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
        print(json.dumps(summary),flush=True)


if __name__=='__main__':
    main()
