import {randomBytes,timingSafeEqual} from 'node:crypto';
import {argon2idAsync} from '@noble/hashes/argon2.js';
const options={m:19456,t:2,p:1,dkLen:32,asyncTick:10};
export async function hashPassword(password:string):Promise<string> {
  const salt=randomBytes(16);
  const hash=await argon2idAsync(password,salt,options);
  return `$argon2id$v=19$m=19456,t=2,p=1$${salt.toString('base64').replace(/=+$/,'')}$${Buffer.from(hash).toString('base64').replace(/=+$/,'')}`;
}
export async function verifyPassword(hash:string,password:string):Promise<boolean> {
  const parts=hash.split('$');
  if(parts.length!==6 || parts[1]!=='argon2id'||parts[2]!=='v=19'||parts[3]!=='m=19456,t=2,p=1') return false;
  const salt=Buffer.from(parts[4]!, 'base64'), expected=Buffer.from(parts[5]!,'base64');
  if(salt.length!==16 || expected.length!==32) return false;
  const actual=await argon2idAsync(password,salt,options);
  return timingSafeEqual(expected,actual);
}
