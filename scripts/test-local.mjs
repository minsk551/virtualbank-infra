// Starts only a fresh, isolated loopback PostgreSQL cluster. Never uses an existing service.
import {mkdirSync,writeFileSync,readFileSync,existsSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {randomBytes,randomUUID} from 'node:crypto';
import {execFile,spawn} from 'node:child_process';
import {promisify} from 'node:util';
import {createServer} from 'node:net';
const exec=promisify(execFile);
async function control(args){
  // postgres.exe may inherit pipe handles on Windows. Wait for pg_ctl's exit, not pipe close.
  const child=spawn(exe('pg_ctl'),args,{windowsHide:true,stdio:'ignore'});
  const code=await new Promise((yes,no)=>{child.once('error',no);child.once('exit',yes);});
  if(code!==0)throw new Error('Isolated PostgreSQL control failed; inspect private log');
}
const root=resolve(import.meta.dirname,'..');
const bin=process.env.VB_PG_BIN??'C:\\Program Files\\PostgreSQL\\18\\bin';
const exe=n=>join(bin,n+(process.platform==='win32'?'.exe':''));
if(!existsSync(exe('initdb'))||!existsSync(exe('pg_ctl')))throw new Error('Set VB_PG_BIN to an installed PostgreSQL 17/18 bin directory');
const run=join(root,'local-private','t03-'+Date.now()+'-'+randomUUID().slice(0,8));mkdirSync(run,{recursive:true});
const pass=randomBytes(32).toString('base64url'),appPass=randomBytes(32).toString('base64url');
writeFileSync(join(run,'owner-password'),pass,{mode:0o600});
writeFileSync(join(run,'signing-key'),randomBytes(48),{mode:0o600});
// Restrict the generated private directory to the current Windows user before starting DB.
if(process.platform==='win32'){
  const identity=(await exec('whoami',[],{windowsHide:true})).stdout.trim();
  await exec('icacls',[run,'/inheritance:r','/grant:r',`${identity}:(OI)(CI)F`],{windowsHide:true});
}
await exec(process.env.VB_PYTHON??'python',[join(root,'scripts','create-test-cert.py'),run],{windowsHide:true});
const socket=createServer();await new Promise((yes,no)=>{socket.once('error',no);socket.listen(0,'127.0.0.1',yes);});
const port=socket.address().port;await new Promise(yes=>socket.close(yes));
const database=join(run,'pgdata'),log=join(run,'postgres.log');
const settings={ownerUrl:`postgresql://vb_owner:${pass}@127.0.0.1:${port}/postgres`,appUrl:`postgresql://vb_runtime:${appPass}@127.0.0.1:${port}/postgres`,run,root,signingKey:join(run,'signing-key'),log,tlsCert:join(run,'tls.crt'),tlsKey:join(run,'tls.key')};
writeFileSync(join(run,'test-config.json'),JSON.stringify(settings),{mode:0o600});
await exec(exe('initdb'),['-D',database,'-U','vb_owner','--pwfile='+join(run,'owner-password'),'--auth=scram-sha-256','--encoding=UTF8','--no-locale'],{windowsHide:true});
writeFileSync(join(database,'postgresql.auto.conf'),`listen_addresses='127.0.0.1'\nport=${port}\nmax_connections=40\nfsync=on\nsynchronous_commit=on\nlog_statement='none'\nlog_parameter_max_length_on_error=0\nlog_error_verbosity='terse'\nlog_min_error_statement='panic'\n`);
let started=false;
try{
  await control(['-D',database,'-l',log,'-w','start']);started=true;
  console.log(JSON.stringify({event:'isolated_db_ready'}));
  const version=(await exec(exe('postgres'),['--version'],{windowsHide:true})).stdout.trim();
  const child=spawn(process.execPath,['--import','tsx','--test','--test-concurrency=1','--test-reporter=tap','tests/core.test.ts','tests/integration.test.ts'],{cwd:root,env:{...process.env,VB_TEST_CONFIG:join(run,'test-config.json')},windowsHide:true,stdio:['ignore','pipe','pipe']});
  let output='';child.stdout.on('data',b=>output+=b);child.stderr.on('data',b=>output+=b);
  const exit=await new Promise((yes,no)=>{child.on('error',no);child.on('close',yes);});
  writeFileSync(join(run,'test-raw.tap'),output,{mode:0o600});
  const summary={run_id:run.split(/[\\/]/).at(-1),tested_at:new Date().toISOString(),node:process.version,postgres:version,postgres17_verified:version.includes(' 17.'),transport:'loopback HTTPS with generated test CA/certificate verification; no browser/UI or cloud deployment',database_profile:'isolated local single primary; requireSync=false; no HA claim',status:exit===0?'PASS':'FAIL',tests:Number(output.match(/^# tests (\d+)/m)?.[1]??0),passed:Number(output.match(/^# pass (\d+)/m)?.[1]??0),failed:Number(output.match(/^# fail (\d+)/m)?.[1]??0),failed_cases:[...output.matchAll(/^not ok \d+ - (.+)$/gm)].map(m=>m[1])};
  mkdirSync(join(root,'evidence','T03'),{recursive:true});writeFileSync(join(root,'evidence','T03','test-summary.json'),JSON.stringify(summary,null,2));
  console.log(JSON.stringify(summary));
  if(exit!==0)process.exitCode=1;
}finally{
  if(started)await control(['-D',database,'-m','fast','-w','stop']);
}
