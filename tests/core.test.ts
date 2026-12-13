import {test} from 'node:test';
import assert from 'node:assert/strict';
import {randomBytes,randomUUID} from 'node:crypto';
import {SignJWT} from 'jose';
import {transferInput,object,ApiError,payloadHash} from '../app/src/common.js';
import {hashPassword,verifyPassword} from '../app/src/auth/password.js';
import {Tokens,LoginLimiter} from '../app/src/auth/tokens.js';
import type {Config} from '../app/src/config.js';
const config:Config={profile:'local',origin:'https://bank.test',signingKey:randomBytes(48),keyId:'test-v1',databaseUrl:'unused',requireSync:false,port:0};
test('V-F09 exact integer strings and strict object fields',()=>{
  const input={from_account_id:randomUUID(),to_account_number:'VB-00000001',amount:'1000000000'};
  assert.equal(transferInput(input).amount,'1000000000');
  for(const amount of ['0','-1','+1','1.2','1e3','01','1000000001',100,1.1,null,true,' 1'])assert.throws(()=>transferInput({...input,amount}),ApiError);
  assert.throws(()=>transferInput({...input,actor_id:randomUUID()}),ApiError);
  assert.throws(()=>object([],[]),ApiError);
  assert.equal(payloadHash(input),payloadHash({...input,from_account_id:input.from_account_id}));
});
test('V-F01 Argon2id PHC passwords verify and reject invalid input',async()=>{
  const a=await hashPassword('synthetic-unit-input'),b=await hashPassword('synthetic-unit-input');
  assert.notEqual(a,b);assert.ok(a.startsWith('$argon2id$v=19$'));
  assert.equal(await verifyPassword(a,'synthetic-unit-input'),true);assert.equal(await verifyPassword(a,'wrong'),false);
  assert.equal(await verifyPassword(a.replace('m=19456','m=999999999'),'synthetic-unit-input'),false);
});
test('V-F01 JWT signature issuer audience expiration and key id validation',async()=>{
  const t=new Tokens(config),actor=randomUUID(),issued=await t.issue(actor);
  assert.equal((await t.session(issued.token)).actor,actor);
  for(const options of [{iss:'wrong',aud:'virtualbank-api',exp:Math.floor(Date.now()/1000)+20,kid:'test-v1'},{iss:'virtualbank',aud:'wrong',exp:Math.floor(Date.now()/1000)+20,kid:'test-v1'},{iss:'virtualbank',aud:'virtualbank-api',exp:1,kid:'test-v1'},{iss:'virtualbank',aud:'virtualbank-api',exp:Math.floor(Date.now()/1000)+20,kid:'other'}]){
    const bad=await new SignJWT({sub:actor,jti:randomUUID()}).setProtectedHeader({alg:'HS256',kid:options.kid,typ:'JWT'}).setIssuer(options.iss).setAudience(options.aud).setIssuedAt().setExpirationTime(options.exp).sign(config.signingKey);
    await assert.rejects(()=>t.session(bad),{status:401});
  }
  const bad=await new SignJWT({sub:actor,jti:randomUUID()}).setProtectedHeader({alg:'HS512',kid:'test-v1',typ:'JWT'}).setIssuer('virtualbank').setAudience('virtualbank-api').setIssuedAt().setExpirationTime('1m').sign(config.signingKey);
  await assert.rejects(()=>t.session(bad),{status:401});
  await assert.rejects(()=>t.session(issued.token+'x'),{status:401});
});
test('V-F01 CSRF origin, cookie and session binding across instances',async()=>{
  const a=new Tokens(config),b=new Tokens(config),s=(await a.issue(randomUUID())).session;
  const csrf=await a.csrf(s);
  await b.checkCSRF(config.origin,csrf,csrf,s);
  await assert.rejects(()=>b.checkCSRF('https://elsewhere.test',csrf,csrf,s),{status:403});
  await assert.rejects(()=>b.checkCSRF(config.origin,csrf,csrf,undefined),{status:403});
  const other=(await a.issue(s.actor)).session;
  await assert.rejects(()=>b.checkCSRF(config.origin,csrf,csrf,other),{status:403});
});
test('V-F01 login rate window is bounded and expires',()=>{
  const l=new LoginLimiter();for(let n=0;n<5;n++)l.attempt('hash',0);
  assert.throws(()=>l.attempt('hash',0),{status:429});l.attempt('hash',60001);
});
