"""Recompute the submitted historical records offline; never sends requests."""
from pathlib import Path
import argparse,json,math

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    runs={}
    for stage in ['T07','T08','T09']:
        for path in sorted((root/'results'/stage).rglob('requests.jsonl')):
            rows=[json.loads(line) for line in path.read_text('utf-8').splitlines() if line.strip()]
            steady=[row for row in rows if row['phase']=='steady']
            operations={}
            for op in sorted({row['operation'] for row in steady}):
                vals=sorted(row['duration_ms'] for row in steady if row['operation']==op)
                operations[op]={'requests':len(vals),'p95_ms':vals[math.ceil(len(vals)*.95)-1],'p99_ms':vals[math.ceil(len(vals)*.99)-1]}
            runs[f'{stage}/{path.parent.name}']={'rows':len(rows),'steady':len(steady),'success':sum(bool(row['ok']) for row in steady),'failed':sum(not row['ok'] for row in steady),'successful_transfers':sum(row['ok'] and row['operation']=='transfer' for row in steady),'operations':operations}
    peak=[run for name,run in runs.items() if name.startswith('T09/peak')]
    totals={key:sum(run[key] for run in peak) for key in ['steady','success','failed','successful_transfers']}
    if totals!={'steady':180000,'success':179995,'failed':5,'successful_transfers':35996}:
        raise ValueError('Recorded S2 totals differ from the submitted source records; inspect before reporting')
    result={'scope':'offline recomputation of historical source JSONL, no new load or service verification','s2_peak_totals':totals,'runs':runs}
    text=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(text+'\n',encoding='utf-8')
    print(json.dumps({'scope':result['scope'],'s2_peak_totals':totals},ensure_ascii=False))

if __name__=='__main__':main()
