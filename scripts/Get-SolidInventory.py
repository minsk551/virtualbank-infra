"""Read-only CloudStack inventory. Uses existing process credentials; all raw results stay private."""
import argparse,base64,datetime,hashlib,hmac,json,os,sys,urllib.parse,urllib.request
from pathlib import Path
COMMANDS=['listZones','listTemplates','listServiceOfferings','listDiskOfferings','listNetworkOfferings','listNetworks','listSecurityGroups','listResourceLimits','listResourceCounts','listVirtualMachines','listVolumes']
FIELDS={
 'listZones':['id','name','networktype','securitygroupsenabled','allocationstate','localstorageenabled'],
 'listTemplates':['id','name','zoneid','format','hypervisor','isready','size','templatetype','passwordenabled','sshkeyenabled','isdynamicallyscalable'],
 'listServiceOfferings':['id','name','cpunumber','cpuspeed','memory','rootdisksize','iscustomized','isvolatile'],
 'listDiskOfferings':['id','name','disksize','iscustomized','encrypt','storagetype'],
 'listNetworkOfferings':['id','name','guestiptype','traffictype','state','availability','securitygroupenabled'],
 'listNetworks':['id','name','zoneid','networkofferingid','type','cidr','netmask','securitygroupenabled','state','ispersistent'],
 'listSecurityGroups':['id','name','projectid'],
 'listResourceLimits':['resourcetype','resourcetypename','max'],
 'listResourceCounts':['resourcetype','resourcetypename','count'],
 'listVirtualMachines':['id','name','state','serviceofferingid','templateid','zoneid','cpunumber','memory'],
 'listVolumes':['id','name','type','size','diskofferingid','virtualmachineid','state']
}
def review_rows(command,rows):
 result=[]
 for row in rows:
  allowed={k:row[k] for k in FIELDS[command] if k in row and isinstance(row[k],(str,int,float,bool,type(None)))}
  if command in {'listResourceLimits','listResourceCounts'}:
   scope=[row.get(k) for k in ['account','domainid','projectid']]
   allowed['scope_token']=hashlib.sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()[:12]
  if command in {'listNetworks','listNetworkOfferings'}:
   allowed['services']=[{'name':x.get('name'),'capabilities':[{k:c[k] for k in ['name','value'] if k in c} for c in x.get('capability',[]) if isinstance(c,dict)]} for x in row.get('service',[]) if isinstance(x,dict)]
  result.append(allowed)
 return result
def main():
 a=argparse.ArgumentParser();a.add_argument('--project-root',type=Path,default=Path(__file__).resolve().parents[1]);args=a.parse_args()
 root=args.project_root.resolve();assert (root/'AGENTS.md').is_file(),'Existing project root required'
 now=datetime.datetime.now(datetime.timezone.utc)
 out=root/'local-private/T04'/('inventory-'+now.strftime('%Y%m%d-%H%M%S-%f'));out.mkdir(parents=True,exist_ok=False)
 try:
  url=os.environ['CLOUDSTACK_API_URL'];key=os.environ['CLOUDSTACK_API_KEY'];secret=os.environ['CLOUDSTACK_SECRET_KEY']
  assert url.startswith('https://')
 except (KeyError,AssertionError):print('Missing HTTPS endpoint or process credentials; no query sent.');return 1
 counts={};review={'schema':1,'checked_at':now.isoformat(),'scope':'READ_ONLY_INPUT_REVIEW_NOT_SUBMISSION','credentials_included':False,'results':{},'notes':['Resource IDs and network CIDR are operational inputs. Do not publish this file.','API size units and scope/account limits require review. Missing means unknown, never zero.']}
 for command in COMMANDS:
  try:
   results=[];page=1
   while True:
    params={'command':command,'apikey':key,'response':'json','page':str(page),'pagesize':'500'}
    if command=='listTemplates':params['templatefilter']='executable'
    encoded='&'.join(f'{k}={urllib.parse.quote_plus(v)}' for k,v in sorted(params.items(),key=lambda x:x[0].lower()))
    signature=base64.b64encode(hmac.new(secret.encode(),encoded.lower().replace('+','%20').encode(),hashlib.sha1).digest()).decode()
    request=urllib.request.Request(url,data=(encoded+'&signature='+urllib.parse.quote_plus(signature)).encode(),method='POST')
    with urllib.request.urlopen(request,timeout=45) as response:r=json.load(response)
    body=r[command.lower()+'response'];assert 'errorcode' not in body
    lists=[v for k,v in body.items() if isinstance(v,list)]
    rows=lists[0] if lists else [];results.extend(rows)
    if not rows and body.get('count',0)>len(results):raise ValueError('Incomplete API pagination')
    if page>=20 and body.get('count',0)>len(results):raise ValueError('Pagination cap reached')
    if not rows or len(results)>=body.get('count',len(results)):break
    page+=1
   p=out/(command+'.json');p.write_text(json.dumps(results,indent=2),encoding='utf-8');p.chmod(0o600)
   counts[command]=len(results)
   review['results'][command]={'status':'PASS','count':len(results),'items':review_rows(command,results)}
  except Exception:
   review['results'][command]={'status':'FAILED','count':None,'items':None,'reason':'Query denied, incomplete or transport/API mismatch; inspect locally. No response text exported.'}
 # Fail closed if a key value somehow appears in an allowed field (e.g. a resource name).
 def redact(value):
  if isinstance(value,str):
   for credential in [key,secret]:
    if credential:value=value.replace(credential,'[REDACTED]')
   return value
  if isinstance(value,list):return [redact(x) for x in value]
  if isinstance(value,dict):return {k:redact(v) for k,v in value.items()}
  return value
 text=json.dumps(redact(review),indent=2)
 report=out/'Solid-Inventory-For-Review.json';report.write_text(text,encoding='utf-8');report.chmod(0o600)
 (out/'receipt.json').write_text(json.dumps({'checked_at':now.isoformat(),'commands':counts,'read_only':True},indent=2),encoding='utf-8')
 ok=all(x['status']=='PASS' for x in review['results'].values())
 print(json.dumps({'status':'PASS' if ok else 'PARTIAL_QUERY_FAILURE','return_only_this_file':str(report),'commands':{k:v['status'] for k,v in review['results'].items()},'raw_files_stay_private':True}));return 0 if ok else 1
if __name__=='__main__':sys.exit(main())
