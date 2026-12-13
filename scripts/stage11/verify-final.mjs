import https from 'node:https';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
const dir=process.argv[2],out=process.argv[3];
const spec=JSON.parse(readFileSync(join(dir,'deployment.json'),'utf8'));
if(spec.deployment_id!=='vb-t05-a832d26f5cb0'||spec.origin!=='https://192.0.2.9')throw Error('OWNED_ORIGIN_REQUIRED');
const agent=new https.Agent({keepAlive:true,ca:readFileSync(join(dir,'pki/ca.crt')),rejectUnauthorized:true});
const observations=[];
for(let i=0;i<30;i++){
  const row=await new Promise(resolve=>{
    const req=https.get(spec.origin+'/health/write-ready',{agent},res=>{
      let text='';res.on('data',b=>text+=b);res.on('error',()=>resolve({ok:false}));res.on('end',()=>{
        let b;try{b=JSON.parse(text)}catch{}
        resolve({at_utc:new Date().toISOString(),ok:res.statusCode===200&&b?.profile==='synchronous-required',app:res.headers['x-virtualbank-node']??'UNKNOWN'});
      });
    });req.on('error',()=>resolve({ok:false}));req.setTimeout(2000,()=>req.destroy());
  });
  observations.push(row);await new Promise(r=>setTimeout(r,500));
}
agent.destroy();
const last=observations.slice(-20),pass=last.every(x=>x.ok)&&['app1','app2'].every(n=>last.some(x=>x.app===n));
writeFileSync(out,JSON.stringify({status:pass?'PASS':'FAIL',observations},null,2));if(!pass)process.exitCode=2;
