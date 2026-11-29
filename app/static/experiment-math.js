/* Studio experiments: bounded data-only arithmetic, no eval or generated code. */
(function(root){
'use strict';
const palette={ink:'#24314b',blue:'#4775c9',purple:'#6358dc',green:'#16866f',orange:'#e16c50',muted:'#8194ad',red:'#c33b50',cyan:'#15a7bd',gold:'#d4a12d',pink:'#cc5897'};
const ns='http://www.w3.org/2000/svg';
function number(v){if(typeof v!=='number'||!Number.isFinite(v)||Math.abs(v)>1e9)throw Error('Undefined or out-of-range value');return v;}
function fallDistance(t,g,k){if(t<0||g<=0||k<0)throw Error('Invalid fall parameters');if(k===0)return g*t*t/2;const z=k*t;if(z<1e-4)return g*t*t*(.5-z/6+z*z/24-z*z*z/120);return g/(k*k)*(z+Math.expm1(-z));}
function impactTime(h,g,k){if(h<0||g<=0||k<0)throw Error('Invalid impact parameters');if(h===0)return 0;if(k===0)return Math.sqrt(2*h/g);let lo=0,hi=Math.max(1,Math.sqrt(2*h/g));while(fallDistance(hi,g,k)<h){hi*=2;if(hi>1e6)throw Error('Impact beyond model range')}for(let i=0;i<50;i++){const m=(lo+hi)/2;if(fallDistance(m,g,k)<h)lo=m;else hi=m}return (lo+hi)/2;}
function evaluate(e,v,depth=0){
 if(depth>8)throw Error('Expression too deep');
 if(typeof e==='string'&&e.startsWith('$')&&Object.hasOwn(v,e.slice(1)))return number(v[e.slice(1)]);
 if(!Array.isArray(e))return number(e);
 const [op,...args]=e,unary=['abs','sqrt','sin','cos','exp'],binary=['+','-','*','/','pow','min','max'];
 if(!(unary.includes(op)&&args.length===1||binary.includes(op)&&args.length===2||['fall','impact'].includes(op)&&args.length===3))throw Error('Unsupported operation');
 const [a,b,c]=args.map(x=>evaluate(x,v,depth+1));
 let n;
 switch(op){case '+':n=a+b;break;case '-':n=a-b;break;case '*':n=a*b;break;case '/':n=a/b;break;case 'pow':if(Math.abs(b)>8)throw Error('Exponent too large');n=a**b;break;case 'min':n=Math.min(a,b);break;case 'max':n=Math.max(a,b);break;case 'abs':n=Math.abs(a);break;case 'sqrt':n=Math.sqrt(a);break;case 'sin':n=Math.sin(a);break;case 'cos':n=Math.cos(a);break;case 'exp':n=Math.exp(a);break;case 'fall':n=fallDistance(a,b,c);break;case 'impact':n=impactTime(a,b,c);break;}
 return number(n);
}
const api={evaluate,palette,fallDistance,impactTime};if(typeof module==='object'&&module.exports)module.exports=api;else root.DeclicExperimentMath=api;
})(globalThis);
