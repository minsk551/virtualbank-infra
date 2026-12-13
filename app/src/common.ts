import {createHash, randomUUID} from 'node:crypto';

export class ApiError extends Error {
  constructor(public status: number, public code: string) { super(code); }
}
export const uuid = (x: unknown): string => {
  if (typeof x !== 'string' || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(x)) throw new ApiError(400,'INVALID_UUID');
  return x.toLowerCase();
};
export function object(x: unknown, required: string[], optional: string[] = []): Record<string,unknown> {
  if (!x || typeof x !== 'object' || Array.isArray(x)) throw new ApiError(400,'INVALID_BODY');
  const v = x as Record<string,unknown>;
  if (Object.keys(v).some(k => ![...required,...optional].includes(k)) || required.some(k => !(k in v))) throw new ApiError(400,'INVALID_FIELDS');
  return v;
}
export interface TransferInput { from_account_id: string; to_account_number: string; amount: string }
export function transferInput(x: unknown): TransferInput {
  const b=object(x,['from_account_id','to_account_number','amount']);
  if (typeof b.amount!=='string' || !/^[1-9][0-9]{0,9}$/.test(b.amount) || BigInt(b.amount)>1000000000n) throw new ApiError(400,'INVALID_AMOUNT');
  if (typeof b.to_account_number!=='string' || !/^VB-[A-Z0-9-]{1,40}$/.test(b.to_account_number)) throw new ApiError(400,'INVALID_ACCOUNT');
  return {from_account_id:uuid(b.from_account_id),to_account_number:b.to_account_number,amount:b.amount};
}
export const payloadHash = (p: TransferInput) => createHash('sha256').update(JSON.stringify([p.from_account_id,p.to_account_number,p.amount,'KRW'])).digest('hex');
export const masked = (n:string) => 'VB-****'+n.slice(-4);
export const newId=()=>randomUUID();
