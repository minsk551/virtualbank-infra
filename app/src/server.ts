import {createServer} from 'node:https';
import {readFileSync} from 'node:fs';
import {loadConfig} from './config.js';
import {createPool} from './db.js';
import {handler} from './http.js';
async function main(){
  const config=loadConfig();
  if(!config.tls)throw new Error('HTTPS certificate and key files are required');
  const pool=createPool(config.databaseUrl);
  const server=createServer({cert:readFileSync(config.tls.cert),key:readFileSync(config.tls.key),minVersion:'TLSv1.2'},await handler(pool,config,event=>console.log(JSON.stringify(event))));
  server.requestTimeout=5000;server.headersTimeout=5000;server.timeout=5500;server.maxHeadersCount=50;
  server.listen(config.port,config.listenHost??(config.profile==='local'?'127.0.0.1':'0.0.0.0'));
  let stopping=false;
  const stop=()=>{if(stopping)return;stopping=true;server.close(()=>void pool.end());setTimeout(()=>{server.closeAllConnections();void pool.end();},6000).unref();};
  process.on('SIGINT',stop);process.on('SIGTERM',stop);
}
main().catch(()=>{console.error(JSON.stringify({event:'startup_failed'}));process.exitCode=1;});
