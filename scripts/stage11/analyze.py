"""Recompute S1 windows and continuous-probe recovery from actual timestamps."""
import datetime as dt
import json
import math
from pathlib import Path

def stamp(s):return dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def rows(p):return [json.loads(s) for s in Path(p).read_text('utf-8').splitlines() if s]
def p95(v):return sorted(v)[math.ceil(.95*len(v))-1] if v else None
def recovery(probes,fault,required_app=None):
    streak=[];first=None
    for p in sorted(probes,key=lambda x:stamp(x['sent_at_utc'])):
        sent=stamp(p['sent_at_utc'])
        if sent<fault:continue
        ok=p['ok'] and (required_app is None or p.get('app')==required_app)
        if not ok:streak=[];continue
        if first is None:first=stamp(p['at_utc'])-fault
        if streak and sent-stamp(streak[-1]['sent_at_utc'])>1.75:streak=[]
        streak.append(p)
        if len(streak)==10:return {'first_success_seconds':first,'ten_consecutive_complete_seconds':stamp(p['at_utc'])-fault}
    return {'first_success_seconds':first,'ten_consecutive_complete_seconds':None}
def analyze(folder,events,condition):
    data=rows(Path(folder)/'requests.jsonl');probes=rows(Path(folder)/'probes.jsonl')
    fault=stamp(next(e['at_utc'] for e in events if e['event']=='INJECT_REQUESTED'))
    restore=stamp(next(e['at_utc'] for e in events if e['event']=='RESTORE_REQUESTED'))
    start=stamp(json.loads((Path(folder)/'started.json').read_text())['at_utc'])
    finish=start+240
    out={'condition':condition,'recovery':recovery(probes,fault,'app2' if condition=='dual' else None),'windows':{},'probe_count':len(probes),'failed_probes':sum(not p['ok'] for p in probes)}
    for name,a,b in [('before',start,fault),('fault',fault,restore),('after',restore,finish)]:
        v=[x for x in data if a<=stamp(x['sent_at_utc'])<b];seconds=b-a
        out['windows'][name]={'seconds':seconds,'attempted':len(v),'success':sum(x['ok'] for x in v),'failures':sum(not x['ok'] for x in v),'success_rps':sum(x['ok'] for x in v)/seconds,'transfer_tps':sum(x['ok'] and x['operation']=='transfer' for x in v)/seconds,'operations':{}}
        for op in ('accounts','history','transfer'):
            q=[x for x in v if x['operation']==op]
            out['windows'][name]['operations'][op]={'attempted':len(q),'success':sum(x['ok'] for x in q),'all_p95_ms':p95([x['duration_ms'] for x in q]),'success_p95_ms':p95([x['duration_ms'] for x in q if x['ok']])}
    out['manual_restore_recovery']=recovery(probes,restore)
    out['fault_window_probe_failures']=sum(not p['ok'] for p in probes if fault<=stamp(p['sent_at_utc'])<restore)
    out['post_fault_apps']=sorted({x['app'] for x in data if x['ok'] and fault+10<=stamp(x['sent_at_utc'])<restore})
    summary=json.loads((Path(folder)/'summary.json').read_text())
    out['scheduled']=summary['scheduled'];out['dropped_iterations']=summary['dropped_iterations']
    out['reconciliation']=json.loads((Path(folder)/'reconciliation.json').read_text())
    return out
