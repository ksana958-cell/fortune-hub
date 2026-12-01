/* Destiny AI v1: deterministic, dependency-free contextual Bradley–Terry model. */
(function(root){'use strict';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)), sigmoid=x=>1/(1+Math.exp(-clamp(x,-30,30))), dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const keys=['Желание','Настроение','Жанры и оценки','Время','Цель','Готовность'];
const initial=[.75,.65,.45,.5,.4,.35];
const defaults={mood:'any',session:'any',length:'any',goal:'any',pool:'queue',genre:'',genreStrict:false,limit:0,strength:65,surprise:10,learning:true,context:'initial'};
const create=()=>({version:1,settings:{...defaults},events:[],excluded:{},estimates:{},sessions:{},presets:[]});
function profile(p){return p&&p.version===1?{...create(),...p,settings:{...defaults,...p.settings}}:create()}
const norm=v=>String(v||'').trim().toLowerCase();
const tags=x=>[...new Set((x.genres||[]).map(norm).filter(Boolean))].slice(0,30);
const moods={story:/сюжет|драм|приключ|rpg|story|adventure|drama|mystery|детектив/,action:/экшен|боевик|action|shooter|шутер|fight|боевые|спорт/,relax:/повседнев|комед|cozy|casual|slice of life|comedy|simulation|симулятор|relax/,dark:/хоррор|ужас|триллер|horror|dark|thriller|психолог|psychological|мистик/,emotion:/драм|роман|drama|romance|романтика|мелодрам/};
function features(x,s,prior,estimate){const g=tags(x), known=g.length>0, m=s.mood==='new'?(x.started?-0.7:.6):moods[s.mood]&&known?(g.some(t=>moods[s.mood].test(t))?1:-.35):0;let time=0, reasons=[];
 const total=Number(estimate)||Number(x.minutes)||0, unit=Number(x.unit)||0;
 if(s.session!=='any'&&unit>0)time+=unit<=Number(s.session)?.5:-.8;
 if(s.length!=='any'&&total>0){const b=x.cat==='games'?[1500,4200]:x.cat==='anime'?[13*24,52*24]:[8*45,25*45];const k=total<=b[0]?'short':total<=b[1]?'medium':'long';time+=k===s.length?.5:-.6;}
 if(s.genre&&known)time+=0; // genre preference is an independent feature below
 const genre=clamp((prior||0)+(s.genre&&known?(g.includes(norm(s.genre))?.65:-.35):0),-1,1);
 let goal=0;if(s.goal==='completion'&&x.cat==='games'&&x.total>0)goal=.35+.55*clamp(x.earned/x.total,0,1);if(s.goal==='relax'&&unit>0&&unit<=45)goal=.5;if(s.goal==='story'&&known&&g.some(t=>moods.story.test(t)))goal=.65;
 return [clamp((Number(x.desire||3)-3)/2,-1,1),m,genre,clamp(time,-1,1),goal,clamp((Number(x.ready||3)-3)/2+(x.favorite?.2:0),-1,1)];}
function priors(all){const sums=new Map();for(const x of all){if(!Number.isFinite(x.rating))continue;for(const g of tags(x)){const a=sums.get(g)||[0,0];a[0]+=clamp(x.rating,-1,1);a[1]++;sums.set(g,a)}}return x=>{const g=tags(x).map(k=>sums.get(k)).filter(Boolean);return g.length?g.reduce((s,[v,n])=>s+v/(n+5),0)/g.length:0}}
function fit(p,all){const w=initial.slice(), item=new Map(), genre=new Map(), current=new Map(), counts=new Map(), byId=new Map(all.map(x=>[x.id,x]));let n=0,loss=0,correct=0,decisive=0;
 const get=(map,id)=>map.get(id)||0, tagScore=id=>{const g=tags(byId.get(id)||{});return g.length?g.reduce((s,k)=>s+get(genre,k),0)/g.length:0}, adjust=(map,k,d)=>map.set(k,clamp(get(map,k)+d,-3,3));
 const updateTags=(id,d)=>{const g=tags(byId.get(id)||{});for(const k of g)adjust(genre,k,d/Math.sqrt(g.length||1))};
 for(const e of p.events){if(!e||!e.a||!Array.isArray(e.v)||e.v.length!==6)continue;const a=e.a,b=e.b,active=e.scope==='current'&&e.context===p.settings.context, long=e.scope==='long';let logit=(get(item,a)+tagScore(a))-(b?get(item,b)+tagScore(b):0)+dot(w,e.v)+(active?get(current,a)-(b?get(current,b):0):0);const prob=sigmoid(logit),err=e.y-prob; n++;loss+=(prob-e.y)**2;if(e.kind==='pair'&&e.y!==.5){decisive++;correct+=Number((prob>=.5)===(e.y===1));}const lr=.32/Math.sqrt(1+n/180);
  if(long){adjust(item,a,lr*err);updateTags(a,lr*.35*err);if(b){adjust(item,b,-lr*err);updateTags(b,-lr*.35*err)}}
  else if(active){adjust(current,a,lr*err);if(b)adjust(current,b,-lr*err)}
  // Learn the strength of observable features from contextual reactions and comparisons.
  for(let i=0;i<6;i++){if(e.reason==='later'||e.reason==='reject'||(e.reason==='length'&&i!==3)||(e.reason==='genre'&&i!==2))continue;w[i]=clamp(w[i]+lr*.55*(err*e.v[i]-.035*(w[i]-initial[i])),0,2.5)}
  counts.set(a,get(counts,a)+1);if(b)counts.set(b,get(counts,b)+1);
 }
 return {w,item,genre,current,counts,n,decisive,accuracy:decisive?correct/decisive:null,brier:n?loss/n:null,tagScore};}
function score(all,p,candidates=all){const prior=priors(all),model=fit(p,all),s=p.settings;return {model,rows:candidates.map(x=>{const v=features(x,s,prior(x),p.estimates[x.id]),f=v.map((a,i)=>a*model.w[i]),long=(model.item.get(x.id)||0)+model.tagScore(x.id),current=model.current.get(x.id)||0;return {x,v,score:clamp(f.reduce((a,b)=>a+b,0)+long+current,-15,15),parts:[...f,long,current]}})}}
function probabilities(rows,strength=65,surprise=10){if(!rows.length)return [];if(strength<=0)return rows.map(()=>1/rows.length);const t=1.8-1.6*clamp(strength,0,100)/100,mix=clamp(surprise,0,100)/100,max=Math.max(...rows.map(r=>r.score)),w=rows.map(r=>Math.exp((r.score-max)/t)),sum=w.reduce((a,b)=>a+b,0);return w.map(a=>(1-mix)*a/sum+mix/rows.length)}
function rounded(p){if(!p.length)return [];const a=p.map(x=>Math.floor(x*10000)),n=10000-a.reduce((s,x)=>s+x,0),order=p.map((x,i)=>[i,x*10000-a[i]]).sort((a,b)=>b[1]-a[1]);for(let i=0;i<n;i++)a[order[i%order.length][0]]++;return a.map(x=>x/100)}
function draw(p,rand){if(!p.length)return -1;let u=rand();for(let i=0;i<p.length;i++){u-=p[i];if(u<0)return i}return p.length-1}
function triple(rows,p,rand){const a=rows.map((r,i)=>({r,p:p[i]})),out=[];while(a.length&&out.length<3){const sum=a.reduce((s,x)=>s+x.p,0),i=draw(a.map(x=>sum?x.p/sum:1/a.length),rand);out.push(a.splice(i,1)[0].r)}return out}
function pair(rows,model,events,skip=new Set()){if(rows.length<2)return null;const counts=model.counts, recent=new Map();for(const e of events.slice(-100))if(e.b){const k=[e.a,e.b].sort().join('|');recent.set(k,(recent.get(k)||0)+1)}const selected=[...rows].sort((a,b)=>(counts.get(a.x.id)||0)-(counts.get(b.x.id)||0)).slice(0,45);for(const r of [...rows].sort((a,b)=>b.score-a.score).slice(0,12))if(!selected.includes(r))selected.push(r);let best=null,bestV=-Infinity;for(let i=0;i<selected.length;i++)for(let j=i+1;j<selected.length;j++){const a=selected[i],b=selected[j],k=[a.x.id,b.x.id].sort().join('|');if(skip.has(k))continue;const n=(counts.get(a.x.id)||0)+(counts.get(b.x.id)||0),q=sigmoid(a.score-b.score),info=4*q*(1-q),v=info*(1+1/Math.sqrt(1+n))-.45*(recent.get(k)||0);if(v>bestV){bestV=v;best=[a,b]}}return best}
root.FHDestiny={create,profile,features,fit,score,probabilities,rounded,draw,triple,pair,keys,initial,defaults,norm};if(typeof module!=='undefined')module.exports=root.FHDestiny;
})(typeof window!=='undefined'?window:globalThis);
