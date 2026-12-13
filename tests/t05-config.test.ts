import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {loadConfig} from '../app/src/config.js';
import {Transfers} from '../app/src/transfers/service.js';
import type {PgPool,PoolClient} from '../app/src/db.js';

test('solid primary-WAL bootstrap requires explicit T05; later phases require a synchronous standby',()=>{
  const dir=mkdtempSync(join(tmpdir(),'vb-t05-config-'));
  writeFileSync(join(dir,'key'),Buffer.alloc(48,1));
  const prior=process.env.VB_CONFIG;process.env.VB_CONFIG=join(dir,'config.json');
  const base={profile:'solid',origin:'https://bank.test',signing_key_file:join(dir,'key'),key_id:'test',database_url:'postgresql://fixture',require_sync:false};
  const put=(fields:object)=>writeFileSync(process.env.VB_CONFIG!,JSON.stringify({...base,...fields}));
  try{
    put({});assert.throws(()=>loadConfig());
    put({deployment_phase:'T05'});assert.equal(loadConfig().requireSync,false);assert.equal(loadConfig().profile,'solid');
    put({deployment_phase:'T06'});assert.throws(()=>loadConfig());
    put({deployment_phase:'T06',require_sync:true});assert.equal(loadConfig().requireSync,true);
    put({deployment_phase:'T05-typo'});assert.throws(()=>loadConfig());
  }finally{if(prior===undefined)delete process.env.VB_CONFIG;else process.env.VB_CONFIG=prior;}
});

test('WAL on is mandatory even without standby; synchronous mode still rejects a missing standby',async()=>{
  const row={standby:false,readonly:'off',durability:'on',partners:'',synced:false};
  const client={query:async()=>({rows:[row]})} as unknown as PoolClient;
  await new Transfers({} as PgPool,false).admit(client);
  row.durability='off';await assert.rejects(()=>new Transfers({} as PgPool,false).admit(client),{status:503});
  row.durability='on';await assert.rejects(()=>new Transfers({} as PgPool,true).admit(client),{status:503});
  row.partners='FIRST 1 (db2)';row.synced=true;await new Transfers({} as PgPool,true).admit(client);
});
