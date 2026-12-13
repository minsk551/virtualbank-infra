import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createPool} from '../src/db.js';
import {migrate} from './migrate.js';
import {grantRuntime} from './grant-runtime.js';
import {seed} from './seed.js';
import {verifyPassword} from '../src/auth/password.js';
const cfg=JSON.parse(readFileSync('/run/vb/admin.json','utf8')),pool=createPool(cfg.database_url);
try{
 const version=(await pool.query('SHOW server_version_num')).rows[0].server_version_num;
 if(Number(version)<180000||Number(version)>=190000)throw Error('This local Compose profile targets PostgreSQL 18');
 await migrate(pool);
 const count=(await pool.query('SELECT count(*)::int n FROM users')).rows[0].n;
 const role=(await pool.query("SELECT 1 FROM pg_roles WHERE rolname='vb_runtime'")).rowCount;
 if(!role)await grantRuntime(pool,readFileSync('/run/vb/runtime-password','utf8').trim());
 const fixture='/workspace/local-private/compose-results/fixture.json';
 if(count===0){const f=await seed(pool);writeFileSync(fixture,JSON.stringify(f),{flag:'wx',mode:0o600});}
 else {
  if(!existsSync(fixture))throw Error('Existing database without its seed fixture; refusing reseed');
  const f=JSON.parse(readFileSync(fixture,'utf8'));const user=(await pool.query('SELECT password_hash FROM users WHERE id=$1',[f.users[0].id])).rows[0];
  if(!user||!await verifyPassword(user.password_hash,f.users[0].password))throw Error('Existing fixture mismatch');
 }
 const app=JSON.parse(readFileSync('/run/vb/app-a.json','utf8')),runtime=createPool(app.database_url);try{await runtime.query('SELECT id FROM products LIMIT 1');}finally{await runtime.end();}
 console.log(JSON.stringify({event:'local_compose_init_ready',postgres_major:18,profile:'standalone',reseed:false}));
}catch{console.error(JSON.stringify({event:'local_compose_init_failed',details:'inspect private profile and existing database; no automatic deletion'}));process.exitCode=1;}finally{await pool.end();}
