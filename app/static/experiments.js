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
const V=(id,label,unit,min,max,step,value)=>({id,label,unit,min,max,step,value});
const O=(label,unit,expr)=>({label,unit,expr});
const L=(x1,y1,x2,y2,color='ink',visible=1)=>({kind:'line',x1,y1,x2,y2,color,visible});
const C=(x,y,r,color='blue')=>({kind:'circle',x,y,r,color});
const R=(x,y,w,h,color='blue')=>({kind:'rect',x,y,w,h,color});
const T=(x,y,text,color='ink')=>({kind:'text',x,y,text,color});
const mul=(a,b)=>['*',a,b],add=(a,b)=>['+',a,b],sub=(a,b)=>['-',a,b],div=(a,b)=>['/',a,b],min=(a,b)=>['min',a,b],max=(a,b)=>['max',a,b];
function catalog(fr=false){
 const s=(en,frText)=>fr?frText:en;
 const reflect=mul('$sun',div('$albedo',100)),absorb=sub('$sun',reflect),raceX=v=>add(65,mul(4.7,min(100,mul(v,'$time'))));
 return {
 albedo:{title:s('Albedo & energy balance','Albédo et bilan énergétique'),assumptions:s('Opaque surface; no transmission. Surface temperature is not calculated. Incident energy is uniform.','Surface opaque, sans transmission. La température de surface n’est pas calculée. Énergie incidente uniforme.'),variables:[V('albedo',s('Reflectivity','Réflectivité'), '%',0,100,1,85),V('sun',s('Incoming sunlight','Rayonnement incident'),'W/m²',100,1000,50,600)],outputs:[O(s('Reflected energy','Énergie réfléchie'),'W/m²',reflect),O(s('Absorbed energy','Énergie absorbée'),'W/m²',absorb)],objects:[C(95,65,32,'gold'),L(130,93,270,220,'gold'),R(70,220,460,46,'muted'),L(280,219,add(280,mul(2,'$albedo')),sub(220,mul(1.6,'$albedo')),'blue'),L(270,225,270,add(225,mul(.55,sub(100,'$albedo'))),'orange'),T(350,30,s('Reflected / absorbed','Réfléchi / absorbé')),R(70,290,mul(4.6,'$albedo'),18,'blue'),R(add(70,mul(4.6,'$albedo')),290,mul(4.6,sub(100,'$albedo')),18,'orange')]},
 race:{clock:'time',title:s('Runner vs cyclist','Coureur et cycliste'),assumptions:s('100 m track, constant speeds, simultaneous start. Slider shows elapsed time.','Piste de 100 m, vitesses constantes, départ simultané. Le curseur indique le temps écoulé.'),variables:[V('bike',s('Cyclist speed','Vitesse vélo'),'m/s',1,20,1,10),V('runner',s('Runner speed','Vitesse coureur'),'m/s',1,12,1,5),V('time',s('Elapsed time','Temps écoulé'),'s',0,30,.5,10)],outputs:[O(s('Cyclist finish time','Temps vélo'),'s',div(100,'$bike')),O(s('Runner finish time','Temps coureur'),'s',div(100,'$runner'))],objects:[L(65,120,535,120,'muted'),L(65,235,535,235,'muted'),L(65,70,65,270),L(535,70,535,270,'red'),T(65,48,s('Start','Départ')),T(535,48,'100 m'),T(120,94,s('Cyclist','Vélo'),'green'),T(120,210,s('Runner','Coureur'),'orange'),C(raceX('$bike'),120,15,'green'),C(raceX('$runner'),235,15,'orange')]},
 truss:{title:s('Truss bracing','Contreventement du treillis'),assumptions:s('Four ideal pin joints, crossing diagonals not connected; internal rigidity only, supports must be checked separately.','Quatre nœuds articulés idéaux, diagonales non reliées au croisement ; vérifier les appuis séparément.'),variables:[V('braces',s('Diagonal members','Barres diagonales'),'',0,2,1,1)],outputs:[O(s('Members','Barres'),'',add(4,'$braces')),O(s('Member excess vs 5','Écart à 5 barres'),'',sub('$braces',1))],objects:[L(170,65,430,65),L(430,65,430,255),L(430,255,170,255),L(170,255,170,65),L(170,255,430,65,'green',min(1,'$braces')),L(170,65,430,255,'purple',max(0,sub('$braces',1))),C(170,65,6),C(430,65,6),C(170,255,6),C(430,255,6),T(300,305,s('Four joints · required members = 5','Quatre nœuds · 5 barres nécessaires'))]},
 beam:{title:s('Beam support reactions','Réactions aux appuis'),assumptions:s('8 m simply supported beam, one downward point load, static equilibrium, no beam self-weight.','Poutre de 8 m simplement appuyée, charge ponctuelle verticale, équilibre statique, poids propre négligé.'),variables:[V('load',s('Point load','Charge ponctuelle'),'kN',0,40,1,12),V('pos',s('Load position','Position de charge'),'m',0,8,.1,2)],outputs:[O('RA','kN',div(mul('$load',sub(8,'$pos')),8)),O('RB','kN',div(mul('$load','$pos'),8))],objects:[L(65,175,535,175),L(65,175,45,205),L(65,175,85,205),L(45,205,85,205),L(535,175,515,205),L(535,175,555,205),L(515,205,555,205),L(add(65,mul(58.75,'$pos')),80,add(65,mul(58.75,'$pos')),165,'red'),T(300,40,s('Downward point load','Charge verticale')),T(65,245,'A'),T(535,245,'B'),L(65,280,535,280,'muted'),T(300,310,'L = 8 m')]},
 ohm:{title:s('Ohm’s law','Loi d’Ohm'),assumptions:s('Ideal ohmic resistor, constant resistance and DC voltage. No heating or source limitations.','Résistance ohmique idéale et tension continue. Échauffement et limites de source ignorés.'),variables:[V('voltage',s('Voltage','Tension'),'V',0,24,1,12),V('resistance',s('Resistance','Résistance'),'Ω',2,24,1,6)],outputs:[O(s('Current','Courant'),'A',div('$voltage','$resistance')),O(s('Power','Puissance'),'W',div(mul('$voltage','$voltage'),'$resistance'))],objects:[L(95,100,220,100),L(380,100,505,100),L(505,100,505,210),L(505,210,95,210),L(95,210,95,130),L(75,130,115,130,'blue'),L(85,120,105,120,'blue'),R(220,80,160,40,'orange'),T(300,60,'R'),T(95,65,'V'),T(300,255,s('Current magnitude','Intensité du courant')),R(70,270,mul(38,div('$voltage','$resistance')),20,'green')]},
 fall:{clock:'time',title:s('Free fall in vacuum','Chute libre dans le vide'),assumptions:s('Released from rest, constant gravity, no air resistance. Motion stops at the floor.','Départ sans vitesse initiale, gravité constante, sans résistance de l’air. Arrêt au sol.'),variables:[V('height',s('Release height','Hauteur initiale'),'m',1,30,1,20),V('g',s('Gravity','Gravité'),'m/s²',1,20,.1,9.8),V('time',s('Elapsed time','Temps écoulé'),'s',0,8,.1,1)],outputs:[O(s('Time to ground','Temps de chute'),'s',['sqrt',div(mul(2,'$height'),'$g')]),O(s('Distance fallen','Distance parcourue'),'m',min('$height',mul(.5,mul('$g',['pow','$time',2]))))],objects:[L(100,280,500,280),L(300,40,300,280,'muted'),C(300,sub(265,mul(7.5,sub('$height',min('$height',mul(.5,mul('$g',['pow','$time',2])))))),13,'blue'),T(300,25,s('Ideal vacuum','Vide idéal')),T(300,310,s('Ground','Sol'))]},
 genetics:{title:s('Allele frequencies','Fréquences alléliques'),assumptions:s('Hardy–Weinberg model for two alleles in a large randomly mating population, without selection, migration or mutation.','Modèle de Hardy-Weinberg à deux allèles : population grande, accouplement aléatoire, sans sélection, migration ni mutation.'),variables:[V('p',s('Frequency of A','Fréquence de A'),'',0,1,.01,.6)],outputs:[O('AA','% ',mul(100,['pow','$p',2])),O('Aa','%',mul(200,mul('$p',sub(1,'$p')))),O('aa','%',mul(100,['pow',sub(1,'$p'),2]))],objects:[T(145,40,'AA'),T(300,40,'Aa'),T(455,40,'aa'),R(95,sub(280,mul(210,['pow','$p',2])),100,mul(210,['pow','$p',2]),'blue'),R(250,sub(280,mul(420,mul('$p',sub(1,'$p')))),100,mul(420,mul('$p',sub(1,'$p'))),'green'),R(405,sub(280,mul(210,['pow',sub(1,'$p'),2])),100,mul(210,['pow',sub(1,'$p'),2]),'purple'),L(60,280,540,280)]}
 };
}
function suggest(q){q=q.toLowerCase();if(/albedo|albédo|reflectivity|réflectivité/.test(q))return 'albedo';if(/truss|treillis|diagonal brac/.test(q))return 'truss';if(/bicycle|cyclist|runner|vélo|coureur|race/.test(q))return 'race';if(/ohm|resistor|résistance électrique/.test(q))return 'ohm';if(/hardy|allele|allèle/.test(q))return 'genetics';if(/vacuum|free fall|chute libre|gravity|gravité|feather|plume/.test(q))return 'fall';if(/beam|poutre|support reaction|réaction d.appui/.test(q))return 'beam';return '';}
function defaults(plan){return Object.fromEntries(plan.variables.map(x=>[x.id,x.value]));}
function results(plan,values){return plan.outputs.map(o=>({...o,value:evaluate(o.expr,values)}));}
function format(n){return Number(n.toFixed(3)).toString();}
function mount({host,ask,generate,language,onModeChange=()=>{}}){
 let plan=null,values={},model='',context=null,revision=0,controller=null,custom=false;
 const tr=(en,fr,ar)=>language()==='fr'?fr:language()==='ar'?(ar||en):en;
 const el=(tag,txt)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;return n;};
 const button=(txt,fn,cls='secondary-btn')=>{const n=el('button',txt);n.type='button';n.className=cls;n.onclick=fn;return n;};
 const modes=el('div');modes.className='studio-workspace-modes';modes.setAttribute('role','group');modes.setAttribute('aria-label','Studio workspace mode');
 const explain=button(tr('Explain','Expliquer'),()=>showMode('explain'));
 explain.id='studio-explain-mode';explain.setAttribute('aria-controls','studio-explanation');
 let sim=null,fallingModels=null;
 const launch=button(tr('Experiment','Expérimenter','التجربة'),()=>showMode('experiment'));
 function showMode(mode){
  const active=mode==='experiment';
  explain.textContent=tr('Explain','Expliquer','الشرح');launch.textContent=tr('Experiment','Expérimenter','التجربة');
  explain.setAttribute('aria-pressed',String(!active));launch.setAttribute('aria-pressed',String(active));launch.setAttribute('aria-expanded',String(active));
  explain.className=active?'secondary-btn':'primary-btn';launch.className=active?'primary-btn':'secondary-btn';
  panel.hidden=!active;if(!active)sim?.pause();
  if(active&&!plan){fillOptions();const q=context?.question||'';const choice=fallingModels&&/feather|plume|ريشة|pen and|stylo/.test(q.toLowerCase())?'falling_objects':suggest(q);select.value=choice;if(choice)load(choice);}
  onModeChange(mode);
 }
 launch.id='experiment-open';launch.setAttribute('aria-expanded','false');launch.setAttribute('aria-controls','experiment-panel');
 const panel=el('section');panel.id='experiment-panel';panel.className='experiment-panel';panel.hidden=true;
 const heading=el('h3',tr('What if? Interactive lab','Et si ? Laboratoire interactif'));
 const hint=el('p',tr('Change the sliders to explore. Built-in models use local formulas; custom AI models are illustrative and need checking.','Modifiez les curseurs. Les modèles intégrés utilisent des formules locales ; les modèles IA sont illustratifs et à vérifier.'));hint.className='muted mini';
 const select=el('select');select.id='experiment-model';select.setAttribute('aria-label','Experiment model');
 const customBtn=button(tr('Create from lesson with AI','Créer depuis la leçon avec IA'),async()=>{
  if(!context){status.textContent=tr('Ask Studio Live a question first.','Posez d’abord une question dans Studio Live.');return;}
  if(controller)controller.abort();
  controller=new AbortController();const signal=controller.signal,rev=++revision;
  customBtn.disabled=true;status.textContent=tr('Designing an interactive model…','Création d’un modèle interactif…');
  try{const response=await generate(context,signal);if(rev!==revision||signal.aborted)return;setPlan(response.plan,true);select.value='';status.textContent=tr('AI illustrative model · '+response.provider+' · not independently verified','Modèle IA illustratif · '+response.provider+' · non vérifié');}
  catch(e){if(rev===revision&&!signal.aborted)status.textContent=String(e.message||e);}
  finally{if(rev===revision)customBtn.disabled=false;}
 });
 customBtn.id='experiment-custom';
 const toolbar=el('div');toolbar.className='experiment-toolbar';toolbar.append(select,customBtn);
 const status=el('p');status.id='experiment-status';status.className='muted mini';status.setAttribute('role','status');
 const title=el('h4');title.id='experiment-title';
 const assumptions=el('p');assumptions.className='muted mini';
 const board=document.createElementNS(ns,'svg');board.setAttribute('viewBox','0 0 600 330');board.setAttribute('role','img');board.id='experiment-board';
 const controls=el('div');controls.className='experiment-controls';
 const output=el('div');output.id='experiment-outputs';output.className='experiment-outputs';output.setAttribute('aria-live','polite');
 const reset=button(tr('Reset variables','Réinitialiser'),()=>{if(plan){sim.pause();values=defaults(plan);if(!challenge.hidden){output.hidden=true;prediction.value='';feedback.textContent='';}buildControls();render();sim.sync();}});reset.id='experiment-reset';
 const follow=button(tr('Ask AI about these changes','Interroger l’IA sur ces changements'),()=>{
  if(!plan)return;
  const data=plan.variables.map(x=>x.label+'='+format(values[x.id])+' '+x.unit).join('; ');
  let computed='';try{computed=results(plan,values).map(x=>x.label+'='+format(x.value)+' '+x.unit).join('; ');}catch{}
  const initial=plan.variables.map(x=>x.label+'='+format(x.value)+' '+x.unit).join('; ');
  let baseline='';try{baseline=results(plan,defaults(plan)).map(x=>x.label+'='+format(x.value)+' '+x.unit).join('; ');}catch{}
  const intro=tr('In the experiment "','Dans l’expérience "');
  ask((intro+plan.title+'", '+tr('I changed the variables to ','j’ai modifié les variables : ')+data+tr('. Model outputs: ','. Résultats : ')+computed+tr('. Explain what changed and why. Initial variables: ','. Explique les changements. Variables initiales : ')+initial+tr('. Initial outputs: ','. Résultats initiaux : ')+baseline+tr('. Check assumptions: ','. Vérifie les hypothèses : ')+plan.assumptions).slice(0,800));
 });follow.id='experiment-ask';
 const actions=el('div');actions.className='experiment-toolbar';actions.append(reset,follow);
 const challenge=el('div');challenge.className='experiment-challenge';
 const question=el('label');question.htmlFor='experiment-prediction';
 const prediction=el('input');prediction.type='number';prediction.step='any';prediction.id='experiment-prediction';prediction.placeholder=tr('Your prediction','Votre prédiction');
 const feedback=el('p');feedback.setAttribute('role','status');feedback.id='experiment-feedback';
 const check=button(tr('Check prediction','Vérifier la prédiction'),()=>{if(!plan||prediction.value==='')return;try{const expected=results(plan,values)[0];const answer=Number(prediction.value);const correct=Number.isFinite(answer)&&Math.abs(answer-expected.value)<=Math.max(.01,Math.abs(expected.value)*.01);feedback.textContent=(correct?tr('Correct for this model.','Correct pour ce modèle.'):tr('Try again. Revisit the relationship.','Réessayez. Revoyez la relation.'))+(custom?tr(' AI model may be inaccurate.',' Le modèle IA peut être inexact.'):'');if(correct)output.hidden=false;}catch{feedback.textContent=tr('Undefined at these settings.','Non défini pour ces paramètres.');}});check.id='experiment-check';
 const toggle=button(tr('Predict before revealing','Prédire avant de révéler'),()=>{if(!plan)return;challenge.hidden=!challenge.hidden;output.hidden=!challenge.hidden;prediction.value='';feedback.textContent='';});toggle.id='experiment-challenge';
 const reveal=button(tr('Reveal model result','Afficher le résultat'),()=>{output.hidden=false;feedback.textContent=tr('Compare your prediction with the result.','Comparez votre prédiction au résultat.');});
 challenge.append(question,prediction,check,reveal,feedback);challenge.hidden=true;actions.append(toggle);
 const workspace=el('div');workspace.hidden=true;const motion=el('div');workspace.append(title,assumptions,board,motion,controls,output,actions,challenge);
 panel.append(heading,hint,toolbar,status,workspace);modes.append(explain,launch);host.append(modes,panel);
 sim=window.DeclicSimulation.mount({board,host:motion,getPlan:()=>plan,getValues:()=>values,language,prefix:'experiment-sim',update:(id,v)=>{values[id]=v;const slider=document.getElementById('experiment-var-'+id);if(slider){slider.value=v;slider.parentElement.querySelector('output').textContent=format(v)+' '+plan.variables.find(x=>x.id===id).unit}render()}});
 fetch('/static/falling-models.json').then(r=>r.json()).then(x=>{fallingModels=x;fillOptions()}).catch(()=>{});
 function fillOptions(){const old=select.value;select.replaceChildren();const p=el('option',tr('Choose a built-in experiment','Choisir une expérience intégrée'));p.value='';select.append(p);for(const [id,x] of Object.entries({...catalog(language()==='fr'),...(fallingModels?{falling_objects:fallingModels[language()]||fallingModels.en}:{})})){const o=el('option',x.title);o.value=id;select.append(o);}select.value=old;}
 function load(id){if(!id)return;if(controller)controller.abort();revision++;customBtn.disabled=false;model=id;const p=id==='falling_objects'?fallingModels?.[language()]||fallingModels?.en:catalog(language()==='fr')[id];if(!p)return;setPlan(p,false);status.textContent=tr('Built-in calculation · works locally without AI requests','Calcul intégré · fonctionne localement sans requêtes IA');}
 select.onchange=()=>load(select.value);fillOptions();showMode('explain');
 function setPlan(p,isCustom){sim.pause();plan=p;custom=isCustom;if(isCustom)model='';values=defaults(plan);workspace.hidden=false;title.textContent=p.title;assumptions.textContent=p.assumptions;board.setAttribute('aria-label',p.title);question.textContent=tr('Predict: ','Prédire : ')+p.outputs[0].label+' ('+p.outputs[0].unit+')';challenge.hidden=true;output.hidden=false;feedback.textContent='';buildControls();render();sim.sync();}
 function buildControls(){controls.replaceChildren();for(const x of plan.variables){const group=el('div');const label=el('label',x.label);const id='experiment-var-'+x.id;label.htmlFor=id;const read=el('output',format(values[x.id])+' '+x.unit);read.htmlFor=id;const row=el('div');row.className='experiment-variable-label';row.append(label,read);const slider=el('input');slider.type='range';slider.id=id;slider.min=x.min;slider.max=x.max;slider.step=x.step;slider.value=values[x.id];slider.oninput=()=>{sim.edit(x.id,Number(slider.value));read.textContent=format(values[x.id])+' '+x.unit;if(!challenge.hidden){output.hidden=true;feedback.textContent='';}render();};group.append(row,slider);controls.append(group);}}
 function draw(kind,attrs,txt){const n=document.createElementNS(ns,kind);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(txt!==undefined)n.textContent=txt;board.append(n);return n;}
 function render(){board.replaceChildren();output.replaceChildren();if(!plan)return;try{for(const [i,o] of plan.objects.entries()){
  if(o.visible!==undefined&&evaluate(o.visible,values)<=0)continue;
  const color=palette[o.color]||palette.ink;const get=k=>evaluate(o[k],values);const coord=(k,max)=>Math.max(0,Math.min(max,get(k)));
  if(o.kind==='line')draw('line',{x1:coord('x1',600),y1:coord('y1',330),x2:coord('x2',600),y2:coord('y2',330),stroke:color,'stroke-width':4,'stroke-linecap':'round'});
  if(o.kind==='circle')sim.mark(draw('circle',{cx:coord('x',600),cy:coord('y',330),r:Math.max(0,Math.min(120,get('r'))),stroke:color,'stroke-width':2,fill:color,'fill-opacity':.65}),o,i);
  if(o.kind==='rect')sim.mark(draw('rect',{x:coord('x',600),y:coord('y',330),width:Math.max(0,Math.min(600,get('w'))),height:Math.max(0,Math.min(330,get('h'))),rx:2,fill:color,'fill-opacity':.7}),o,i);
  if(o.kind==='text')draw('text',{x:coord('x',600),y:coord('y',330),fill:color,'font-size':16,'text-anchor':'middle'},o.text);
 }for(const x of results(plan,values)){const item=el('div');item.append(el('small',x.label),el('strong',format(x.value)+' '+x.unit));try{const base=evaluate(x.expr,defaults(plan)),delta=x.value-base;const note=el('small',tr('Initial: ','Initial : ')+format(base)+' '+x.unit+' · Δ '+(delta>0?'+':'')+format(delta)+' '+x.unit);note.className='experiment-baseline';item.append(note);}catch{}output.append(item);}
 if(model==='truss'){const b=values.braces;const item=el('div');item.append(el('small',tr('Internal condition','Condition interne')),el('strong',b===0?tr('Unstable','Instable'):b===1?tr('Isostatic','Isostatique'):tr('Hyperstatic','Hyperstatique')));output.append(item);}
 }catch(e){board.replaceChildren();output.replaceChildren(el('p',tr('Model undefined for these values. Change the sliders.','Modèle non défini pour ces valeurs. Modifiez les curseurs.')));draw('text',{x:300,y:165,fill:palette.red,'text-anchor':'middle'},tr('Undefined model','Modèle non défini'));}}
 return {pause:()=>sim.pause(),setLesson(q,lesson,{preserve=false}={}){if(controller)controller.abort();revision++;customBtn.disabled=false;if(preserve&&plan){showMode('explain');return;}context={question:q,lesson:(lesson.steps||[]).map(x=>x.title+': '+x.narration).join('\n').slice(0,2400)};plan=null;values={};model='';workspace.hidden=true;status.textContent='';fillOptions();select.value='';showMode('explain');},clear(){if(controller)controller.abort();revision++;customBtn.disabled=false;context=null;plan=null;model='';workspace.hidden=true;status.textContent='';select.value='';showMode('explain');}};
}
const api={evaluate,catalog,defaults,results,suggest,mount};
if(typeof module==='object'&&module.exports)module.exports=api;else root.DeclicExperiments=api;
})(globalThis);
