import {build} from 'esbuild';
import {fileURLToPath} from 'node:url';
const here=fileURLToPath(new URL('.',import.meta.url));
await build({entryPoints:[here+'../app/static/studio3d-entry.mjs'],bundle:true,format:'iife',minify:true,outfile:here+'../app/static/studio3d.bundle.js',nodePaths:[here+'node_modules']});
