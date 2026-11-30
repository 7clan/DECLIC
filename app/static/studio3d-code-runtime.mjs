// Execute only in the existing isolated graphics worker. The caller's
// bindings live in an outer scope, not in the AI-authored function body.
// This permits local declarations, direct bindings, and context destructuring.
export function buildScene(code, THREE, scene, api){
 const context=Object.freeze({...THREE,THREE,scene,api});
 const build=new Function('THREE','scene','api','context',
  '"use strict"; return (function(){\n'+code+'\n}).call(undefined,context,scene,api);');
 return build(THREE,scene,api,context);
}
