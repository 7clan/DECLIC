/* Pure AST numeric interpreter, no eval or execution of authored JavaScript.
 * Only the bounded numeric data preceding a candidate constructor is evaluated.
 * Unsupported statements remain unresolved. No geometry semantics are inferred. */
'use strict';
const fs=require('node:fs');const assert=require('node:assert/strict');
const {analyze}=require('./feature_dataflow.cjs');
function recover(acorn,code,feature,end){
 const ast=acorn.parse(code,{ecmaVersion:'latest',allowReturnOutsideFunction:true});
 const env=new Map();let steps=0;
 const binary={'+':(a,b)=>a+b,'-':(a,b)=>a-b,'*':(a,b)=>a*b,'/':(a,b)=>a/b,'%':(a,b)=>a%b,'**':(a,b)=>a**b,'<':(a,b)=>a<b,'<=':(a,b)=>a<=b,'>':(a,b)=>a>b,'>=':(a,b)=>a>=b};
 const math={sin:Math.sin,cos:Math.cos,tan:Math.tan,sqrt:Math.sqrt,abs:Math.abs,min:Math.min,max:Math.max,atan2:Math.atan2};
 function step(){if(++steps>50000)throw Error('evaluation budget');}
 function value(n){step();if(!n)throw Error('missing numeric expression');switch(n.type){
 case 'Literal':if(typeof n.value==='number'&&Number.isFinite(n.value))return n.value;break;
 case 'Identifier':if(env.has(n.name))return env.get(n.name);break;
 case 'ArrayExpression':return n.elements.map(value);
 case 'UnaryExpression':if(n.operator==='-')return -value(n.argument);if(n.operator==='+')return +value(n.argument);break;
 case 'BinaryExpression':if(Object.hasOwn(binary,n.operator))return binary[n.operator](value(n.left),value(n.right));break;
 case 'MemberExpression':if(!n.computed&&n.object.name==='Math'&&n.property.name==='PI')return Math.PI;break;
 case 'CallExpression':if(n.callee.type==='MemberExpression'&&!n.callee.computed&&n.callee.object.name==='Math'&&Object.hasOwn(math,n.callee.property.name))return math[n.callee.property.name](...n.arguments.map(value));break;
 }
 throw Error('unsupported expression '+n.type);}
 function statement(n,strict=true){step();switch(n.type){
 case 'VariableDeclaration':for(const d of n.declarations){if(d.id.type!=='Identifier')throw Error('destructuring');try{env.set(d.id.name,value(d.init));}catch(e){if(strict)throw e;env.delete(d.id.name);}}return;
 case 'BlockStatement':for(const s of n.body)statement(s);return;
 case 'ExpressionStatement':{const e=n.expression;if(e.type==='UpdateExpression'&&e.argument.type==='Identifier'&&['++','--'].includes(e.operator)){env.set(e.argument.name,value(e.argument)+(e.operator==='++'?1:-1));return;}if(e.type==='CallExpression'&&e.callee.type==='MemberExpression'&&!e.callee.computed&&e.callee.property.name==='push'&&e.callee.object.type==='Identifier'){
  const a=env.get(e.callee.object.name);if(!Array.isArray(a)||a.length>=4096)throw Error('invalid array');a.push(...e.arguments.map(value));return;
 }throw Error('unsupported statement');}
 case 'ForStatement':statement(n.init);for(let i=0;value(n.test);i++){if(i>=4096)throw Error('loop budget');statement(n.body);statement({type:'ExpressionStatement',expression:n.update});}return;
 default:throw Error('unsupported statement '+n.type);}}
 for(const n of ast.body){if(n.end>end)break;statement(n,n.type!=='VariableDeclaration');}
 const result=env.get(feature);if(!Array.isArray(result)||result.length<2||!result.every(row=>Array.isArray(row)&&row.every(Number.isFinite)))throw Error('feature is not finite point data');return result;
}
function prove(acorn,rows){return rows.map(r=>{const a=analyze(acorn,r.module_code);for(const c of a.candidates){const d=a.diagnostics.find(x=>x.feature===c.feature);try{c.recovered_points=recover(acorn,r.module_code,c.feature,d.compatible_calls[0].start);c.literal_points=JSON.parse(c.original_argument);c.status='numeric_feature_recovered';}catch(e){c.status='unresolved';c.error=e.message;}}return {...r,...a};});}
module.exports={recover,prove};
if(require.main===module){const acorn=require(process.env.DECLIC_ACORN||'acorn');const rows=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));fs.writeFileSync(process.argv[3],JSON.stringify(prove(acorn,rows),null,2));}
