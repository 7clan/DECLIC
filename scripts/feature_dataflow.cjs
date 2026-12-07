/* General geometry-feature liveness analysis. No subject names or generated
 * geometry execution. Candidate edits are explicit alternatives, never applied
 * automatically. Production callers supply acorn from the trusted toolchain. */
'use strict';
const fs=require('node:fs');
function analyze(acorn,code){
 const ast=acorn.parse(code,{ecmaVersion:'latest',allowReturnOutsideFunction:true});
 const nodes=[];
 function walk(n,parent=null){if(!n||typeof n.type!=='string')return;nodes.push([n,parent]);for(const [k,v] of Object.entries(n)){if(k==='start'||k==='end')continue;if(Array.isArray(v)){for(const x of v)walk(x,n);}else if(v&&typeof v==='object')walk(v,n);}}
 walk(ast);
 const arrays=[];
 for(const stmt of ast.body){if(stmt.type!=='VariableDeclaration'||stmt.kind!=='const')continue;for(const d of stmt.declarations){if(d.id.type==='Identifier'&&d.init?.type==='ArrayExpression'&&d.init.elements.length===0)arrays.push({name:d.id.name,decl:d});}}
 const operations=new Map([['extrude',2],['revolve',2],['sweep',3]]);
 function tuple(n){return n?.type==='ArrayExpression'&&n.elements.every(e=>e&&e.type!=='SpreadElement')?n.elements.length:null;}
 const candidates=[],diagnostics=[];
 for(const a of arrays){
  // Reject ambiguous scopes/shadowing or any read beyond array mutation.
  if(nodes.filter(([n])=>n.type==='VariableDeclarator'&&n.id.type==='Identifier'&&n.id.name===a.name).length!==1)continue;
  if(nodes.some(([n])=>/^(Function|ArrowFunction|Class)/.test(n.type)))continue;
  const writes=[],uses=[];
  for(const [n,p] of nodes){if(n.type!=='Identifier'||n.name!==a.name||p===a.decl&&p.id===n)continue;
   if(p?.type==='MemberExpression'&&p.object===n&&!p.computed&&p.property.name==='push'){
    const call=nodes.find(([x])=>x.type==='CallExpression'&&x.callee===p)?.[0];
    if(call&&call.arguments.length===1&&tuple(call.arguments[0])!==null){writes.push(call);continue;}
   }
   uses.push(n);
  }
  if(!writes.length||uses.length)continue;
  const widths=new Set(writes.map(w=>tuple(w.arguments[0])));if(widths.size!==1)continue;
  const width=[...widths][0],lastWrite=Math.max(...writes.map(w=>w.end));
  const compatible=nodes.map(([n])=>n).filter(n=>n.type==='CallExpression'&&n.start>lastWrite&&n.callee?.type==='MemberExpression'&&!n.callee.computed&&n.callee.object?.name==='api'&&operations.get(n.callee.property.name)===width&&n.arguments[0]?.type==='ArrayExpression'&&n.arguments[0].elements.length>=2&&n.arguments[0].elements.every(e=>tuple(e)===width));
  diagnostics.push({feature:a.name,tuple_width:width,write_sites:writes.length,read_sites:0,compatible_calls:compatible.map(n=>({operation:n.callee.property.name,start:n.start})),scope:'Unconsumed computed geometry; intent is not established by syntax.'});
  if(compatible.length!==1)continue;
  const call=compatible[0],arg=call.arguments[0];
  candidates.push({feature:a.name,operation:call.callee.property.name,original_argument:code.slice(arg.start,arg.end),candidate_code:code.slice(0,arg.start)+a.name+code.slice(arg.end),scope:'One feature-data substitution candidate; not a certified correction or automatic replacement.'});
 }
 return {diagnostics,candidates};
}
module.exports={analyze};
if(require.main===module){const acorn=require(process.env.DECLIC_ACORN||'acorn');const rows=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));const results=rows.map(r=>({...r,...analyze(acorn,r.module_code)}));fs.writeFileSync(process.argv[3],JSON.stringify(results,null,2));}
