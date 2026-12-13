// One bounded public-products object; no user-defined cache keys or financial endpoints.
import {createServer} from 'node:http';
import {pathToFileURL} from 'node:url';
import {validProducts} from './products.js';
export function createCacheServer(ttlMs=60000){
  let entry:{body:string;expires:number}|undefined;
  return createServer(async(req,res)=>{
    res.setHeader('Cache-Control','no-store');
    if(req.url==='/health/live'&&req.method==='GET'){res.end('ok');return;}
    if(req.url!=='/v1/products'){res.writeHead(404).end();return;}
    if(req.method==='GET'){if(entry&&Date.now()<entry.expires){res.setHeader('Content-Type','application/json');res.end(entry.body);}else{entry=undefined;res.writeHead(404).end();}return;}
    if(req.method!=='PUT'){res.writeHead(405).end();return;}
    try{let size=0;const chunks:Buffer[]=[];for await(const c of req){size+=c.length;if(size>65536){res.writeHead(413).end();req.resume();return;}chunks.push(c);}
      const data:unknown=JSON.parse(Buffer.concat(chunks).toString('utf8'));if(!validProducts(data)){res.writeHead(400).end();return;}
      entry={body:JSON.stringify(data),expires:Date.now()+ttlMs};res.writeHead(204).end();
    }catch{res.writeHead(400).end();}
  });
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const server=createCacheServer();server.requestTimeout=1000;server.headersTimeout=1000;
  server.listen(Number(process.env.VB_CACHE_PORT??8081),process.env.VB_CACHE_HOST??'127.0.0.1');
  process.on('SIGTERM',()=>server.close());process.on('SIGINT',()=>server.close());
}
