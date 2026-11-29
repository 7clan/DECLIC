/* Studio experiments: bounded data-only arithmetic, no eval or generated code. */
(function(root){
'use strict';
const palette={ink:'#24314b',blue:'#4775c9',purple:'#6358dc',green:'#16866f',orange:'#e16c50',muted:'#8194ad',red:'#c33b50',cyan:'#15a7bd',gold:'#d4a12d',pink:'#cc5897'};
const ns='http://www.w3.org/2000/svg';
function number(v){if(typeof v!=='number'||!Number.isFinite(v)||Math.abs(v)>1e9)throw Error('Undefined or out-of-range value');return v;}
function evaluate(e,v,depth=0){
 if(depth>8)throw Error('Expression too deep');
 if(typeof e==='string'&&e.startsWith('$')&&Object.hasOwn(v,e.slice(1)))return number(v[e.slice(1)]);
 if(!Array.isArray(e))return number(e);
 const [op,...args]=e,unary=['abs','sqrt','sin','cos'],binary=['+','-','*','/','pow','min','max'];
 if(!(unary.includes(op)&&args.length===1||binary.includes(op)&&args.length===2))throw Error('Unsupported operation');
 const [a,b]=args.map(x=>evaluate(x,v,depth+1));
 let n;
 switch(op){case '+':n=a+b;break;case '-':n=a-b;break;case '*':n=a*b;break;case '/':n=a/b;break;case 'pow':if(Math.abs(b)>8)throw Error('Exponent too large');n=a**b;break;case 'min':n=Math.min(a,b);break;case 'max':n=Math.max(a,b);break;case 'abs':n=Math.abs(a);break;case 'sqrt':n=Math.sqrt(a);break;case 'sin':n=Math.sin(a);break;case 'cos':n=Math.cos(a);break;}
 return number(n);
}
root.DeclicExperimentMath={evaluate,palette};
})(globalThis);
