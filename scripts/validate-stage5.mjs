// Fresh owned loopback cluster only; never opens or alters an existing PostgreSQL service.
import {mkdirSync,writeFileSync,existsSync,readFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {randomBytes,randomUUID} from 'node:crypto';
import {execFile,spawn} from 'node:child_process';
import {promisify} from 'node:util';
import {createServer} from 'node:net';
const exec=promisify(execFile),root=resolve(import.meta.dirname,'..');
const targetMajor=Number(process.env.VB_DB_TARGET_MAJOR??18);
if(![17,18].includes(targetMajor))throw Error('Supported local target majors are 17 and 18');
const bin=process.env.VB_PG_BIN??`C:\\Program Files\\PostgreSQL\\${targetMajor}\\bin`,exe=n=>join(bin,n+(process.platform==='win32'?'.exe':''));
if(!existsSync(exe('postgres')))throw Error('Set VB_PG_BIN to the installed target PostgreSQL bin directory. No installation is performed.');
const version=(await exec(exe('postgres'),['--version'],{windowsHide:true})).stdout.trim();
if(!version.includes(` ${targetMajor}.`))throw Error('Installed PostgreSQL differs from VB_DB_TARGET_MAJOR');
const run=join(root,'local-private','stage5-'+Date.now()+'-'+randomUUID().slice(0,8));mkdirSync(run,{recursive:true});
const pass=randomBytes(32).toString('base64url'),appPass=randomBytes(32).toString('base64url');
writeFileSync(join(run,'owner-password'),pass,{mode:0o600});writeFileSync(join(run,'signing-key'),randomBytes(48),{mode:0o600});writeFileSync(join(run,'ops-token'),randomBytes(32).toString('base64url'),{mode:0o600});
if(process.platform==='win32'){const who=(await exec('whoami',[],{windowsHide:true})).stdout.trim();await exec('icacls',[run,'/inheritance:r','/grant:r',`${who}:(OI)(CI)F`],{windowsHide:true});}
await exec(process.env.VB_PYTHON??'python',[join(root,'scripts/create-test-cert.py'),run],{windowsHide:true});
const sock=createServer();await new Promise((yes,no)=>{sock.once('error',no);sock.listen(0,'127.0.0.1',yes);});const port=sock.address().port;await new Promise(yes=>sock.close(yes));
const data=join(run,'pgdata'),log=join(run,'postgres.log');
const cfg={ownerUrl:`postgresql://vb_owner:${pass}@127.0.0.1:${port}/postgres`,appUrl:`postgresql://vb_runtime:${appPass}@127.0.0.1:${port}/postgres`,run,root,signingKey:join(run,'signing-key'),log,tlsCert:join(run,'tls.crt'),tlsKey:join(run,'tls.key'),operationsToken:join(run,'ops-token'),pgBin:bin,pgData:data};
const cfgPath=join(run,'test-config.json');writeFileSync(cfgPath,JSON.stringify(cfg),{mode:0o600});
await exec(exe('initdb'),['-D',data,'-U','vb_owner','--pwfile='+join(run,'owner-password'),'--auth=scram-sha-256','--encoding=UTF8','--no-locale'],{windowsHide:true});
writeFileSync(join(data,'postgresql.auto.conf'),`listen_addresses='127.0.0.1'\nport=${port}\nmax_connections=50\nfsync=on\nsynchronous_commit=on\nlog_statement='none'\nlog_parameter_max_length_on_error=0\nlog_error_verbosity='terse'\nlog_min_error_statement='panic'\n`);
async function control(args){const c=spawn(exe('pg_ctl'),args,{windowsHide:true,stdio:'ignore'});const code=await new Promise((y,n)=>{c.once('error',n);c.once('exit',y);});if(code!==0)throw Error('Isolated DB control failed');}
async function child(args,name){const c=spawn(process.execPath,args,{cwd:root,env:{...process.env,VB_TEST_CONFIG:cfgPath},windowsHide:true,stdio:['ignore','pipe','pipe']});let out='';c.stdout.on('data',b=>out+=b);c.stderr.on('data',b=>out+=b);const exit=await new Promise((y,n)=>{c.once('error',n);c.once('close',y);});writeFileSync(join(run,name),out,{mode:0o600});return {exit,out};}
let started=false;mkdirSync(join(root,'evidence/T03-stage5'),{recursive:true});
try{
 await control(['-D',data,'-l',log,'-w','start']);started=true;console.log(JSON.stringify({event:'stage5_isolated_db_ready',postgres:version}));
 const flags=['--import','tsx','--test','--test-concurrency=1','--test-reporter=tap'];
 const unit=await child([...flags,'tests/core.test.ts'],'unit.tap');
 const integration=unit.exit===0?await child([...flags,'tests/integration.test.ts'],'integration.tap'):{exit:1,out:''};
 const core={exit:unit.exit||integration.exit,out:unit.out+'\n'+integration.out};
 const feature=core.exit===0?await child([...flags,'tests/stage5.test.ts'],'stage5.tap'):{exit:1,out:'Core failed; feature tests not run'};
 const sum=(text,label)=>[...text.matchAll(new RegExp('^# '+label+' (\\d+)','gm'))].reduce((s,m)=>s+Number(m[1]),0);
 const summarize=r=>({status:r.exit===0&&sum(r.out,'tests')>0?'PASS':'FAIL',tests:sum(r.out,'tests'),passed:sum(r.out,'pass'),failed:sum(r.out,'fail'),failed_cases:[...r.out.matchAll(/^not ok \d+ - (.+)$/gm)].map(m=>m[1])});
 const full=process.env.VB_RUN_FULL==='1'?await child(['--import','tsx','app/scripts/full-validation.ts'],'full-seed.log'):null;
 const summary={run_id:run.split(/[\\/]/).at(-1),tested_at:new Date().toISOString(),postgres:version,target_major:targetMajor,postgres17_verified:version.includes(' 17.'),node:process.version,core:summarize(core),features:summarize(feature),full_seed:full?(full.exit===0?'PASS':'FAIL'):'NOT_RUN',compose_runtime:'BLOCKED_DOCKER_ACCESS_DENIED',cloud:'NOT_RUN',git_write:'NOT_RUN'};
 writeFileSync(join(root,'evidence/T03-stage5/test-summary.json'),JSON.stringify(summary,null,2));console.log(JSON.stringify(summary));
 if(core.exit||feature.exit||full?.exit)process.exitCode=1;
}finally{if(started)await control(['-D',data,'-m','fast','-w','stop']);}
