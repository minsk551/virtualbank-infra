import type {PgPool,PoolClient} from './db.js';
import {Transfers} from './transfers/service.js';
export class Metrics {
  private counts=new Map<string,number>();private durations=new Map<string,number>();
  cache={hit:0,miss:0,bypass:0,error:0};
  record(route:string,method:string,status:number,seconds:number){
    const verb=['GET','POST'].includes(method)?method:'OTHER';
    const key=`route="${route}",method="${verb}",status="${status}"`;
    this.counts.set(key,(this.counts.get(key)??0)+1);this.durations.set(key,(this.durations.get(key)??0)+seconds);
  }
  render(){return '# TYPE vb_http_requests_total counter\n'+[...this.counts].map(([k,v])=>`vb_http_requests_total{${k}} ${v}`).join('\n')+'\n# TYPE vb_http_duration_seconds_sum counter\n'+[...this.durations].map(([k,v])=>`vb_http_duration_seconds_sum{${k}} ${v}`).join('\n')+'\n# TYPE vb_product_cache_total counter\n'+Object.entries(this.cache).map(([k,v])=>`vb_product_cache_total{result="${k}"} ${v}`).join('\n')+`\n# TYPE vb_process_uptime_seconds gauge\nvb_process_uptime_seconds ${process.uptime()}\n# TYPE vb_process_rss_bytes gauge\nvb_process_rss_bytes ${process.memoryUsage().rss}\n`;}
}
// One 500ms budget covers pool acquisition and the probe; destroy timed-out clients.
export async function ready(pool:PgPool,write:boolean,requireSync:boolean):Promise<boolean>{
  let expired=false,client:PoolClient|undefined;let timer:NodeJS.Timeout|undefined;
  const check=(async()=>{try{const c=await pool.connect();if(expired){c.release(true);return false;}client=c;
    if(write)await new Transfers(pool,requireSync).admit(c);
    else {const r=await c.query('SELECT pg_is_in_recovery() AS standby');if(r.rows[0].standby)return false;}
    return true;
  }catch{return false;}finally{if(client){client.release(expired);client=undefined;}}})();
  const timeout=new Promise<boolean>(resolve=>{timer=setTimeout(()=>{expired=true;resolve(false);},500);});
  const result=await Promise.race([check,timeout]);clearTimeout(timer);return result;
}
