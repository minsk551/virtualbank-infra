import type {PgPool} from './db.js';
import type {Metrics} from './operations.js';
export interface PublicProducts {items:{id:string;kind:string;title:string;description:string;version:number}[];version:string}
export function validProducts(v:unknown):v is PublicProducts {
  if(!v||typeof v!=='object')return false;const x=v as PublicProducts;
  return Object.keys(x).sort().join(',')==='items,version'&&typeof x.version==='string'&&x.version.length<=64&&Array.isArray(x.items)&&x.items.length<=100&&x.items.every(i=>Object.keys(i).sort().join(',')==='description,id,kind,title,version'&&['id','kind','title','description'].every(k=>typeof i[k as keyof typeof i]==='string'&&String(i[k as keyof typeof i]).length<=2048)&&['PRODUCT','NOTICE'].includes(i.kind)&&Number.isSafeInteger(i.version));
}
export class Products {
  private inFlight?:Promise<{body:PublicProducts;cache:string}>;
  constructor(private pool:PgPool,private metrics:Metrics,private cacheUrl?:string){}
  async get(bypass=false){
    if(bypass){this.metrics.cache.bypass++;return {body:await this.readDB(),cache:'BYPASS'};}
    if(this.inFlight)return this.inFlight;
    this.inFlight=this.fetch().finally(()=>{this.inFlight=undefined;});return this.inFlight;
  }
  private async fetch(){
    if(this.cacheUrl){try{const r=await fetch(this.cacheUrl+'/v1/products',{signal:AbortSignal.timeout(150)});
      if(r.status===200){const text=await r.text();if(Buffer.byteLength(text)>65536)throw new Error();const data:unknown=JSON.parse(text);if(!validProducts(data))throw new Error();this.metrics.cache.hit++;return {body:data,cache:'HIT'};}
      if(r.status!==404)throw new Error();
    }catch{this.metrics.cache.error++;}}
    this.metrics.cache.miss++;const body=await this.readDB();
    if(this.cacheUrl){try{const r=await fetch(this.cacheUrl+'/v1/products',{method:'PUT',body:JSON.stringify(body),headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(150)});if(!r.ok)throw new Error();}catch{this.metrics.cache.error++;}}
    return {body,cache:'MISS'};
  }
  private async readDB():Promise<PublicProducts>{
    const r=await this.pool.query('SELECT id,kind,title,description,version FROM products ORDER BY id LIMIT 100');
    const body={items:r.rows,version:String(Math.max(0,...r.rows.map(x=>Number(x.version))))};if(!validProducts(body))throw new Error('Invalid public data');return body;
  }
}
