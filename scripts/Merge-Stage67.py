"""Compare a verified stage67 package with a target. Preview by default; never run legacy Stage5 merge.
User-operated --apply backs up changed files and refuses unexpected target changes before any write.
"""
import argparse,datetime,hashlib,json,os,pathlib,shutil,sys,tempfile
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe(root,relative):
 p=pathlib.PurePosixPath(relative)
 if p.is_absolute() or '..' in p.parts or ':' in relative or '\\' in relative:raise ValueError('Unsafe package path')
 current=root
 for part in p.parts:
  current=current/part
  if current.is_symlink() or (hasattr(current,'is_junction') and current.is_junction()):raise ValueError('Symlink/junction path refused')
 if not current.resolve().is_relative_to(root.resolve()):raise ValueError('Path outside root')
 return current
def merge(source,target,apply=False):
 source=source.resolve();target=target.resolve()
 if source==target or source.is_relative_to(target) or target.is_relative_to(source):raise ValueError('Use separate non-overlapping source/target roots')
 if not target.is_dir():raise ValueError('Target must already exist')
 m=json.loads((source/'stage67-manifest.json').read_text('utf-8'));changes=[];conflicts=[]
 for item in m['files']:
  p=safe(source,item['path']);q=safe(target,item['path'])
  if not p.is_file() or digest(p)!=item['sha256']:raise ValueError('Source integrity mismatch: '+item['path'])
  actual=digest(q) if q.is_file() else None
  if actual==item['sha256']:continue
  if actual!=item['d_baseline_sha256'] or (q.exists() and not q.is_file()):conflicts.append(item['path'])
  else:changes.append(item)
 if conflicts:raise ValueError('Target differs from captured D baseline; no writes: '+', '.join(conflicts))
 result={'status':'PREVIEW' if not apply else 'NO_CHANGES' if not changes else 'APPLIED','files_to_change':len(changes),'paths':[v['path'] for v in changes]}
 if not apply or not changes:return result
 backup=safe(target,'local-private/stage67-merge-backup/'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
 backup.mkdir(parents=True,exist_ok=False);journal=[]
 # Back up every affected existing file before writing any destination file.
 for item in changes:
  q=safe(target,item['path'])
  if q.exists():
   b=safe(backup,item['path']);b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(q,b)
  journal.append({'path':item['path'],'before_sha256':item['d_baseline_sha256'],'after_sha256':item['sha256']})
 (backup/'journal.json').write_text(json.dumps(journal,indent=2),encoding='utf-8')
 completed=[]
 try:
  for item in changes:
   p=safe(source,item['path']);q=safe(target,item['path']);q.parent.mkdir(parents=True,exist_ok=True)
   # Recheck immediately before replacement to avoid overwriting a newly edited file.
   if (digest(q) if q.is_file() else None)!=item['d_baseline_sha256']:raise ValueError('Target changed during merge')
   fd,name=tempfile.mkstemp(prefix='vb67-',suffix='.tmp',dir=q.parent);os.close(fd)
   try:shutil.copyfile(p,name);os.replace(name,q)
   finally:
    if pathlib.Path(name).exists():pathlib.Path(name).unlink()
   completed.append(item)
   if digest(q)!=item['sha256']:raise ValueError('Written file hash mismatch')
 except Exception:
  for item in reversed(completed):
   q=safe(target,item['path']);b=safe(backup,item['path'])
   if b.exists():shutil.copy2(b,q)
   else:q.unlink()
  raise
 result['backup_directory']=str(backup);return result
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--source',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);a.add_argument('--target',type=pathlib.Path,required=True);a.add_argument('--apply',action='store_true');v=a.parse_args()
 try:print(json.dumps(merge(v.source,v.target,v.apply),indent=2));sys.exit(0)
 except Exception as e:print(str(e),file=sys.stderr);sys.exit(1)
