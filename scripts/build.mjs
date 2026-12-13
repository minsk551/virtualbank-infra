import {spawnSync} from 'node:child_process';
import {cpSync,mkdirSync} from 'node:fs';
const r=spawnSync(process.execPath,['node_modules/typescript/bin/tsc'],{stdio:'inherit'});if(r.status!==0)process.exit(r.status??1);
for(const name of ['web','db/migrations']){mkdirSync('dist/app/'+name,{recursive:true});cpSync('app/'+name,'dist/app/'+name,{recursive:true});}
