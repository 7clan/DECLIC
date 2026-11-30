// Execute only inside the isolated graphics worker.
// Accept both a builder body and a complete builder function expression.
export function buildScene(code, THREE, scene, api){
 const context=Object.freeze({...THREE,THREE,scene,api});
 const compile=source=>new Function('THREE','scene','api','context',
  '"use strict"; return (function(){\n'+source+'\n}).call(undefined,context,scene,api);');
 let build,expression=false;
 // Only compilation is retried. Never re-execute code after a runtime error.
 try{
  build=compile('return (\n'+code.trim().replace(/;+\s*$/,'')+'\n);');
  expression=true;
 }catch(error){
  if(!(error instanceof SyntaxError))throw error;
  build=compile(code);
 }
 const result=build(THREE,scene,api,context);
 return expression&&typeof result==='function'?result(context,scene,api):result;
}
