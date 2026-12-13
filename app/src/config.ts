import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
export interface Config {
  profile: 'local'|'solid'; origin:string; signingKey:Uint8Array; keyId:string;
  databaseUrl:string; requireSync:boolean; port:number;
  tls?:{cert:string;key:string};
  cacheUrl?:string;operationsToken?:string;listenHost?:string;
  deploymentPhase?:'T05'|'T06';
}
export function loadConfig(): Config {
  const path=process.env.VB_CONFIG;
  if(!path) throw new Error('VB_CONFIG must reference a protected local JSON file');
  const c=JSON.parse(readFileSync(resolve(path),'utf8')) as Record<string,unknown>;
  const profile=c.profile;
  if(profile!=='local' && profile!=='solid') throw new Error('Invalid profile');
  const key=typeof c.signing_key_file==='string'? readFileSync(c.signing_key_file):Buffer.alloc(0);
  if(key.length<32 || typeof c.key_id!=='string' || !/^[a-zA-Z0-9_-]{1,32}$/.test(c.key_id)) throw new Error('Invalid signing key configuration');
  if(typeof c.origin!=='string' || new URL(c.origin).origin!==c.origin || !c.origin.startsWith('https://')) throw new Error('An exact HTTPS origin is required');
  const deploymentPhase=c.deployment_phase;
  if(deploymentPhase!==undefined&&deploymentPhase!=='T05'&&deploymentPhase!=='T06')throw new Error('Invalid deployment phase');
  if(typeof c.database_url!=='string' || typeof c.require_sync!=='boolean' || (profile==='solid' && !c.require_sync && deploymentPhase!=='T05')) throw new Error('Invalid database durability configuration');
  const tls=objectTLS(c.tls);
  const cacheUrl=typeof c.cache_url==='string'?c.cache_url:undefined;
  if(cacheUrl&&(!/^https?:\/\/[a-zA-Z0-9.-]+:[0-9]+$/.test(cacheUrl)||(profile==='solid'&&!cacheUrl.startsWith('https://'))))throw new Error('Invalid internal cache URL; solid requires TLS');
  const operationsToken=typeof c.operations_token_file==='string'?readFileSync(c.operations_token_file,'utf8').trim():undefined;
  if(operationsToken&&operationsToken.length<32)throw new Error('Operations token too short');
  return {profile,origin:c.origin,signingKey:key,keyId:c.key_id,databaseUrl:c.database_url,requireSync:c.require_sync,deploymentPhase,port:typeof c.port==='number'?c.port:8443,cacheUrl,operationsToken,listenHost:c.container_local===true&&profile==='local'?'0.0.0.0':undefined,...(tls?{tls}:{})};
}
function objectTLS(value:unknown):Config['tls'] {
  if(!value) return undefined;
  const v=value as Record<string,unknown>;
  if(typeof v.cert!=='string'||typeof v.key!=='string') throw new Error('Invalid TLS files');
  return {cert:v.cert,key:v.key};
}
