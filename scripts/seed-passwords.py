"""Seed-only native Argon2id accelerator. Credentials never go to stdout."""
import os,json,sys,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from argon2.low_level import hash_secret,Type
path=Path(sys.argv[1]).resolve()
if 'local-private' not in path.parts:raise SystemExit('Expected local-private output')
path.parent.mkdir(parents=True,exist_ok=True)
if path.exists():raise SystemExit('Refusing to overwrite credentials')
def make(_):
 password=os.urandom(24).hex()
 return {'password':password,'hash':hash_secret(password.encode(),os.urandom(16),2,19456,1,32,Type.ID).decode()}
start=time.monotonic()
with ThreadPoolExecutor(max_workers=4) as executor: rows=list(executor.map(make,range(int(sys.argv[2]))))
with path.open('x',encoding='utf-8') as out:json.dump(rows,out)
print(json.dumps({'event':'native_seed_credentials_ready','count':len(rows),'elapsed_ms':round((time.monotonic()-start)*1000),'parameters':'argon2id v19 m19456 t2 p1 salt16 hash32'}))
