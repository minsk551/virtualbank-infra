import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createPool} from '../src/db.js';
import {migrate} from './migrate.js';
import {seed,type SeedCredential} from './seed.js';
import {invariants} from './invariants.js';
import {verifyPassword} from '../src/auth/password.js';
const cfg=JSON.parse(readFileSync(process.env.VB_TEST_CONFIG!,'utf8'));
const output=join(cfg.root,'evidence/T03-stage5');
const owner=createPool(cfg.ownerUrl);
// Fresh named database in the newly created, isolated cluster only.
await owner.query('CREATE DATABASE virtualbank_full');await owner.end();
const url=new URL(cfg.ownerUrl);url.pathname='/virtualbank_full';
const pool=createPool(url.href);
try{
 await migrate(pool);
 const credentials=JSON.parse(readFileSync(join(cfg.root,'local-private/full-seed/credentials.json'),'utf8')) as SeedCredential[];
 const start=performance.now();for(const index of [0,5000,9999]){if(!await verifyPassword(credentials[index]!.hash,credentials[index]!.password))throw Error('Native/JS Argon2 mismatch');}
 const fixture=await seed(pool,'full',credentials);
 writeFileSync(join(cfg.run,'full-fixture.json'),JSON.stringify(fixture),{mode:0o600,flag:'wx'});
 const result=await invariants(pool,fixture.expectedTotal);
 const version=(await pool.query('SELECT version() AS version')).rows[0].version;
 const report={postgres:version,postgres17_verified:/PostgreSQL 17\./.test(version),seed:20261211,size:'full',native_js_password_samples:3,credential_generation:'Python argon2-cffi; parameters identical to application; random independent salts and passwords',financial_sha256:fixture.financial_sha256,seed_elapsed_ms:fixture.elapsed_ms,validation_elapsed_ms:Math.round(performance.now()-start),database_bytes:fixture.database_bytes,...result};
 writeFileSync(join(output,'full-seed.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}finally{await pool.end();}
