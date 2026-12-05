// Compatibility compiler for the existing isolated scene worker.
// Never executes generated code on the server or expands its capabilities.
export function compileFragment(source,params){
 if(typeof source!=='string')throw TypeError('Expected code string');
 const trimmed=source.trim();
 const expected=params.slice(0,3).join('\\s*,\\s*');
 const full=params.join('\\s*,\\s*');
 const signature='(?:'+full+'|'+expected+')';
 const functionForm=new RegExp('^function(?:\\s+[A-Za-z_$][\\w$]*)?\\s*\\(\\s*'+signature+'\\s*\\)\\s*\\{([\\s\\S]*)\\}\\s*;?$');
 const arrowForm=new RegExp('^\\(\\s*'+signature+'\\s*\\)\\s*=>\\s*\\{([\\s\\S]*)\\}\\s*;?$');
 // Full body only; strict compilation still rejects malformed or ambiguous input.
 const match=trimmed.match(functionForm)||trimmed.match(arrowForm);
 const body=match?match[1]:source;
 return {fn:new Function(...params,'"use strict";\\n'.replace('\\n','\n')+body),form:match?'explicit_wrapper':'body'};
}
