#!/usr/bin/env python3
"""Rescore saved responses without inference; keep original benchmark rows intact."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.metrics import percentile
from scripts.benchmark_end_to_end import response_correct


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs='+',type=Path)
    args=parser.parse_args()
    rubric=ROOT/'evaluation/voice_workflow_cases.json'
    cases={row['id']:row for row in json.loads(rubric.read_text())}
    for run in args.runs:
        source=run/'requests.json'
        rows=json.loads(source.read_text())
        for row in rows:
            if row['kind'] not in ('voice','reference_text'):
                continue
            case=cases[int(str(row['id']).removeprefix('V'))]
            actual=(row['result'] or {}).get('final_output',{})
            row['contract_correct']=all(actual.get(key)==case['expected'][key] for key in ('intent','commands'))
            row['response_correct']=response_correct(case,actual.get('response',''))
            row['correct']=all(row[key] for key in ('contract_correct','response_correct','tts_valid','ack_valid')) and not (row['result'] or {}).get('error')
        summary={}
        for kind in ('text','reference_text','voice'):
            selected=[row for row in rows if row['kind']==kind]
            if not selected:
                continue
            summary[kind]={'count':len(selected),**{key:sum(row[key] for row in selected)/len(selected)
                for key in ('correct','contract_correct','response_correct','tts_valid','ack_valid')},
                'p50_ms':percentile([row['latency_ms'] for row in selected],.5),
                'p95_ms':percentile([row['latency_ms'] for row in selected],.95),
                'llm_calls':sum((row['result'] or {}).get('attempts',0) for row in selected),
                'failed_ids':sorted({str(row['id']) for row in selected if not row['correct']})}
        audit={'summary':summary,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
               'rubric_sha256':hashlib.sha256(rubric.read_bytes()).hexdigest(),
               'reason':'Accept equivalent unavailable-sensor wording for clip 14 in every run; '
                        'intent and command expectations unchanged. Original requests/summary files preserved.'}
        (run/'rescored.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2))
        print(run,json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    main()
