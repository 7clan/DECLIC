import {build} from 'esbuild';
import {fileURLToPath} from 'node:url';
const here=fileURLToPath(new URL('.',import.meta.url));
const worker=await build({entryPoints:[here+'../app/static/studio3d-custom-worker.mjs'],bundle:true,format:'iife',minify:true,write:false,nodePaths:[here+'node_modules']});
await build({entryPoints:[here+'../app/static/studio3d-sandbox-entry.mjs'],bundle:true,format:'iife',minify:true,outfile:here+'../app/static/studio3d-sandbox.bundle.js',nodePaths:[here+'node_modules'],define:{__WORKER_SOURCE__:JSON.stringify(worker.outputFiles[0].text)}});
await build({entryPoints:[here+'../app/static/studio3d-entry.mjs'],bundle:true,format:'iife',minify:true,outfile:here+'../app/static/studio3d.bundle.js',nodePaths:[here+'node_modules']});
