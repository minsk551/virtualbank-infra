import type {IncomingMessage,ServerResponse} from 'node:http';
import {createHmac,randomUUID,timingSafeEqual} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {Metrics,ready} from './operations.js';
import {Products} from './products.js';
import type {PgPool} from './db.js';
import type {Config} from './config.js';
import {ApiError,object,uuid} from './common.js';
import {Tokens,LoginLimiter,type Session} from './auth/tokens.js';
import {hashPassword,verifyPassword} from './auth/password.js';
import {Accounts} from './accounts/service.js';
import {Transfers} from './transfers/service.js';
export const AUTH='__Host-vb_auth',CSRF='__Host-vb_csrf';
function cookies(raw?:string){
  const result:Record<string,string>={};
  for(const pair of (raw??'').split(';')){
    const at=pair.indexOf('='); if(at<0)continue;
    const name=pair.slice(0,at).trim(),value=pair.slice(at+1).trim();
    if(name!==AUTH&&name!==CSRF)continue;
    if(name in result)throw new ApiError(400,'INVALID_COOKIES');result[name]=value;
  }
  return result;
}
const setCookie=(name:string,value:string,age=900)=>`${name}=${value}; Path=/; Secure; SameSite=Strict; Max-Age=${age}${name===AUTH?'; HttpOnly':''}`;
async function body(req:IncomingMessage){
  if(!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(req.headers['content-type']??''))throw new ApiError(400,'INVALID_CONTENT_TYPE');
  if(Number(req.headers['content-length']??0)>16384){req.resume();throw new ApiError(400,'BODY_TOO_LARGE');}
  const bytes=await new Promise<Buffer>((yes,no)=>{
    let size=0;const chunks:Buffer[]=[];
    const fail=(error:Error)=>{req.off('data',data);req.off('end',end);req.off('aborted',abort);req.off('error',fail);req.resume();no(error);};
    const data=(chunk:Buffer)=>{size+=chunk.length;if(size>16384){fail(new ApiError(400,'BODY_TOO_LARGE'));return;}chunks.push(chunk);};
    const end=()=>{req.off('aborted',abort);req.off('error',fail);yes(Buffer.concat(chunks));};
    const abort=()=>fail(new ApiError(400,'INVALID_BODY'));
    req.on('data',data);req.once('end',end);req.once('aborted',abort);req.once('error',fail);
  });
  try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch{throw new ApiError(400,'INVALID_JSON');}
}
export interface SafeLog {request_id:string;method:string;route:string;status:number;duration_ms:number}
export async function handler(pool:PgPool,config:Config,log:(event:SafeLog)=>void=()=>{}){
  const tokens=new Tokens(config),accounts=new Accounts(pool,tokens),transfers=new Transfers(pool,config.requireSync),limiter=new LoginLimiter();
  let activePasswords=0;
  const dummyHash=await hashPassword(randomUUID());
  const metrics=new Metrics(),products=new Products(pool,metrics,config.cacheUrl);
  return async(req:IncomingMessage,res:ServerResponse)=>{
    const requestId=randomUUID(),start=performance.now();let route='unmatched';
    const send=(status:number,value?:unknown)=>{
      res.statusCode=status;if(status===204){res.end();return;}
      res.setHeader('Content-Type','application/json; charset=utf-8');res.end(JSON.stringify(value));
    };
    res.setHeader('Cache-Control','no-store');res.setHeader('X-Request-Id',requestId);
    res.setHeader('X-Content-Type-Options','nosniff');res.setHeader('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'");
    res.on('finish',()=>{const elapsed=(performance.now()-start)/1000;metrics.record(route,req.method??'UNKNOWN',res.statusCode,elapsed);log({request_id:requestId,method:req.method??'UNKNOWN',route,status:res.statusCode,duration_ms:Math.round(elapsed*1e6)/1000});});
    try{
      if((req.url??'').length>8192)throw new ApiError(400,'INVALID_PATH');
      const url=new URL(req.url??'/',config.origin),path=url.pathname,method=req.method;
      const assets:Record<string,[string,string]>={'/':['index.html','text/html; charset=utf-8'],'/web/app.js':['app.js','text/javascript; charset=utf-8'],'/web/style.css':['style.css','text/css; charset=utf-8']};
      if(method==='GET'&&Object.hasOwn(assets,path)){
        route='web.asset';if(url.search)throw new ApiError(400,'INVALID_QUERY');const asset=assets[path]!;
        res.setHeader('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'");
        res.setHeader('Content-Type',asset[1]);res.end(readFileSync(new URL('../web/'+asset[0],import.meta.url)));return;
      }
      if(method==='GET'&&['/health/live','/health/ready','/health/write-ready','/metrics'].includes(path)){
        route=path==='/metrics'?'ops.metrics':path==='/health/live'?'ops.live':path==='/health/ready'?'ops.ready':'ops.write-ready';
        if(url.search)throw new ApiError(400,'INVALID_QUERY');
        if(path==='/metrics'){
          const supplied=Buffer.from(req.headers.authorization??''),expected=Buffer.from('Bearer '+(config.operationsToken??''));
          if(!config.operationsToken||supplied.length!==expected.length||!timingSafeEqual(supplied,expected))throw new ApiError(404,'NOT_FOUND');
          res.setHeader('Content-Type','text/plain; version=0.0.4; charset=utf-8');res.end(metrics.render());return;
        }
        const ok=path==='/health/live'||await ready(pool,path==='/health/write-ready',config.requireSync);
        send(ok?200:503,{status:ok?'ok':'unavailable',...(path==='/health/write-ready'?{profile:config.requireSync?'synchronous-required':config.profile==='solid'?'T05-primary-wal':'local-standalone'}:{})});return;
      }
      if(method==='GET'&&path==='/api/v1/products'){
        route='products.list';if(url.search&&url.search!=='?cache=off')throw new ApiError(400,'INVALID_QUERY');
        const data=await products.get(url.search==='?cache=off');res.setHeader('X-Product-Cache',data.cache);
        // Browser and Edge never cache; the explicit internal service holds public data only.
        send(200,data.body);return;
      }
      const jar=cookies(req.headers.cookie);
      const session=()=>tokens.session(jar[AUTH]);
      const csrf=(s?:Session)=>tokens.checkCSRF(req.headers.origin,req.headers['x-csrf-token'],jar[CSRF],s);
      if(method==='GET'&&path==='/api/v1/auth/csrf'){
        route='auth.csrf';if(url.search)throw new ApiError(400,'INVALID_QUERY');
        if(req.headers.origin&&req.headers.origin!==config.origin)throw new ApiError(403,'CSRF_FAILED');
        if(req.headers['sec-fetch-site']==='cross-site')throw new ApiError(403,'CSRF_FAILED');
        const s=jar[AUTH]?await session():undefined,token=await tokens.csrf(s);
        res.setHeader('Set-Cookie',setCookie(CSRF,token));send(200,{csrf_token:token});return;
      }
      if(method==='POST'&&path==='/api/v1/auth/login'){
        route='auth.login';if(url.search)throw new ApiError(400,'INVALID_QUERY');
        // Login uses whichever anonymous/authenticated CSRF state was issued to this browser.
        const existing=jar[AUTH]?await session():undefined;await csrf(existing);
        const b=object(await body(req),['login_id','password']);
        if(typeof b.login_id!=='string'||!/^[a-z0-9_-]{3,64}$/.test(b.login_id)||typeof b.password!=='string'||b.password.length<1||Buffer.byteLength(b.password)>256)throw new ApiError(400,'INVALID_LOGIN');
        limiter.attempt(createHmac('sha256',config.signingKey).update(b.login_id).digest('hex'));
        const found=await pool.query('SELECT id,password_hash FROM users WHERE login_id=$1',[b.login_id]);
        const user=found.rows[0];if(activePasswords>=4)throw new ApiError(429,'RATE_LIMITED');
        let ok=false;
        activePasswords++;try{ok=await verifyPassword(user?.password_hash??dummyHash,b.password);}finally{activePasswords--;}
        if(!user||!ok)throw new ApiError(401,'INVALID_CREDENTIALS');
        const issued=await tokens.issue(user.id),newCSRF=await tokens.csrf(issued.session);
        res.setHeader('Set-Cookie',[setCookie(AUTH,issued.token),setCookie(CSRF,newCSRF)]);
        send(200,{user:{id:user.id},expires_at:new Date(issued.session.expires*1000).toISOString(),csrf_token:newCSRF});return;
      }
      if(method==='POST'&&path==='/api/v1/auth/logout'){
        route='auth.logout';if(url.search)throw new ApiError(400,'INVALID_QUERY');const s=await session();await csrf(s);
        res.setHeader('Set-Cookie',[setCookie(AUTH,'',0),setCookie(CSRF,'',0)]);send(204);return;
      }
      if(method==='GET'&&path==='/api/v1/accounts'){
        route='accounts.list';if(url.search)throw new ApiError(400,'INVALID_QUERY');const s=await session();send(200,{accounts:await accounts.list(s.actor)});return;
      }
      const history=path.match(/^\/api\/v1\/accounts\/([^/]+)\/transactions$/);
      if(method==='GET'&&history){route='accounts.transactions';const s=await session();send(200,await accounts.transactions(s.actor,history[1]!,url.searchParams));return;}
      if(method==='POST'&&path==='/api/v1/transfers'){
        route='transfers.create';if(url.search)throw new ApiError(400,'INVALID_QUERY');const s=await session();await csrf(s);
        const key=uuid(req.headers['idempotency-key']);
        const result=await transfers.execute(s.actor,key,await body(req));
        if(result.replayed)res.setHeader('Idempotency-Replayed','true');
        if(result.http===409){send(409,{error:{code:(result.body as {error_code:string}).error_code,message:'Transfer rejected',request_id:requestId},result:result.body});}
        else send(result.http,result.body);
        return;
      }
      const keyPath=path.match(/^\/api\/v1\/transfers\/by-key\/([^/]+)$/);
      if(method==='GET'&&keyPath){route='transfers.by-key';if(url.search)throw new ApiError(400,'INVALID_QUERY');const s=await session();send(200,await transfers.byKey(s.actor,keyPath[1]!));return;}
      throw new ApiError(404,'NOT_FOUND');
    }catch(e){
      const error=e instanceof ApiError?e:new ApiError(503,'DB_UNAVAILABLE');
      if(error.status===429)res.setHeader('Retry-After','60');
      send(error.status,{error:{code:error.code,message:error.code==='RESULT_UNKNOWN'?'Result unknown; query or retry using the same key':'Request could not be completed',request_id:requestId}});
    }
  };
}
