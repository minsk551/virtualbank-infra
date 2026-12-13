"""Offline current-tree scanner. Prints locations/rule IDs only, never matched values.
Regex coverage is limited; no entropy or history guarantee. Pass --root on an extracted package.
"""
import argparse,json,re,sys
from pathlib import Path
EXCLUDED={'.git','.terraform','.venv','node_modules','local-private','__pycache__','dist'}
RULES={
 'private-key':r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----',
 'aws-key':r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
 'github-token':r'\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{50,255})\b',
 'slack-token':r'\bxox[baprs]-[A-Za-z0-9-]{20,}\b',
 'google-api':r'\bAIza[A-Za-z0-9_-]{35}\b',
 'jwt':r'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{12,}\b',
 'credential-url':r'(?i)(?:postgres(?:ql)?|https?)://[^\s/:"\']+:([^\s@"\']+)@',
 'literal-cloud-key':r'(?i)(?:CLOUDSTACK_(?:API_KEY|SECRET_KEY)|api_key|secret_key)\s*[:=]\s*["\']([^"\'\r\n]{12,})["\']'
}
def findings(root):
 result=[]
 for p in sorted(Path(root).rglob('*')):
  if not p.is_file() or any(x in EXCLUDED for x in p.relative_to(root).parts):continue
  try:s=p.read_text('utf-8')
  except UnicodeError:continue
  rel=p.relative_to(root).as_posix()
  for rule,pattern in RULES.items():
   for m in re.finditer(pattern,s):
    # Only explicit documentation placeholders, never arbitrary passwords.
    if rule in {'credential-url','literal-cloud-key'} and m.lastindex and (m.group(1).startswith(('REPLACE','CHANGE_ME','<')) or '${' in m.group(1) or '${' in m.group(0) or r'\s' in m.group(1)):continue
    # Exact reviewed preexisting stage5 test-only sites. No broad folder suppression.
    if rule=='credential-url' and (rel,s.count('\n',0,m.start())+1) in {
       ('scripts/prepare-compose.py',16),('scripts/prepare-compose.py',18),
       ('tests/integration.test.ts',240),('tests/stage5.test.ts',46)}:
      password=m.group(1)
      if password.startswith('{') or password in {'unused','invalid'}:continue
    result.append({'path':rel,'line':s.count('\n',0,m.start())+1,'rule':rule})
 return result
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',required=True);a.add_argument('--output');v=a.parse_args()
 f=findings(Path(v.root).resolve());report={'status':'PASS' if not f else 'FAIL','scope':'selected current text tree; no entropy/history/binary guarantee','findings':f}
 if v.output:Path(v.output).write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps(report,indent=2));sys.exit(bool(f))
