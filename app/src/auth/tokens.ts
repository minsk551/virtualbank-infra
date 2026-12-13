import {randomUUID,timingSafeEqual} from 'node:crypto';
import {SignJWT,jwtVerify, type JWTPayload} from 'jose';
import type {Config} from '../config.js';
import {ApiError,uuid} from '../common.js';
export interface Session {actor:string; sessionId:string; expires:number}
export class Tokens {
  constructor(private config:Config){}
  async sign(audience:string, claims:JWTPayload,seconds:number):Promise<string>{
    return new SignJWT(claims).setProtectedHeader({alg:'HS256',kid:this.config.keyId,typ:'JWT'})
      .setIssuer('virtualbank').setAudience(audience).setIssuedAt().setExpirationTime(Math.floor(Date.now()/1000)+seconds).sign(this.config.signingKey);
  }
  async verify(token:string,audience:string):Promise<JWTPayload>{
    const r=await jwtVerify(token,this.config.signingKey,{algorithms:['HS256'],issuer:'virtualbank',audience,requiredClaims:['sub','iat','exp']});
    if(r.protectedHeader.kid!==this.config.keyId || r.protectedHeader.typ!=='JWT') throw new Error('Invalid key');
    return r.payload;
  }
  async issue(actor:string):Promise<{token:string;session:Session}>{
    const session={actor:uuid(actor),sessionId:randomUUID(),expires:Math.floor(Date.now()/1000)+900};
    return {token:await this.sign('virtualbank-api',{sub:session.actor,jti:session.sessionId},900),session};
  }
  async session(token?:string):Promise<Session>{
    try {
      if(!token) throw new Error('Missing');
      const p=await this.verify(token,'virtualbank-api');
      if(typeof p.jti!=='string'||!p.exp) throw new Error('Invalid');
      return {actor:uuid(p.sub),sessionId:uuid(p.jti),expires:p.exp};
    } catch { throw new ApiError(401,'UNAUTHENTICATED'); }
  }
  csrf(session?:Session){return this.sign('virtualbank-csrf',{sub:session?.sessionId??'anonymous',jti:randomUUID()},900);}
  async checkCSRF(origin:unknown,header:unknown,cookie:string|undefined,session?:Session){
    try{
      if(origin!==this.config.origin||typeof header!=='string'||!cookie||header.length>4096||header.length!==cookie.length) throw new Error('Missing');
      if(!timingSafeEqual(Buffer.from(header),Buffer.from(cookie))) throw new Error('Mismatch');
      const p=await this.verify(header,'virtualbank-csrf');
      if(p.sub!==(session?.sessionId??'anonymous')) throw new Error('Binding');
    }catch {throw new ApiError(403,'CSRF_FAILED');}
  }
}
export class LoginLimiter {
  private windows=new Map<string,{count:number;until:number}>();
  attempt(key:string,now=Date.now()){
    for(const [id,w] of this.windows) if(w.until<=now) this.windows.delete(id);
    let window=this.windows.get(key);
    if(!window){if(this.windows.size>=50000)throw new ApiError(429,'RATE_LIMITED');window={count:0,until:now+60000};this.windows.set(key,window);}
    if(++window.count>5)throw new ApiError(429,'RATE_LIMITED');
  }
}
