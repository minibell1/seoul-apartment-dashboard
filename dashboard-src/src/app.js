(function(){
"use strict";
// ---------- 원본 문서 보존 (대시보드 저장용) ----------
var PRISTINE = "<!DOCTYPE html>\n" + document.documentElement.outerHTML;
var EMBED = JSON.parse(document.getElementById("dashboard-data").textContent);
var RATES = null; try{RATES=JSON.parse(document.getElementById("rates-data").textContent);}catch(e){}
if(RATES&&!(RATES.series&&Object.keys(RATES.series).length)) RATES=null;
var LS_DATA = "seoulAptDash.data.v1", LS_UI = "seoulAptDash.ui.v1";
var MAXSEL = 10;
// 상승=빨강/하락=파랑과 겹치지 않도록 빨강·주황 계열을 뺀 선 색
var COLORS = ["#1F4FD1","#0F9D8A","#8E4EC6","#D19A00","#0B8BB5","#1D2B5E","#6B7A2A","#B0469B","#5A6372","#2B9A66"];
var GROUPS = [["bench","비교 기준"],["seoul","서울 25개 구"],["capital","수도권 주요 지역"],["local","지방 비교 지역"]];
var GROUPNAME = {bench:"비교 기준",seoul:"서울",capital:"수도권",local:"지방"};
var METRICS = {
  wk:{t:"주간 상승률",u:"%",d:"공식 전기대비증감률"},
  cum:{t:"선택기간 누적 상승률",u:"%",d:"각 시점 지수 ÷ 시작 관측일 지수 − 1"},
  w4:{t:"4주 상승률",u:"%",d:"지수 ÷ 실제 날짜 기준 28일 전 지수 − 1"},
  w13:{t:"13주 상승률",u:"%",d:"지수 ÷ 실제 날짜 기준 91일 전 지수 − 1"},
  w52:{t:"52주 상승률",u:"%",d:"지수 ÷ 실제 날짜 기준 364일 전 지수 − 1"},
  reb:{t:"시작일=100 지수",u:"",d:"각 시점 지수 ÷ 시작 관측일 지수 × 100"}
};
var PERIODS = {"1m":"최근 1개월","3m":"최근 3개월","6m":"최근 6개월","1y":"최근 1년","3y":"최근 3년","5y":"최근 5년","ytd":"연초 이후","all":"전체 기간"};

// ---------- 데이터 ----------
var D, N, DAY, DAYIDX, R, RK, ORDER, SOURCE = "embed", STORE_NOTE = "", POSTGAP = {}, PMCACHE = null;
function dayNum(s){var p=s.split("-");return Math.round(Date.UTC(+p[0],+p[1]-1,+p[2])/864e5);}
function fromDay(n){var d=new Date(n*864e5);return d.toISOString().slice(0,10);}
function decode(data){
  var dates=data.dates, n=dates.length, regs=[];
  data.regions.forEach(function(r){
    var idx=new Float64Array(n).fill(NaN), pr=new Float64Array(n).fill(NaN);
    var a=r.i.split(","), b=r.p.split(","), last=0;
    for(var j=0;j<a.length;j++){
      if(a[j]!==""){last+=parseInt(a[j],10);idx[r.f+j]=last/1e4;}
      if(b[j]!==""&&b[j]!==undefined){pr[r.f+j]=parseInt(b[j],10)/100;}
    }
    regs.push({k:r.k,n:r.n,g:r.g,path:r.path,note:r.note||"",added:!!r.added,price:r.price,pm:r.pm,idx:idx,pr:pr,first:r.f});
  });
  return regs;
}
function load(data, source){
  D=data; SOURCE=source; N=D.dates.length;
  DAY=D.dates.map(dayNum); DAYIDX=new Map(); DAY.forEach(function(d,i){DAYIDX.set(d,i);});
  R=decode(D); RK={}; R.forEach(function(r){RK[r.k]=r;});
  // 정렬: 그룹 순서 → (비교 기준은 고정 순서) → 최신 평균매매가격 높은 순
  ORDER=[];
  GROUPS.forEach(function(g){
    var rs=R.filter(function(r){return r.g===g[0];});
    if(g[0]!=="bench") rs.sort(function(a,b){return (b.price==null?-1:b.price)-(a.price==null?-1:a.price);});
    rs.forEach(function(r){ORDER.push(r);});
  });
  ORDER.forEach(function(r,i){r.ord=i;});
  PMCACHE=null; POSTGAP={}; for(var g=1;g<N;g++) if(DAY[g]-DAY[g-1]!==7){var ms=[]; for(var dn=DAY[g-1]+7;dn<DAY[g];dn+=7) ms.push(fromDay(dn)); POSTGAP[g]=ms;}
}
function gapNoteAt(i){var ms=POSTGAP[i]; return ms?("† 직전 주("+ms.join(", ")+") 미공표 → 공식 주간 상승률이 "+D.dates[i-1]+" 대비 "+(ms.length+1)+"주간 변화"):"";}

// ---------- 계산 ----------
function valid(v){return v!=null&&v===v;} // null·undefined·NaN 제외 (null===null 이라 예전에는 0.00으로 표시됨)
function obsOnOrBefore(day){ // 가장 가까운 이전(같은 날 포함) 관측 인덱스
  var lo=0,hi=N-1,ans=-1; while(lo<=hi){var m=(lo+hi)>>1; if(DAY[m]<=day){ans=m;lo=m+1;}else hi=m-1;} return ans;}
function obsOnOrAfter(day){var lo=0,hi=N-1,ans=-1; while(lo<=hi){var m=(lo+hi)>>1; if(DAY[m]>=day){ans=m;hi=m-1;}else lo=m+1;} return ans;}
function lagIdx(i,days){var j=DAYIDX.get(DAY[i]-days); return j===undefined?-1:j;}
function chg(r,i,days){var j=lagIdx(i,days); if(j<0) return NaN; var a=r.idx[i],b=r.idx[j]; return (valid(a)&&valid(b))?(a/b-1)*100:NaN;}
function ytdBase(i){ // 전년도 마지막 관측
  var y=+D.dates[i].slice(0,4); return obsOnOrBefore(dayNum(y-1+"-12-31"));}
function metricAt(r,m,i,s){
  if(m==="wk") return r.pr[i];
  if(m==="w4") return chg(r,i,28);
  if(m==="w13") return chg(r,i,91);
  if(m==="w52") return chg(r,i,364);
  var a=r.idx[i], b=s>=0?r.idx[s]:NaN;
  if(!valid(a)||!valid(b)) return NaN;
  return m==="cum"?(a/b-1)*100:(a/b*100);
}
// 누적·시작=100 지표에서 시작 관측일에 자료가 없는 지역(동탄구·검단구 등): 기간 안 첫 관측을 기준으로 따로 계산(점선, 별도 표시)
function baseFor(r,m,s,e){ if((m!=="cum"&&m!=="reb")||valid(r.idx[s])) return {b:s,alt:false,none:false};
  for(var q=s+1;q<=e;q++) if(valid(r.idx[q])) return {b:q,alt:true,none:false}; return {b:s,alt:false,none:true}; }
function cumBetween(r,s,e){var a=r.idx[e],b=s>=0?r.idx[s]:NaN; return (valid(a)&&valid(b))?(a/b-1)*100:NaN;}
function sgn(v){return v>0?1:(v<0?-1:0);}
function streakAt(r,e){
  var v=r.pr[e]; if(!valid(v)) return null;
  var dir=sgn(v), cnt=1, j=e, exact=false, reason="", gm="";
  while(true){
    if(j-1<0){reason="관측 시작점"; break;}
    if(DAY[j]-DAY[j-1]!==7){gm=POSTGAP[j].join(", "); reason="한국부동산원이 "+gm+" 주를 공표하지 않아(명절 연휴 주간) 그 이전 주와 이어지는지 확인할 수 없음"; break;}
    var p=r.pr[j-1];
    if(!valid(p)){reason=(j-1<=r.first)?"관측 시작점":"결측"; break;}
    if(sgn(p)!==dir){exact=true; break;}
    cnt++; j--;
  }
  return {dir:dir,n:cnt,start:j,end:e,exact:exact,reason:reason,gap:gm};
}
function streakText(st,short){
  if(!st) return short?"–":"판정 불가";
  var w=st.dir>0?"상승":(st.dir<0?"하락":"보합");
  if(short) return (st.dir>0?"↑":(st.dir<0?"↓":"＝"))+(st.exact?"":"≥")+st.n+"주";
  return (st.exact?"":"최소 ")+st.n+"주 연속 "+w;
}
function streakWhy(st){if(!st||st.exact) return ""; return st.gap?(st.gap+" 주 미공표(명절 연휴)로 그 이전은 확인 불가"):"관측 시작 이전 자료 없음";}
function stCls(st){return st?(st.dir>0?"up":(st.dir<0?"down":"flat")):"na";}
function fEok(v){return v==null?"":(v/1e5).toFixed(1)+"억";}
function peakInfo(r,e){var mx=-Infinity,mi=-1; for(var i=0;i<=e;i++){var v=r.idx[i]; if(valid(v)&&v>=mx){mx=v;mi=i;}} return mi<0?null:{v:mx,i:mi};}

// ---------- 상태 ----------
var S={rate:true,rband:true,rid:"base",rlag:0,m:"cum",p:"1y",cs:null,ce:null,sel:["SEOUL","CAP","KR","S_강남구","S_성동구","C_성남시_분당구"],focus:"SEOUL",pin:-1,hover:-1,ts:"seoul",tk:"price",td:-1,hs:"seoul",hcell:null};
function saveUI(){try{localStorage.setItem(LS_UI,JSON.stringify({rate:S.rate,rband:S.rband,rid:S.rid,rlag:S.rlag,m:S.m,p:S.p,cs:S.cs,ce:S.ce,sel:S.sel,focus:S.focus,ts:S.ts,hs:S.hs}));}catch(e){}
  try{var h="m="+S.m+"&p="+S.p+"&r="+S.sel.join(",")+(S.p==="custom"?"&s="+S.cs+"&e="+S.ce:""); history.replaceState(null,"","#"+encodeURI(h));}catch(e){}}
function restoreUI(){
  var o=null; try{o=JSON.parse(localStorage.getItem(LS_UI)||"null");}catch(e){}
  var had=!!o;
  if(o){for(var k in o) if(o[k]!==undefined&&k in S) S[k]=o[k];}
  if(location.hash.length>1){try{var q={}; decodeURI(location.hash.slice(1)).split("&").forEach(function(kv){var p=kv.split("=");q[p[0]]=p[1];});
    if(q.m&&METRICS[q.m]) S.m=q.m; if(q.p) S.p=q.p; if(q.r) S.sel=q.r.split(",").filter(Boolean); if(q.s) S.cs=q.s; if(q.e) S.ce=q.e;}catch(e){}}
  S.sel=S.sel.filter(function(k){return RK[k];}).slice(0,MAXSEL); if(!S.sel.length) S.sel=["SEOUL"];
  if(!RK[S.focus]) S.focus=S.sel[0];
  if(!(S.p in PERIODS)&&S.p!=="custom") S.p="1y";
  if(S.rid&&!(RATES&&RATES.series[S.rid])) S.rid="base";
  if(!(typeof S.rlag==="number"&&S.rlag===S.rlag&&S.rlag>=-12&&S.rlag<=12&&S.rlag%1===0)) S.rlag=0;
  S.rate=S.rate!==false; S.rband=S.rband!==false;
  if(!had && (window.innerWidth||900)<760) S.rate=false;
}

function range(){ // [시작 관측 인덱스, 종료 관측 인덱스]
  var e, s;
  if(S.p==="custom"&&S.ce){e=obsOnOrBefore(dayNum(S.ce)); if(e<0) e=N-1;} else if(S.p==="custom"){e=N-1;} else e=N-1;
  var ed=D.dates[e], y=+ed.slice(0,4), mo=+ed.slice(5,7), dd=+ed.slice(8,10);
  function minusMonths(k){var d=new Date(Date.UTC(y,mo-1-k,1)); var last=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate(); d.setUTCDate(Math.min(dd,last)); return Math.round(d.getTime()/864e5);}
  switch(S.p){
    case "1m": s=obsOnOrBefore(minusMonths(1)); break;
    case "3m": s=obsOnOrBefore(minusMonths(3)); break;
    case "6m": s=obsOnOrBefore(minusMonths(6)); break;
    case "1y": s=obsOnOrBefore(minusMonths(12)); break;
    case "3y": s=obsOnOrBefore(minusMonths(36)); break;
    case "5y": s=obsOnOrBefore(minusMonths(60)); break;
    case "ytd": s=ytdBase(e); break;
    case "all": s=0; break;
    case "custom": s=S.cs?obsOnOrBefore(dayNum(S.cs)):0; break;
  }
  if(s<0) s=0; if(s>e) s=e;
  return [s,e];
}

// ---------- 포맷 ----------
function fp(v,dec){if(!valid(v)) return "–"; dec=dec==null?2:dec; var t=v.toFixed(dec); if(+t===0) t=(0).toFixed(dec); return (+t>0?"+":"")+t+"%";}
function fv(v,m){return m==="reb"?(valid(v)?v.toFixed(2):"–"):fp(v);}
function cls(v){return !valid(v)?"na":(+v.toFixed(2)>0?"up":(+v.toFixed(2)<0?"down":"flat"));}
function fprice(v){return v==null?"–":Math.round(v).toLocaleString("ko-KR");}
function md(s){return s.slice(2).replace(/-/g,".");}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c];});}
function monthLabel(pm){return pm?(pm.slice(0,4)+"년 "+(+pm.slice(4))+"월"):"–";}
function colorOf(k){var i=S.sel.indexOf(k); return i<0?"#9AA0AA":COLORS[S.slotColors[k]%COLORS.length];}
function assignColors(){ // 선택 순서와 무관하게 색 유지
  S.slotColors=S.slotColors||{}; var used={};
  Object.keys(S.slotColors).forEach(function(k){if(S.sel.indexOf(k)<0) delete S.slotColors[k]; else used[S.slotColors[k]]=1;});
  S.sel.forEach(function(k){if(S.slotColors[k]==null){for(var c=0;c<COLORS.length;c++) if(!used[c]){S.slotColors[k]=c;used[c]=1;break;}}});
}

// ---------- 렌더: 헤더/상단 ----------
var $=function(id){return document.getElementById(id);};
function renderStamps(){
  var w=D.weekly, m=D.monthly;
  $("stamps").innerHTML=
    '<span class="stamp">주간 통계 기준일 <b>'+w.last+'</b></span>'+
    '<span class="stamp">발표일 <b>'+(w.scheduled_release||"–")+'</b> (공표일정상 목요일)</span>'+
    '<span class="stamp">월간 평균가격 기준월 <b>'+m.month_label+'</b></span>'+
    '<span class="stamp">자료 수집 <b>'+(D.fetched_at||"").replace("T"," ").slice(0,16)+'</b> KST</span>'+
    '<span class="mstamp">기준일 <b>'+w.last+'</b> · 발표 '+(w.scheduled_release||"–").slice(5)+' · 평균가 '+m.month.slice(0,4)+'.'+m.month.slice(4)+' · 수집 '+(D.fetched_at||"").slice(5,10)+'</span>';
  var b=$("banner");
  if(SOURCE==="local"){b.className="banner on"; b.innerHTML="이 브라우저에 저장된 <b>직접 불러온 자료</b>(주간 기준일 "+w.last+", 평균가격 "+m.month_label+")를 표시하고 있습니다. <button class='btn' id='bRevert2'>파일에 내장된 자료로 되돌리기</button>"; $("bRevert2").onclick=revert;}
  else if(STORE_NOTE){b.className="banner on"; b.textContent=STORE_NOTE;}
  else {b.className="banner"; b.innerHTML="";}
}
function renderKPIs(){
  var rg=range(), s=rg[0], e=rg[1], se=RK.SEOUL, cap=RK.CAP;
  var up=0,dn=0,fl=0,na=0, best=null, worst=null;
  R.forEach(function(r){var v=r.pr[e]; if(!valid(v)){na++;return;} if(v>0)up++; else if(v<0)dn++; else fl++;
    if(r.g!=="bench"){if(!best||v>best.pr[e])best=r; if(!worst||v<worst.pr[e])worst=r;}});
  var st=streakAt(se,e);
  var k=[
    {l:"서울 주간 상승률 ("+md(D.dates[e])+")",v:fp(se.pr[e])+(POSTGAP[e]?"†":""),c:cls(se.pr[e]),d:streakText(st)+(st&&!st.exact?" · "+streakWhy(st):""),t:st&&!st.exact?st.reason:""},
    {l:"서울 "+(S.p==="custom"?"선택기간":PERIODS[S.p])+" 누적",v:fp(cumBetween(se,s,e)),c:cls(cumBetween(se,s,e)),d:D.dates[s]+" → "+D.dates[e]},
    {l:"수도권 주간 / 52주",v:fp(cap.pr[e]),c:cls(cap.pr[e]),d:"52주 "+fp(chg(cap,e,364))},
    {l:"이번 주 상승·보합·하락 지역 (전체 "+R.length+"개)",v:'<span class="up">'+up+'</span> <span class="na" style="font-weight:500">·</span> <span class="flat">'+fl+'</span> <span class="na" style="font-weight:500">·</span> <span class="down">'+dn+'</span>',c:"",d:best?("최고 "+best.n+" "+fp(best.pr[e])+" · 최저 "+worst.n+" "+fp(worst.pr[e])):""}
  ];
  $("kpis").innerHTML=k.map(function(x){return '<div class="card kpi"><div class="kpi-l">'+esc(x.l)+'</div><div class="kpi-v '+x.c+'">'+x.v+'</div><div class="kpi-d" title="'+esc(x.t||x.d)+'">'+esc(x.d)+'</div></div>';}).join("");
}
function renderControls(){
  [].forEach.call($("metricBig").children,function(b){b.classList.toggle("on",b.dataset.m===S.m);});
  [].forEach.call($("metricSeg").children,function(b){b.classList.toggle("on",b.dataset.m===S.m);});
  [].forEach.call($("periodSeg").children,function(b){b.classList.toggle("on",b.dataset.p===S.p);});
  var rg=range(); $("dStart").value=D.dates[rg[0]]; $("dEnd").value=D.dates[rg[1]];
  $("dStart").min=$("dEnd").min=D.dates[0]; $("dStart").max=$("dEnd").max=D.dates[N-1];
  var weeks=Math.round((DAY[rg[1]]-DAY[rg[0]])/7);
  var lab=S.p==="custom"?"직접 입력":PERIODS[S.p];
  var sec=["w4","w13","w52","reb"].indexOf(S.m)>=0; $("optToggle").textContent=(sec?METRICS[S.m].t.replace(" 상승률","").replace("시작일=100 지수","시작=100"):"4·13·52주 · 날짜")+(S.opt?" ▴":" ▾"); $("optToggle").classList.toggle("on",sec);
  $("controls").classList.toggle("open",!!S.opt);
  $("dateMsg").textContent=S.dmsg||""; $("dateMsg").style.display=S.dmsg?"":"none";
  $("actual").innerHTML="실제 관측: <b>"+D.dates[rg[0]]+"</b> ~ <b>"+D.dates[rg[1]]+"</b> · "+(rg[1]-rg[0]+1)+"개 관측일("+weeks+"주 간격) · "+lab+(S.p==="ytd"?" (기준: 전년도 마지막 관측일)":"");
}

// ---------- 차트 ----------
var CH={w:0,h:0,ml:54,mr:12,mt:10,mb:26,s:0,e:0,y0:0,y1:1};
function niceTicks(a,b,n){var span=b-a; if(span<=0){span=Math.abs(a)||1;a-=span/2;b+=span/2;} var step=Math.pow(10,Math.floor(Math.log10(span/n))); var err=span/n/step; if(err>=7.5)step*=10; else if(err>=3.5)step*=5; else if(err>=1.5)step*=2;
  var t=[]; for(var v=Math.ceil(a/step)*step; v<=b+step*1e-9; v+=step) t.push(+v.toFixed(10)); return {t:t,step:step};}
function renderChart(){
  var el=$("chart"); var W=el.clientWidth||800, H=el.clientHeight||380; CH.w=W; CH.h=H;
  var mob=W<560; CH.ml=mob?44:54; CH.mr=mob?8:(S.sel.length<=8?96:12);
  var rg=range(), s=rg[0], e=rg[1]; CH.s=s; CH.e=e;
  var m=S.m, sers=[], lo=Infinity, hi=-Infinity;
  S.sel.forEach(function(k){var r=RK[k], bf=baseFor(r,m,s,e); var vals=new Float64Array(e-s+1); for(var i=s;i<=e;i++){var v=metricAt(r,m,i,bf.b); vals[i-s]=v; if(valid(v)){if(v<lo)lo=v; if(v>hi)hi=v;}} sers.push({r:r,v:vals,bf:bf});});
  if(lo===Infinity){lo=m==="reb"?99:-1;hi=m==="reb"?101:1;}
  if(m!=="reb"){lo=Math.min(lo,0);hi=Math.max(hi,0);} else {lo=Math.min(lo,100);hi=Math.max(hi,100);}
  var pad=(hi-lo)*0.06||0.5; lo-=pad; hi+=pad;
  var tk=niceTicks(lo,hi,mob?4:6); lo=Math.min(lo,tk.t[0]); hi=Math.max(hi,tk.t[tk.t.length-1]); CH.y0=lo; CH.y1=hi;
  var pw=W-CH.ml-CH.mr, ph=H-CH.mt-CH.mb;
  var X=function(i){return CH.ml+(e===s?pw/2:(DAY[i]-DAY[s])/(DAY[e]-DAY[s])*pw);};
  var Y=function(v){return CH.mt+(hi-v)/(hi-lo)*ph;};
  CH.X=X; CH.Y=Y;
  var h=[];
  h.push('<svg viewBox="0 0 '+W+' '+H+'" xmlns="http://www.w3.org/2000/svg" role="img">');
  h.push('<g class="grid">'); tk.t.forEach(function(v){h.push('<line x1="'+CH.ml+'" x2="'+(W-CH.mr)+'" y1="'+Y(v).toFixed(1)+'" y2="'+Y(v).toFixed(1)+'"/>');}); h.push('</g>');
  var base=m==="reb"?100:0; h.push('<line x1="'+CH.ml+'" x2="'+(W-CH.mr)+'" y1="'+Y(base).toFixed(1)+'" y2="'+Y(base).toFixed(1)+'" stroke="#B9BEC7" stroke-width="1"/>');
  h.push('<g class="axis">');
  tk.t.forEach(function(v){var dec=tk.step<0.1?2:(tk.step<1?1:0); h.push('<text x="'+(CH.ml-8)+'" y="'+(Y(v)+4).toFixed(1)+'" text-anchor="end">'+(m==="reb"?v.toFixed(dec):(v>0?"+":"")+v.toFixed(dec)+"%")+'</text>');});
  // x ticks
  var spanDays=DAY[e]-DAY[s], xt=[], maxT=mob?4:7;
  var cands=[]; var y0=+D.dates[s].slice(0,4), y1=+D.dates[e].slice(0,4);
  var stepM=spanDays>365*6?12*Math.ceil((y1-y0+1)/maxT):(spanDays>365*2?6:(spanDays>200?3:(spanDays>70?1:0)));
  if(stepM>0){for(var y=y0;y<=y1;y++) for(var mo=0;mo<12;mo+=Math.min(stepM,12)){ if(stepM>12&&((y-y0)%(stepM/12))) continue; var dn=Math.round(Date.UTC(y,mo,1)/864e5); if(dn>=DAY[s]&&dn<=DAY[e]) cands.push(dn);} }
  else {for(var d0=DAY[s]; d0<=DAY[e]; d0+=7) cands.push(d0);}
  while(cands.length>maxT){cands=cands.filter(function(_,i){return i%2===0;});}
  CH.xt=cands.slice();
  CH.Xd=function(dn){return CH.ml+(spanDays?(dn-DAY[s])/spanDays*pw:pw/2);};
  cands.forEach(function(dn){var x=CH.Xd(dn); var ds=fromDay(dn); var lab=stepM>=12?ds.slice(0,4):(stepM>0?(ds.slice(2,4)+"."+ds.slice(5,7)):ds.slice(5).replace("-","."));
    h.push('<line x1="'+x.toFixed(1)+'" x2="'+x.toFixed(1)+'" y1="'+(H-CH.mb)+'" y2="'+(H-CH.mb+4)+'" stroke="#C9CDD4"/><text x="'+x.toFixed(1)+'" y="'+(H-8)+'" text-anchor="middle">'+lab+'</text>');});
  h.push('</g>');
  h.push(bandSVG(CH.Xd, CH.mt, ph, DAY[s], DAY[e]));
  // 선
  var ends=[];
  sers.forEach(function(sr){var r=sr.r, d="", pen=false, foc=r.k===S.focus; var lastI=-1;
    for(var i=s;i<=e;i++){var v=sr.v[i-s]; var gap= i>s && DAY[i]-DAY[i-1]!==7; if(!valid(v)){pen=false;continue;} if(gap&&S.m==="wk") pen=false; d+=(pen?"L":"M")+X(i).toFixed(1)+" "+Y(v).toFixed(1); pen=true; lastI=i;}
    var w=foc?2.6:1.6; var single=(d.match(/M/g)||[]).length>=1&&d.indexOf("L")<0;
    h.push('<path d="'+d+'" fill="none" stroke="'+colorOf(r.k)+'" stroke-width="'+w+'" stroke-linejoin="round" stroke-linecap="round"'+(sr.bf.alt?' stroke-dasharray="5 4"':'')+' opacity="'+(foc||!S.focus?1:0.85)+'"/>');
    if(single&&lastI>=0) h.push('<circle cx="'+X(lastI).toFixed(1)+'" cy="'+Y(sr.v[lastI-s]).toFixed(1)+'" r="2.5" fill="'+colorOf(r.k)+'"/>');
    if(lastI>=0) ends.push({y:Y(sr.v[lastI-s]),t:short(r.n)+" "+fv(sr.v[lastI-s],m)+(sr.bf.alt?"*":""),c:colorOf(r.k),x:X(lastI)});
  });
  // † 누락 주 직후(공식 주간 상승률이 2주 이상 변화)
  for(var gi=s+1;gi<=e;gi++) if(POSTGAP[gi]){var gx=X(gi).toFixed(1); h.push('<g class="gapmk"><line x1="'+gx+'" x2="'+gx+'" y1="'+(CH.mt+12)+'" y2="'+(H-CH.mb)+'" stroke="#B9BEC7" stroke-dasharray="2 3"/><text x="'+gx+'" y="'+(CH.mt+9)+'" text-anchor="middle" font-size="12" font-weight="700" fill="#6B7280">†</text></g>');}
  if(CH.mr>40){ends.sort(function(a,b){return a.y-b.y;}); for(var i=1;i<ends.length;i++) if(ends[i].y-ends[i-1].y<13) ends[i].y=ends[i-1].y+13; var ov=ends.length?ends[ends.length-1].y-(H-CH.mb):0; if(ov>0) ends.forEach(function(x){x.y-=ov;});
    ends.forEach(function(x){h.push('<text x="'+(W-CH.mr+6)+'" y="'+(x.y+4).toFixed(1)+'" font-size="11" fill="'+x.c+'" font-weight="600">'+esc(x.t)+'</text>');});}
  h.push('<g id="xh"></g>');
  h.push('<rect id="hit" x="'+CH.ml+'" y="'+CH.mt+'" width="'+pw+'" height="'+ph+'" fill="transparent"/>');
  h.push('</svg>');
  el.innerHTML=h.join("");
  CH.sers=sers;
  $("chartTitle").textContent=METRICS[m].t;
  updateBandLeg();
  var notes=[]; for(var gj=s+1;gj<=e;gj++) if(POSTGAP[gj]) notes.push(D.dates[gj]+": "+gapNoteAt(gj).slice(2));
  var alts=sers.filter(function(x){return x.bf.alt;}); if(alts.length) notes.push("점선* = 선택 시작일("+D.dates[s]+")에 자료가 없어 기간 안 첫 관측일 기준: "+alts.map(function(x){return x.r.n+" "+D.dates[x.bf.b];}).join(", "));
  var nones=sers.filter(function(x){return x.bf.none;}); if(nones.length) notes.push("선택 기간에 자료 없음: "+nones.map(function(x){return x.r.n;}).join(", "));
  $("chartNote").innerHTML=notes.length?notes.map(function(t){return '<div>'+(t.indexOf("점선")===0||t.indexOf("선택 기간")===0?'':'<b>†</b> ')+esc(t)+'</div>';}).join(""):"";
  drawCross();
}
function short(n){return n.replace("서울 강북지역(14개구)","강북14구").replace("서울 강남지역(11개구)","강남11구").replace("성남시 ","").replace("용인시 ","").replace("안양시 ","").replace("수원시 ","").replace("고양시 ","").replace("화성시 동탄구","동탄구");}
function curIdx(){return S.hover>=0?S.hover:(S.pin>=0?S.pin:CH.e);}
function drawCross(){
  var g=document.getElementById("xh"); if(!g) return;
  var i=S.hover>=0?S.hover:S.pin; var h="";
  if(S.pin>=0&&S.pin>=CH.s&&S.pin<=CH.e){var xp=CH.X(S.pin).toFixed(1); h+='<line x1="'+xp+'" x2="'+xp+'" y1="'+CH.mt+'" y2="'+(CH.h-CH.mb)+'" stroke="#16181D" stroke-width="1"/>';}
  if(i>=0&&i>=CH.s&&i<=CH.e){var x=CH.X(i).toFixed(1); if(i!==S.pin) h+='<line x1="'+x+'" x2="'+x+'" y1="'+CH.mt+'" y2="'+(CH.h-CH.mb)+'" stroke="#8A909C" stroke-width="1" stroke-dasharray="3 3"/>';
    (CH.sers||[]).forEach(function(sr){var v=sr.v[i-CH.s]; if(valid(v)) h+='<circle cx="'+x+'" cy="'+CH.Y(v).toFixed(1)+'" r="3.2" fill="#fff" stroke="'+colorOf(sr.r.k)+'" stroke-width="2"/>';});}
  g.innerHTML=h; drawRateCross();
}
function idxFromX(clientX){var el=$("chart"), rc=el.getBoundingClientRect(); var x=(clientX-rc.left)*(CH.w/rc.width); var pw=CH.w-CH.ml-CH.mr; var t=(x-CH.ml)/pw; t=Math.max(0,Math.min(1,t)); var dn=DAY[CH.s]+t*(DAY[CH.e]-DAY[CH.s]);
  var a=obsOnOrBefore(dn), b=obsOnOrAfter(dn); if(a<CH.s)a=CH.s; if(b<0||b>CH.e)b=CH.e; return (dn-DAY[a]<=DAY[b]-dn)?a:b;}
function bindChart(){
  var down=null, dragged=false; ["chart","rateChart"].forEach(function(id){ var el=$(id); if(el) wire(el); });
  function wire(el){
  function upd(i){ if(i!==S.hover){S.hover=i; drawCross(); renderDetail(); renderStreak();} }
  el.addEventListener("pointermove",function(ev){ if(ev.pointerType!=="mouse"&&!down) return; if(down&&Math.abs(ev.clientX-down.x)>8) dragged=true; upd(idxFromX(ev.clientX)); });
  el.addEventListener("pointerleave",function(ev){ if(ev.pointerType!=="mouse") return; S.hover=-1; drawCross(); renderDetail(); renderStreak(); });
  el.addEventListener("pointerdown",function(ev){ down={x:ev.clientX}; dragged=false; if(ev.pointerType!=="mouse") upd(idxFromX(ev.clientX)); });
  el.addEventListener("pointerup",function(ev){ if(down&&ev.pointerType!=="mouse"){ if(dragged){S.pin=idxFromX(ev.clientX);} S.hover=-1; drawCross(); renderDetail(); renderStreak(); } down=null; });
  el.addEventListener("pointercancel",function(){ down=null; S.hover=-1; drawCross(); renderDetail(); renderStreak(); });
  // 클릭/탭: 날짜 고정(다시 누르면 해제). 터치 드래그 후에는 마지막 위치가 고정됨
  el.addEventListener("click",function(ev){ if(dragged){dragged=false; return;} var i=idxFromX(ev.clientX); S.pin=(S.pin===i?-1:i); if(S.hover>=0&&!window.matchMedia("(hover:hover)").matches) S.hover=-1; drawCross(); renderDetail(); renderStreak(); });
  }
}
function renderLegend(){
  var rg=range();
  $("legend").innerHTML=S.sel.map(function(k){var r=RK[k], bf=baseFor(r,S.m,rg[0],rg[1]); var badge=bf.alt?'<span class="nb" title="선택 시작일 '+D.dates[rg[0]]+'에 이 지역 자료가 없습니다. 점선은 '+D.dates[bf.b]+' 첫 관측 기준입니다.">시작일 자료 없음 · 점선='+md(D.dates[bf.b])+' 기준</span>':(bf.none?'<span class="nb">기간 내 자료 없음</span>':'');
    return '<span class="lg'+(k===S.focus?' focus':'')+'" data-k="'+k+'" title="'+esc(r.path)+'"><i style="background:'+colorOf(k)+'"></i>'+esc(r.n)+badge+'<button class="x" data-x="'+k+'" aria-label="'+esc(r.n)+' 제거">×</button></span>';}).join("");
}
function renderDetail(){
  var i=curIdx(), s=CH.s, e=CH.e, m=S.m, rows=[], wk=m==="wk";
  var mode=S.hover>=0?"커서 위치":(S.pin>=0?"고정한 날짜":"선택 종료일");
  var gapNote=POSTGAP[i]?' <span class="gapn" title="'+esc(gapNoteAt(i))+'">† '+POSTGAP[i].join(",").replace(/20(\d\d)-/g,"$1.").replace(/-/g,".")+' 미공표 → '+(POSTGAP[i].length+1)+'주간 변화</span>':"";
  var head='<div class="dhead"><b>'+D.dates[i]+'</b><span class="pin">'+mode+'</span><span class="dm">'+METRICS[m].t+'</span>'+gapNote+(S.pin>=0?'<button class="btn unpin" id="unpin">고정 해제</button>':'')+'</div>';
  var hc=wk?'<span style="text-align:right">공식 주간</span><span class="sm2"></span>':'<span style="text-align:right">'+(m==="reb"?"지수(100)":"선택 지표")+'</span><span style="text-align:right" class="sm2">공식 주간</span>';
  var rl=rateLine(i);
  var cols='<div class="drate">'+rl+'</div><div class="dcols">'+[0,1].map(function(){return '<div class="drow'+(wk?' wk':'')+'"><span></span><span>지역</span>'+hc+'<span class="ix" style="text-align:right">지수</span><span class="st"><span class="lw">연속(그날 기준)</span><span class="sw">연속</span></span></div>';}).join("")+'</div>';
  var dag=POSTGAP[i]?"†":"";
  for(var j=0;j<S.sel.length;j++){var k=S.sel[j]; if(!k) continue;
    var r=RK[k], bf=baseFor(r,m,s,e), v=metricAt(r,m,i,bf.b), st=streakAt(r,i);
    var main=wk?('<span class="dv '+cls(r.pr[i])+'">'+fp(r.pr[i])+(valid(r.pr[i])?dag:"")+'</span><span class="sm2"></span>')
      :('<span class="dv '+(m==="reb"?"":cls(v))+'"'+(bf.alt?' title="시작일 자료 없음: '+D.dates[bf.b]+' 첫 관측 기준"':'')+'>'+fv(v,m)+(bf.alt&&valid(v)?"*":"")+'</span><span class="sm sm2 '+cls(r.pr[i])+'">'+fp(r.pr[i])+(valid(r.pr[i])?dag:"")+'</span>');
    rows.push('<div class="drow'+(wk?' wk':'')+'"><i style="background:'+colorOf(k)+'"></i><span class="nm" title="'+esc(r.path)+'">'+esc(r.n)+'</span>'+main+'<span class="sm ix">'+(valid(r.idx[i])?r.idx[i].toFixed(2):"–")+'</span><span class="st '+stCls(st)+'" title="'+esc(streakText(st)+(st&&!st.exact?" — "+streakWhy(st):""))+'">'+streakText(st,true)+'</span></div>');}
  $("detail").innerHTML=head+cols+'<div class="dgrid">'+rows.join("")+'</div>';
  var u=$("unpin"); if(u) u.onclick=function(){S.pin=-1; drawCross(); renderDetail(); renderStreak();};
}
function renderStreak(){
  var r=RK[S.focus]||RK.SEOUL, rg=range(), i=curIdx(), st=streakAt(r,i);
  var src=S.hover>=0?"차트 커서 날짜":(S.pin>=0?"차트에서 고정한 날짜":"선택 종료일");
  var opts=ORDER.map(function(x){return '<option value="'+x.k+'"'+(x.k===r.k?" selected":"")+'>'+esc(x.n)+'</option>';}).join("");
  var c=st?(st.dir>0?"up":(st.dir<0?"down":"flat")):"na";
  var cum=cumBetween(r,rg[0],rg[1]);
  $("streak").innerHTML='<div class="cardhead"><h2>연속 상승·하락</h2><select id="focusSel" aria-label="지역">'+opts+'</select></div>'+
    '<div class="sbig '+c+'">'+esc(r.n)+' · '+streakText(st)+'</div>'+
    '<div class="skv"><span>기준일</span><span>'+D.dates[i]+'</span><span></span><span class="na" style="font-weight:400;font-size:11.5px">'+src+'</span>'+
    '<span>연속 구간</span><span>'+(st?D.dates[st.start]+' ~ '+D.dates[st.end]:'–')+'</span>'+
    '<span>기준일 공식 주간 상승률</span><span class="'+cls(r.pr[i])+'">'+fp(r.pr[i])+(POSTGAP[i]&&valid(r.pr[i])?"†":"")+'</span>'+
    '<span>선택기간 누적 상승률</span><span class="'+cls(cum)+'">'+fp(cum)+(!valid(cum)&&valid(r.idx[rg[1]])?' <span class="nb2">시작일 자료 없음</span>':'')+'</span>'+
    '<span class="na" style="grid-column:1/3;text-align:left;font-weight:400">선택기간 '+D.dates[rg[0]]+' ~ '+D.dates[rg[1]]+'</span></div>'+
    (st&&!st.exact?'<div class="whynote"><b>왜 ‘최소’인가요?</b> '+esc(st.reason)+'.</div>':'')+
    '<div class="snote">'+(POSTGAP[i]?esc(gapNoteAt(i))+'. ':'')+'판정: 공식 주간 상승률 부호(+상승 · −하락 · 0.00% 보합), 조회 시작일 이전 자료 포함.'+(r.note?'<br>'+esc(r.note):'')+'</div>';
  $("focusSel").onchange=function(){S.focus=this.value; saveUI(); renderAllLight();};
  fitSide();
}

// ---------- 금리 보조지표 (한국은행 ECOS) ----------
var RCOL = "#374151", RORDER = ["base","mortgage","ktb3","ktb5"], RC = null, BBCACHE = {}, STEPCACHE = {};
function mIdx(m){return +m.slice(0,4)*12+(+m.slice(5,7))-1;}
function mKey(i){return ("000"+Math.floor(i/12)).slice(-4)+"-"+("0"+(i%12+1)).slice(-2);}
function monthStartDay(i){return Math.round(Date.UTC(Math.floor(i/12),i%12,1)/864e5);}
function addMonthsDay(dn,k){
  if(!k) return dn;
  var d=new Date(dn*864e5), day=d.getUTCDate();
  var t=new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth()+k, 1));
  var last=new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth()+1, 0)).getUTCDate();
  return Math.round(Date.UTC(t.getUTCFullYear(), t.getUTCMonth(), Math.min(day,last))/864e5);
}
function rateAt(id,m,lag){var s=RATES&&RATES.series[id]; if(!s) return NaN; var i=mIdx(m)-(lag||0)-mIdx(s.first); if(i<0||i>=s.v.length) return NaN; var v=s.v[i]; return v==null?NaN:v;}
function stepsOf(id){
  var s=RATES&&RATES.series[id]; if(!s||!s.steps||!s.steps.length) return null;
  if(s._steps) return s._steps;
  s._steps=s.steps.map(function(p){return {d:dayNum(p[0]), iso:p[0], v:+p[1]};});
  s._sfirst=s.daily_first?dayNum(s.daily_first):s._steps[0].d;
  s._slast=s.daily_last?dayNum(s.daily_last):s._steps[s._steps.length-1].d;
  return s._steps;
}
function rateAtDay(id,dn,lag){
  var q=addMonthsDay(dn,-(lag||0));
  var st=stepsOf(id);
  if(st){
    var s=RATES.series[id]; if(q<s._sfirst||q>s._slast) return NaN;
    var v=NaN; for(var i=0;i<st.length;i++){ if(st[i].d<=q) v=st[i].v; else break; } return v;
  }
  return rateAt(id, fromDay(q).slice(0,7), 0);
}
function stepOnOrBefore(id,dn,lag){
  var st=stepsOf(id); if(!st) return null;
  var q=addMonthsDay(dn,-(lag||0)), s=RATES.series[id];
  if(q<s._sfirst||q>s._slast) return null;
  var hit=null; for(var i=0;i<st.length;i++){ if(st[i].d<=q) hit=st[i]; else break; } return hit;
}
function rateId(){ if(!RATES) return null; var id=S.rid; if(id&&RATES.series[id]) return id; return RATES.series.base?"base":Object.keys(RATES.series)[0]; }
function fr(v){return valid(v)?(v<0?"−":"")+Math.abs(v).toFixed(2):"–";}
function fRate(v){return valid(v)?v.toFixed(2)+"%":"–";}
function bandsOn(){return !!(RATES&&S.rate&&S.rband);}

// 상승기: 기준금리는 첫 인상 결정일~첫 인하 결정 전날(동결 포함, 진행 중이면 최신 공표일).
// 시장금리(주담대·국고채)는 6개월 변화 > +0.25%p인 달부터, 6개월 변화가 음수가 되기 직전 달까지(0 이상은 유지로 포함).
// 음영은 선택한 금리와 시차 설정을 따른다(시차 L이면 구간을 L개월 이동).
function risingBands(id,lag){
  lag=lag||0; var out=[];
  function pack(a,b,open,kind){ out.push({a:addMonthsDay(a,lag), b:addMonthsDay(b,lag), a0:a, b0:b, open:!!open, kind:kind||"market"}); }
  var st=stepsOf(id);
  if(id==="base"&&st){
    var s=RATES.series[id], start=null, lastHike=null;
    for(var i=1;i<st.length;i++){
      var dv=st[i].v-st[i-1].v;
      if(dv>0){ if(start==null) start=st[i].d; lastHike=st[i].d; }
      else if(dv<0&&start!=null){
        pack(start, lastHike, false, "hike");
        if(lastHike+1<=st[i].d-1) pack(lastHike+1, st[i].d-1, false, "hold");
        start=lastHike=null;
      }
    }
    if(start!=null){
      pack(start, lastHike, lastHike>=s._slast, "hike");
      if(lastHike<s._slast) pack(lastHike+1, s._slast, true, "hold");
    }
    return out;
  }
  var s=RATES&&RATES.series[id]; if(!s) return out;
  var first=mIdx(s.first), start=null, keep=null, m1=first+s.v.length-1;
  function rv(mi){ var i=mi-first; return (i>=0&&i<s.v.length&&s.v[i]!=null)?s.v[i]:NaN; }
  if(id==="base"){ // 일별 자료가 없을 때 월 대표값: 인상기=첫 인상월~마지막 인상월, 동결=그 다음 달~인하 전월
    var lastHike=null;
    for(var mi=first+1;mi<=m1;mi++){
      var a=rv(mi), b=rv(mi-1); if(!valid(a)||!valid(b)) continue;
      var dv=a-b;
      if(dv>0){ if(start==null) start=mi; lastHike=mi; }
      else if(dv<0&&start!=null){
        pack(monthStartDay(start), monthStartDay(lastHike+1)-1, false, "hike");
        if(lastHike+1<=mi-1) pack(monthStartDay(lastHike+1), monthStartDay(mi)-1, false, "hold");
        start=lastHike=null;
      }
    }
    if(start!=null){
      pack(monthStartDay(start), monthStartDay((lastHike!=null?lastHike:m1)+1)-1, lastHike>=m1, "hike");
      if(lastHike!=null&&lastHike<m1) pack(monthStartDay(lastHike+1), monthStartDay(m1+1)-1, true, "hold");
    }
    return out;
  }
  // 시장금리(근사치): 6개월 변화>+0.25%p로 구간을 찾은 뒤, 시작은 직전 6개월 국소 저점, 끝은 구간 후반 국소 고점.
  // 3개월 미만·순상승 0.25%p 미만은 제외, 3개월 미만 간격은 합침.
  var runs=[]; start=keep=null;
  for(var mi=first+6;mi<=m1;mi++){
    var a=rv(mi), b=rv(mi-6);
    if(!valid(a)||!valid(b)){ if(start!=null&&keep!=null){ runs.push([start,keep]); start=keep=null; } continue; }
    var d6=a-b;
    if(start==null){ if(d6>0.25){ start=mi; keep=mi; } }
    else if(d6>=0) keep=mi;
    else { if(mi-1>=start) runs.push([start, mi-1]); start=keep=null; }
  }
  if(start!=null&&keep!=null) runs.push([start,keep]);
  function monthsIn(lo,hi){ var o=[]; for(var x=lo;x<=hi;x++) if(valid(rv(x))) o.push(x); return o; }
  var snapped=[];
  runs.forEach(function(r){
    var a=r[0], b=r[1], pre=monthsIn(a-6,a), a2=a;
    if(pre.length){ var mn=Infinity; pre.forEach(function(x){ if(rv(x)<mn){ mn=rv(x); a2=x; } }); }
    var post=monthsIn(Math.floor((a2+b)/2), b+3), b2=b;
    if(post.length){ var mx=-Infinity; post.forEach(function(x){ if(rv(x)>=mx){ mx=rv(x); b2=x; } }); }
    if(b2<a2) b2=b;
    if(b2-a2+1>=3 && rv(b2)-rv(a2)>=0.25) snapped.push([a2,b2,b2>=m1]);
  });
  var merged=[];
  snapped.forEach(function(x){
    if(merged.length && x[0]-merged[merged.length-1][1]<3){ var p=merged[merged.length-1]; merged[merged.length-1]=[p[0],x[1],x[2]]; }
    else merged.push(x);
  });
  merged.forEach(function(x){ pack(monthStartDay(x[0]), monthStartDay(x[1]+1)-1, x[2], "market"); });
  return out;
}
function bandRuleShort(id){
  return id==="base"?"기준금리 음영: 인상기는 첫 인상 결정일부터 마지막 인상 결정일까지, 동결(긴축 유지)은 그 다음날부터 첫 인하 결정 전날까지. 아직 인하가 없으면 최신 공표일까지."
    :"시장금리 상승기(근사치): 6개월 변화>+0.25%p인 달로 구간을 찾은 뒤, 시작은 그 직전 6개월의 국소 저점, 끝은 구간 후반의 국소 고점으로 맞춥니다. 3개월 미만이거나 순상승이 0.25%p 미만인 구간은 빼고, 3개월 미만으로 떨어진 구간은 합칩니다.";
}
function bandFill(kind){
  if(kind==="hike") return {fill:"#4B5563", op:"0.36"};
  if(kind==="hold") return {fill:"#9CA3AF", op:"0.16"};
  return {fill:"#9CA3AF", op:"0.26"};
}
function bandSVG(Xd,y,hgt,clip0,clip1){
  if(!bandsOn()) return "";
  var out="", bands=risingBands(rateId(), S.rlag);
  bands.forEach(function(b){
    var a=Math.max(b.a,clip0), z=Math.min(b.b,clip1); if(z<=a) return;
    var x0=Xd(a), x1=Xd(z); if(x1-x0<0.5) return;
    var f=bandFill(b.kind);
    out+='<rect class="rband" data-kind="'+(b.kind||"")+'" x="'+x0.toFixed(1)+'" y="'+y+'" width="'+(x1-x0).toFixed(1)+'" height="'+hgt+'" fill="'+f.fill+'" fill-opacity="'+f.op+'" pointer-events="none"/>';
  });
  return out;
}
function bandDatesText(bands){
  var lab={hike:"인상기", hold:"동결(긴축 유지)", market:"상승(근사치)"};
  return bands.map(function(b){ return (lab[b.kind]||"")+" "+fromDay(b.a0)+"~"+fromDay(b.b0)+(b.open?"(진행 중)":""); }).join(", ")||"해당 없음";
}
function updateBandLeg(){
  var el=$("bandLeg"); if(!el) return;
  var on=bandsOn(); el.hidden=!on; if(!on) return;
  var lag=S.rlag?(' <span>· 시차 '+S.rlag+'개월 이동</span>'):"";
  if(rateId()==="base") el.innerHTML='<i class="hike"></i><span>인상기</span> <i class="hold"></i><span>동결(긴축 유지)</span>'+lag+'<span> · 정의는 아래 금리 패널</span>';
  else el.innerHTML='<i class="mkt"></i><span>시장금리 상승기(근사치)</span>'+lag+'<span> · 정의는 아래 금리 패널</span>';
}

function priceMonthly(){ if(PMCACHE) return PMCACHE; var r=RK.SEOUL, lvl={}, yoy={}, byM={};
  for(var i=0;i<N;i++){var m=D.dates[i].slice(0,7); (byM[m]=byM[m]||[]).push(i);}
  Object.keys(byM).forEach(function(m){var ii=byM[m], e=ii[ii.length-1]; if(valid(r.idx[e])) lvl[m]=r.idx[e];
    for(var q=ii.length-1;q>=0;q--){var k=ii[q], j=DAYIDX.get(DAY[k]-364); if(j!==undefined&&valid(r.idx[k])&&valid(r.idx[j])){yoy[m]=(r.idx[k]/r.idx[j]-1)*100; break;}}});
  PMCACHE={lvl:lvl,yoy:yoy,months:Object.keys(byM).sort()}; return PMCACHE;}
function pearson(ps,minN){var n=ps.length; if(n<(minN||12)) return {r:null,n:n}; var mx=0,my=0; ps.forEach(function(p){mx+=p[0];my+=p[1];}); mx/=n; my/=n; var sxx=0,syy=0,sxy=0;
  ps.forEach(function(p){sxx+=(p[0]-mx)*(p[0]-mx); syy+=(p[1]-my)*(p[1]-my); sxy+=(p[0]-mx)*(p[1]-my);}); return {r:(sxx>0&&syy>0)?sxy/Math.sqrt(sxx*syy):null,n:n};}
function ranks(a){ var idx=a.map(function(_,i){return i;}).sort(function(i,j){return a[i]-a[j];}), r=new Array(a.length), i=0;
  while(i<a.length){ var j=i; while(j+1<a.length&&a[idx[j+1]]===a[idx[i]]) j++; var avg=(i+j)/2+1; for(var k=i;k<=j;k++) r[idx[k]]=avg; i=j+1; } return r; }
function spearman(ps,minN){ if(ps.length<(minN||8)) return {r:null,n:ps.length}; var y=ranks(ps.map(function(p){return p[0];})), x=ranks(ps.map(function(p){return p[1];}));
  return pearson(y.map(function(v,i){return [v,x[i]];}), minN||8); }
function ar1(a){ if(a.length<3) return NaN; var m=0; a.forEach(function(v){m+=v;}); m/=a.length; var num=0,den=0,i;
  for(i=0;i<a.length;i++) den+=(a[i]-m)*(a[i]-m); for(i=1;i<a.length;i++) num+=(a[i]-m)*(a[i-1]-m); return den>0?num/den:NaN; }
function mulberry(seed){ var t=seed|0; return function(){ t+=0x6D2B79F5; var x=Math.imul(t^t>>>15, t|1); x^=x+Math.imul(x^x>>>7, x|61); return ((x^x>>>14)>>>0)/4294967296; }; }
function blockCI(ps, block, B){
  var n=ps.length; if(n<24) return null;
  var key=n+"|"+block+"|"+B+"|"+ps[0][0]+","+ps[0][1]+","+ps[n-1][0]+","+ps[n-1][1]+","+ps[n>>1][0];
  if(BBCACHE[key]) return BBCACHE[key];
  block=block||24; B=B||1000; var y=ps.map(function(p){return p[0];}), x=ps.map(function(p){return p[1];});
  var rng=mulberry(7), rs=[], b,idxs,s,k,sx,sy,sxx,syy,sxy,mx,my,j,nn;
  for(b=0;b<B;b++){
    idxs=[]; while(idxs.length<n){ s=Math.floor(rng()*n); for(k=s;k<Math.min(s+block,n)&&idxs.length<n;k++) idxs.push(k); }
    mx=my=0; nn=n; for(j=0;j<nn;j++){ mx+=x[idxs[j]]; my+=y[idxs[j]]; } mx/=nn; my/=nn; sxx=syy=sxy=0;
    for(j=0;j<nn;j++){ sx=x[idxs[j]]-mx; sy=y[idxs[j]]-my; sxx+=sx*sx; syy+=sy*sy; sxy+=sx*sy; }
    rs.push((sxx>0&&syy>0)?sxy/Math.sqrt(sxx*syy):0);
  }
  rs.sort(function(a,b){return a-b;});
  var ci=[rs[Math.floor(0.025*B)], rs[Math.min(B-1, Math.floor(0.975*B))]];
  BBCACHE[key]=ci; return ci;
}
function corrPairs(id,L,kind,lo,hi){
  var pm=priceMonthly(), ps=[];
  pm.months.forEach(function(m){ if(m<"2012-05"||(lo&&m<lo)||(hi&&m>hi)) return;
    var y=kind==="lvl"?pm.lvl[m]:pm.yoy[m]; if(y===undefined) return;
    var x, a, b;
    if(kind==="d12"||kind==="d6"){ var k=kind==="d12"?12:6; a=rateAt(id,m,L); b=rateAt(id,mKey(mIdx(m)-k),L); x=(valid(a)&&valid(b))?a-b:NaN; }
    else x=rateAt(id,m,L);
    if(!valid(x)||y==null) return; ps.push([y,x]); });
  return ps;
}
function corrAt(id,L,kind,lo,hi){ return pearson(corrPairs(id,L,kind,lo,hi)); }
function corrStats(id,L,kind,lo,hi){
  var ps=corrPairs(id,L,kind,lo,hi), p=pearson(ps,12), sp=spearman(ps,8);
  var ys=ps.map(function(x){return x[0];}), xs=ps.map(function(x){return x[1];});
  var a1=ar1(ys), a2=ar1(xs), ne=null;
  // Bartlett-style n_eff for two AR(1) series; useful even when n is too small for a block-bootstrap CI.
  if(ps.length>=3&&valid(a1)&&valid(a2)&&Math.abs(1+a1*a2)>1e-9){
    var ntry=ps.length*(1-a1*a2)/(1+a1*a2);
    if(ntry>0) ne=ntry;
  }
  return {r:p.r, n:p.n, spear:sp.r, neff:ne, ci:blockCI(ps,24,1000), ar1y:a1, ar1x:a2};
}
function corrThin(st){ return !st || st.n<24 || !st.ci; }
function thinNote(st){
  var n=st&&st.n!=null?st.n:null, ne=st&&valid(st.neff)&&st.neff>0?st.neff:null;
  if(n==null) return "유효표본 부족";
  if(ne!=null) return "n="+n+", 유효표본 약 "+Math.round(ne)+", 판단하기엔 부족";
  return "n="+n+", 유효표본 부족";
}
function pairsNonover(id,L,k,off){
  off=off||0;
  var pm=priceMonthly(), lvl=pm.lvl, months=pm.months.filter(function(m){return m>="2012-06";}), ps=[];
  months.forEach(function(m){
    var pmth=mKey(mIdx(m)-k); if(lvl[m]==null||lvl[pmth]==null) return;
    var a=rateAt(id,m,L), b=rateAt(id,mKey(mIdx(m)-k),L);
    if(!valid(a)||!valid(b)) return;
    ps.push([ (lvl[m]/lvl[pmth]-1)*100, a-b ]);
  });
  var out=[]; for(var i=off;i<ps.length;i+=k) out.push(ps[i]);
  return out;
}
function nonoverRange(id,L,k){
  var rs=[], off, p;
  for(off=0;off<k;off++){ p=pearson(pairsNonover(id,L,k,off),8); if(p.r!=null) rs.push(p.r); }
  if(!rs.length) return {min:null,max:null,med:null,n:0};
  rs.sort(function(a,b){return a-b;});
  var mid=rs.length%2?rs[(rs.length-1)>>1]:(rs[rs.length/2-1]+rs[rs.length/2])/2;
  return {min:rs[0], max:rs[rs.length-1], med:mid, n:rs.length};
}
function yoyStart(){
  var pm=priceMonthly(), i, m;
  for(i=0;i<pm.months.length;i++){ m=pm.months[i]; if(m>="2012-05"&&pm.yoy[m]!==undefined) return m; }
  return "2013-05";
}
function ciExcludesZero(ci){ return !!(ci&&((ci[0]>0&&ci[1]>0)||(ci[0]<0&&ci[1]<0))); }
function corrBadge(sts){
  var excl=sts.some(function(st){ return st&&ciExcludesZero(st.ci); });
  return excl?'<span class="rbadge alt">다중비교 미보정, 참고용</span>':'<span class="rbadge">참고용, 통계적으로 유의하지 않음</span>';
}

function rateLine(i){
  if(!RATES||!S.rate) return ""; var id=rateId(), s=RATES.series[id], L=S.rlag, dn=DAY[i], v=rateAtDay(id,dn,L), q=addMonthsDay(dn,-L), qiso=fromDay(q);
  var head='<i style="background:'+RCOL+'"></i><b>'+esc(s.short||s.name)+'</b>';
  if(!valid(v)){
    var before=stepsOf(id)?(q<RATES.series[id]._sfirst):(qiso.slice(0,7)<s.first);
    var why=before?(qiso.slice(0,7)+"월 값 자료 시작 전"):(qiso.slice(0,7)+"월 값 미공표·자료 없음 (최신 "+(s.daily_last||s.last)+")");
    return head+' <span class="na">'+why+'</span>';
  }
  var extra="", st=stepOnOrBefore(id,dn,L);
  if(st) extra=" · "+st.iso+" 결정 기준";
  else extra=" · "+qiso.slice(0,7)+"월 값 · "+(id==="mortgage"?"신규취급액 월":"월평균");
  if(L) extra+=" (시차 "+L+"개월, 가격 날짜 "+D.dates[i]+")";
  return head+' <span class="rv">'+fRate(v)+'</span><span class="na">'+extra+'</span>';
}
function hatchRun(x0,x1,mt,ph,label){
  if(x1-x0<0.5) return "";
  var h='<rect x="'+x0.toFixed(1)+'" y="'+mt+'" width="'+(x1-x0).toFixed(1)+'" height="'+ph+'" fill="url(#rhatch)" opacity=".8"/>';
  if(x1-x0>52) h+='<text x="'+((x0+x1)/2).toFixed(1)+'" y="'+(mt+ph/2+4)+'" text-anchor="middle" font-size="11" fill="#6B7280">'+label+'</text>';
  return h;
}
function renderLagCurve(id){
  var W=Math.max(280,(CH.w||800)-8), H=88, ml=28, mr=8, mt=12, mb=18, pw=W-ml-mr, ph=H-mt-mb;
  var kinds=[["d12","12개월 변화",RCOL,2],["d6","6개월 변화","#6B7A8A",1.4],["yoy","금리 수준","#C4C8CE",1]];
  var pts={}; var lo=1, hi=-1;
  kinds.forEach(function(k){ var a=[]; for(var L=-12;L<=12;L++){ var c=corrAt(id,L,k[0]); a.push({L:L,r:c.r}); if(c.r!=null){ lo=Math.min(lo,c.r); hi=Math.max(hi,c.r);} } pts[k[0]]=a; });
  if(lo>0) lo=0; if(hi<0) hi=0; var pad=Math.max(0.08,(hi-lo)*0.12); lo-=pad; hi+=pad;
  function X(L){return ml+(L+12)/24*pw;} function Y(r){return mt+(hi-r)/(hi-lo)*ph;}
  var h='<svg viewBox="0 0 '+W+' '+H+'" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="시차 −12~+12개월 상관계수">';
  h+='<line x1="'+ml+'" x2="'+(ml+pw)+'" y1="'+Y(0).toFixed(1)+'" y2="'+Y(0).toFixed(1)+'" stroke="#D1D5DB"/>';
  var zx=X(0).toFixed(1);
  h+='<line x1="'+zx+'" x2="'+zx+'" y1="'+mt+'" y2="'+(mt+ph)+'" stroke="#9CA3AF" stroke-dasharray="3 3"/>';
  h+='<text x="'+zx+'" y="'+(mt-3)+'" text-anchor="middle" font-size="10" fill="#6B7280">0(동행)</text>';
  kinds.forEach(function(k){
    var d="", pen=false; pts[k[0]].forEach(function(p){ if(p.r==null){pen=false;return;} d+=(pen?"L":"M")+X(p.L).toFixed(1)+" "+Y(p.r).toFixed(1); pen=true; });
    h+='<path d="'+d+'" fill="none" stroke="'+k[2]+'" stroke-width="'+k[3]+'"'+(k[0]==="yoy"?' stroke-dasharray="3 3"':'')+'/>';
  });
  var cur=X(S.rlag);
  h+='<circle cx="'+cur.toFixed(1)+'" cy="'+Y((pts.d12[S.rlag+12]&&pts.d12[S.rlag+12].r)||0).toFixed(1)+'" r="3.2" fill="#fff" stroke="'+RCOL+'" stroke-width="1.6"/>';
  [-12, -6, 0, 6, 12].forEach(function(L){ h+='<text x="'+X(L).toFixed(1)+'" y="'+(H-5)+'" text-anchor="middle" font-size="10" fill="#6B7280">'+(L>0?"+"+L:L)+'</text>'; });
  h+='<text x="'+ml+'" y="'+(mt+8)+'" font-size="10" fill="#6B7280">'+fr(hi)+'</text>';
  h+='<text x="'+ml+'" y="'+(mt+ph)+'" font-size="10" fill="#6B7280">'+fr(lo)+'</text>';
  h+='</svg>';
  h+='<div class="bandleg" style="margin:0"><i style="background:'+RCOL+';opacity:1;width:14px;height:2px"></i>52주 변화율↔금리 12개월 변화 · <i style="background:#6B7A8A;opacity:1;width:14px;height:2px"></i>↔6개월 변화 · <i style="background:#C4C8CE;opacity:1;width:14px;height:2px"></i>↔금리 수준(참고) · 가로축 시차(개월, +는 금리 선행)</div>';
  return h;
}
function statLine(st){
  var ne=st.neff!=null?(" · 유효표본 약 "+Math.abs(st.neff).toFixed(1)):"";
  var ci=st.ci?(" · 95% 구간 "+fr(st.ci[0])+"~"+fr(st.ci[1])+" (24개월 블록 부트스트랩)"):"";
  return "Pearson <b>"+fr(st.r)+"</b> · Spearman "+fr(st.spear)+" · n="+st.n+ne+ci;
}

function renderRate(){
  var P=$("ratePanel"); if(!RATES){P.style.display="none"; updateBandLeg(); return;} P.style.display="";
  var id=rateId(), s=RATES.series[id];
  $("rateOn").checked=!!S.rate; if($("rateBand")) $("rateBand").checked=!!S.rband; P.classList.toggle("off",!S.rate);
  $("rateSeg").innerHTML=RORDER.filter(function(k){return RATES.series[k];}).map(function(k){var x=RATES.series[k]; return '<button data-r="'+k+'" class="'+(k===id?'on':'')+'" title="'+esc(x.name+" — "+x.detail)+'">'+esc(x.short)+'</button>';}).join("");
  if($("rateLag")&&!$("rateLag").options.length){ /* filled in bind */ }
  $("rateLag").value=String(S.rlag);
  var cb=RATES.errors&&Object.keys(RATES.errors).length?' · <span class="warn">수집 실패 항목: '+Object.keys(RATES.errors).map(function(k){return esc((RATES.series[k]&&RATES.series[k].short)||k);}).join(", ")+'</span>':'';
  if(!S.rate){ $("rateChart").innerHTML=""; $("rateMeta").innerHTML=""; $("rateCorrBody").innerHTML=""; RC=null; updateBandLeg(); return; }
  var el=$("rateChart"), W=CH.w||el.clientWidth||800, mob=W<560, H=mob?96:112, mt=8, mb=8, pw=W-CH.ml-CH.mr, ph=H-mt-mb, rg=range(), sI=rg[0], eI=rg[1], span=DAY[eI]-DAY[sI];
  var X=function(dn){return CH.ml+(span?(dn-DAY[sI])/span*pw:pw/2);};
  var view0=DAY[sI], view1=DAY[eI], L=S.rlag;
  // collect values in view for y scale
  var lo=Infinity, hi=-Infinity, samples=[];
  if(stepsOf(id)){
    var t=view0; for(var u=0;u<=20;u++){ var v=rateAtDay(id,t,L); if(valid(v)){ lo=Math.min(lo,v); hi=Math.max(hi,v); samples.push(v);} t=addMonthsDay(view0, Math.round(u*( (view1-view0)/30 )/1 )); }
    // denser: walk shifted steps
    stepsOf(id).forEach(function(p){ var d=addMonthsDay(p.d,L); if(d>=view0&&d<=view1){ lo=Math.min(lo,p.v); hi=Math.max(hi,p.v); }});
    var ev=rateAtDay(id,view0,L), ev2=rateAtDay(id,view1,L); if(valid(ev)){lo=Math.min(lo,ev);hi=Math.max(hi,ev);} if(valid(ev2)){lo=Math.min(lo,ev2);hi=Math.max(hi,ev2);}
  } else {
    var m0=mIdx(D.dates[sI].slice(0,7)), m1=mIdx(D.dates[eI].slice(0,7));
    for(var mi=m0;mi<=m1;mi++){ var v=rateAt(id,mKey(mi),L); if(valid(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);} }
  }
  var h=['<svg viewBox="0 0 '+W+' '+H+'" xmlns="http://www.w3.org/2000/svg" role="img"><defs><pattern id="rhatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="3" height="6" fill="#E6E8EC"/></pattern></defs>'];
  h.push('<rect x="'+CH.ml+'" y="'+mt+'" width="'+pw+'" height="'+ph+'" fill="#FAFBFC" stroke="#EFF1F4"/>');
  h.push(bandSVG(X, mt, ph, view0, view1));
  (CH.xt||[]).forEach(function(dn){var x=X(dn).toFixed(1); h.push('<line x1="'+x+'" x2="'+x+'" y1="'+mt+'" y2="'+(mt+ph)+'" stroke="#EFF1F4"/>');});
  var Y=null, lastV=NaN;
  if(lo===Infinity){ h.push('<rect x="'+CH.ml+'" y="'+mt+'" width="'+pw+'" height="'+ph+'" fill="url(#rhatch)"/><text x="'+(CH.ml+pw/2)+'" y="'+(mt+ph/2+4)+'" text-anchor="middle" font-size="12" fill="#6B7280">선택 기간에 금리 자료 없음</text>'); }
  else {
    var pad=(hi-lo)*0.15||0.25; var a=lo-pad, b=hi+pad, tk=niceTicks(a,b,3); a=Math.min(a,tk.t[0]); b=Math.max(b,tk.t[tk.t.length-1]);
    Y=function(v){return mt+(b-v)/(b-a)*ph;};
    var dec=tk.step<0.1?2:(tk.step<1?1:0); h.push('<g class="axis">');
    tk.t.forEach(function(v){var y=Y(v).toFixed(1); h.push('<line x1="'+CH.ml+'" x2="'+(W-CH.mr)+'" y1="'+y+'" y2="'+y+'" stroke="#E6E8EC"/><text x="'+(CH.ml-8)+'" y="'+(+y+4)+'" text-anchor="end">'+v.toFixed(Math.max(dec,1))+'%</text>');});
    h.push('</g>');
    // hatch + step path
    if(stepsOf(id)){
      var sref=RATES.series[id], first=addMonthsDay(sref._sfirst,L), last=addMonthsDay(sref._slast,L);
      if(first>view0) h.push(hatchRun(X(view0), X(Math.min(first,view1)), mt, ph, "자료 시작 전"));
      if(last<view1) h.push(hatchRun(X(Math.max(last,view0)), X(view1), mt, ph, "미공표"));
      var t0=Math.max(view0,first), t1=Math.min(view1,last), cur=rateAtDay(id,t0,L), dth="";
      function xOf(dn){return X(Math.max(view0, Math.min(view1, dn)));}
      if(t1>t0&&valid(cur)) dth+="M"+xOf(t0).toFixed(1)+" "+Y(cur).toFixed(1);
      stepsOf(id).forEach(function(p){ var d=addMonthsDay(p.d,L); if(d<=t0||d>t1) return;
        if(valid(cur)) dth+="H"+xOf(d).toFixed(1)+"V"+Y(p.v).toFixed(1); else dth+="M"+xOf(d).toFixed(1)+" "+Y(p.v).toFixed(1);
        cur=p.v; });
      if(valid(cur)&&t1>=t0) dth+="H"+xOf(t1).toFixed(1);
      h.push('<path d="'+dth+'" fill="none" stroke="'+RCOL+'" stroke-width="1.8" stroke-linejoin="miter"/>');
      lastV=rateAtDay(id,t1,L);
    } else {
      var m0=mIdx(D.dates[sI].slice(0,7)), m1=mIdx(D.dates[eI].slice(0,7)), mons=[];
      for(var mi=m0;mi<=m1;mi++){ var v=rateAt(id,mKey(mi),L), src=mKey(mi-L); mons.push({mi:mi,v:v,src:src,x0:X(Math.max(view0,monthStartDay(mi))),x1:X(Math.min(view1,monthStartDay(mi+1))),miss: !valid(v)?(src<s.first?"pre":"post"):""}); }
      var runs=[], curR=null;
      mons.forEach(function(q){ if(q.miss){ if(curR&&curR.kind===q.miss) curR.x1=q.x1; else {curR={x0:q.x0,x1:q.x1,kind:q.miss}; runs.push(curR);} } else curR=null; });
      runs.forEach(function(r){ h.push(hatchRun(r.x0,r.x1,mt,ph, r.kind==="pre"?"자료 시작 전":"미공표")); });
      var d="", pen=false; mons.forEach(function(q){ if(!valid(q.v)){pen=false; return;} var y=Y(q.v).toFixed(1); if(pen) d+="V"+y+"H"+q.x1.toFixed(1); else d+="M"+q.x0.toFixed(1)+" "+y+"H"+q.x1.toFixed(1); pen=true; lastV=q.v; });
      h.push('<path d="'+d+'" fill="none" stroke="'+RCOL+'" stroke-width="1.8" stroke-linejoin="miter"/>');
    }
    if(CH.mr>40&&valid(lastV)) h.push('<text x="'+(W-CH.mr+6)+'" y="'+(Y(lastV)+4).toFixed(1)+'" font-size="11" fill="'+RCOL+'" font-weight="700">'+esc(s.short)+' '+lastV.toFixed(2)+'%</text>');
  }
  h.push('<g id="rxh"></g></svg>'); el.innerHTML=h.join("");
  RC={Y:Y,mt:mt,ph:ph,id:id,H:H};
  // 설명
  var lagTxt=L?(" · 시차 "+L+"개월만큼 이동해 표시"):"";
  var dailyNote=stepsOf(id)?("결정일 계단(ECOS 일 주기, 최신 공표 "+s.daily_last+")"):("월 대표값(해당 월 1일부터 표시)");
  var bands=risingBands(id,0);
  var bandDates=bandDatesText(bands);
  var st0=corrStats(id,0,"d12"), st6=corrStats(id,0,"d6"), stL=corrStats(id,L,"d12"), stY=corrStats(id,0,"yoy");
  var ys=yoyStart();
  $("rateMeta").innerHTML='<div><b>출처</b> 한국은행 ECOS · '+esc(s.detail)+' · '+dailyNote+' · 월 자료 '+s.first+' ~ <b>'+s.last+'</b>'+(s.daily_last?" · 일별 최신 <b>"+s.daily_last+"</b>":"")+" (수집 "+esc((RATES.fetched_at||"").slice(0,10))+")"+lagTxt+cb+'</div>'+
    '<div class="na">세로 눈금은 위 가격 차트와 같은 날짜 · 금리 눈금은 이 패널 전용 · 빗금: 자료 시작 전 / 미공표(0으로 채우지 않음)</div>'+
    '<div class="na">'+esc(bandRuleShort(id))+' 음영은 선택한 금리와 시차 설정을 따릅니다. 시차 0 실제 날짜: <b>'+esc(bandDates)+'</b></div>'+
    '<div class="rsum">'+corrBadge([st0,st6,L?stL:null])+'기본 표시는 <b>한국은행 기준금리</b>입니다(정책금리라서이지, 상관 크기 때문이 아닙니다).</div>'+
    '<div class="rsum">주 비교(서울 52주 변화율 ↔ '+esc(s.short)+' <b>12개월 변화</b>, '+ys+'~) 동시 '+statLine(st0)+(L?" · 현재 시차("+L+") "+statLine(stL):"")+' · 6개월 변화 기준 동시 '+statLine(st6)+'</div>';
  // 상관 본문
  var per=[["전체 "+ys+"~",ys,null],["전기 "+ys+"~2019-12",ys,"2019-12"],["후기 2020-01~","2020-01",null],["2021-07~2022-12","2021-07","2022-12"]];
  var tb='<div class="rcurve" id="rateCurve">'+renderLagCurve(id)+'</div>';
  tb+='<p class="na" style="margin:4px 0 8px">시차 0에서 상관이 가장 커도 그것은 <b>동행</b>이지, 금리가 가격을 선행한다는 뜻이 아닙니다. 가격이 금리를 이끄는 역인과 가능성도 있습니다. 아래 수는 참고용이며, 월별 52주 변화율의 자기상관이 매우 높아(보통 0.97 이상) 유효표본은 명목 n보다 훨씬 작습니다. 24개월 블록 부트스트랩 95% 구간은 0을 포함하는 경우가 많아 통계적으로 유의하다고 보지 않습니다.</p>';
  tb+='<div class="rtwrap"><table class="rtab"><thead><tr><th>기간(시차 0)</th><th>↔12개월 변화</th><th>Spearman</th><th>↔6개월 변화</th><th>↔금리 수준</th><th>n<sub>eff</sub></th></tr></thead><tbody>';
  per.forEach(function(r){
    var a=corrStats(id,0,"d12",r[1],r[2]), b=corrStats(id,0,"d6",r[1],r[2]), c=corrStats(id,0,"yoy",r[1],r[2]);
    var thin=corrThin(a);
    var lab=esc(r[0])+(thin?'<div class="rthinnote">'+esc(thinNote(a))+'</div>':'');
    tb+='<tr'+(thin?' class="rthin"':'')+'><td>'+lab+'</td><td>'+fr(a.r)+'</td><td>'+fr(a.spear)+'</td><td>'+fr(b.r)+'</td><td>'+fr(c.r)+'</td><td>'+(a.neff!=null?a.neff.toFixed(1):"–")+'</td></tr>';
  });
  var nov=nonoverRange(id,0,12);
  tb+='<tr><td>비중첩 연간(12개월 가격변화 ↔ 12개월 금리변화, 12개 시작월)</td><td colspan="5" style="text-align:left">Pearson '+fr(nov.min)+'~'+fr(nov.max)+' (중앙값 '+fr(nov.med)+', '+nov.n+'개 시작월)</td></tr>';
  tb+='</tbody></table></div><div class="rscrollhint">표는 옆으로 밀어 나머지 열(스피어만·6개월 변화 등)을 볼 수 있습니다.</div>';
  var yoyE=corrStats(id,0,"yoy","2013-05","2019-12"), yoyL=corrStats(id,0,"yoy","2020-01",null), yoyX=corrStats(id,0,"yoy","2013-05","2021-06");
  tb+='<div class="rnote"><ul class="rnote">'+
    '<li>상관은 함께 움직이는 정도일 뿐 <b>인과가 아닙니다</b>. 대출 규제·공급·세제·심리 등 다른 요인이 크게 작용합니다.</li>'+
    '<li>기간에 따라 부호·크기가 달라집니다. 예를 들어 기준금리 수준과 서울 52주 변화율은 전기(2013-05~2019-12)에 약 '+fr(id==="base"?yoyE.r:yoyE.r)+', 2020년 이후에는 약 '+fr(yoyL.r)+'(시차에 따라 부호가 바뀌기도)입니다. 2021-22년 급등·인상 구간의 영향이 큽니다(그 구간을 빼면 전체 상관이 달라집니다: 2013-05~2021-06 수준 상관 '+fr(yoyX.r)+').</li>'+
    '<li>시차 +L개월 = 가격보다 L개월 앞선 금리, −L개월 = 가격이 앞선 시점의 금리, 0 = 같은 달(동행).</li>'+
    '<li>월 대표 가격 = 그 달 마지막 주간지수(서울 공식 지수), 52주 변화율 = 364일 전 관측 대비. 상관 계산의 금리는 ECOS 월별 값(기준금리는 월말)입니다. 차트에 그리는 기준금리는 결정일 일별 계단입니다.</li>'+
    '</ul></div>';
  $("rateCorrBody").innerHTML=tb;
  var curve=$("rateCurve");
  if(curve){ curve.onclick=function(ev){ var svg=curve.querySelector("svg"); if(!svg) return; var r=svg.getBoundingClientRect(); var ml=28, mr=8; var t=(ev.clientX-r.left)/r.width; var x=t*(svg.viewBox.baseVal.width); var L=Math.round((x-ml)/(svg.viewBox.baseVal.width-ml-mr)*24-12); if(L<-12||L>12) return; S.rlag=L; saveUI(); renderChart(); renderRate(); renderDetail(); }; }
  updateBandLeg();
}
function drawRateCross(){
  var g=document.getElementById("rxh"); if(!g||!RC) return; var i=S.hover>=0?S.hover:S.pin, h="";
  if(S.pin>=0&&S.pin>=CH.s&&S.pin<=CH.e){var xp=CH.X(S.pin).toFixed(1); h+='<line x1="'+xp+'" x2="'+xp+'" y1="'+RC.mt+'" y2="'+(RC.mt+RC.ph)+'" stroke="#16181D"/>';}
  if(i>=0&&i>=CH.s&&i<=CH.e){var x=CH.X(i).toFixed(1); if(i!==S.pin) h+='<line x1="'+x+'" x2="'+x+'" y1="'+RC.mt+'" y2="'+(RC.mt+RC.ph)+'" stroke="#8A909C" stroke-dasharray="3 3"/>';
    var v=rateAtDay(RC.id,DAY[i],S.rlag); if(valid(v)&&RC.Y) h+='<circle cx="'+x+'" cy="'+RC.Y(v).toFixed(1)+'" r="3.4" fill="#fff" stroke="'+RCOL+'" stroke-width="2"/>';}
  g.innerHTML=h;
}

// ---------- 지역 선택 ----------
function renderPicker(){
  var q=($("q").value||"").trim().replace(/\s+/g,"");
  var h=[];
  GROUPS.forEach(function(g){var rs=ORDER.filter(function(r){return r.g===g[0]&&(!q||(r.n+r.path).replace(/\s+/g,"").indexOf(q)>=0);}); if(!rs.length) return;
    var sub=g[0]==="seoul"?(monthLabel(D.monthly.month)+" 평균매매가격 높은 순"):(g[0]==="bench"?"":"평균매매가격 높은 순");
    h.push('<div class="pg"><div class="pgh"><span>'+g[1]+'</span><span>'+sub+'</span></div><div class="chips">');
    rs.forEach(function(r){var on=S.sel.indexOf(r.k)>=0; h.push('<button class="chip'+(on?' on':'')+'" data-k="'+r.k+'" style="'+(on?'color:'+colorOf(r.k):'')+'" title="'+esc(r.path+(r.note?" — "+r.note:""))+'"><i style="background:'+colorOf(r.k)+'"></i><span style="color:var(--ink)">'+esc(r.n)+'</span>'+(r.added?'<span class="tag">추가</span>':'')+'</button>');});
    h.push('</div></div>');});
  $("plist").innerHTML=h.join("")||'<div class="na" style="font-size:12.5px;padding:8px 0">검색 결과가 없습니다.</div>';
  $("selCount").textContent=S.sel.length+" / 최대 "+MAXSEL+"개";
}
function toggleSel(k){
  var i=S.sel.indexOf(k);
  if(i>=0){ if(S.sel.length===1) return; S.sel.splice(i,1); if(S.focus===k) S.focus=S.sel[0]; }
  else { if(S.sel.length>=MAXSEL){flash("최대 "+MAXSEL+"개 지역까지 같은 차트에 표시합니다. 다른 지역을 먼저 해제해 주세요."); return;} S.sel.push(k); S.focus=k; }
  assignColors(); saveUI(); renderAll();
}
function flash(t){$("selCount").textContent=t; setTimeout(function(){$("selCount").textContent=S.sel.length+" / 최대 "+MAXSEL+"개";},2600);}

// ---------- 비교표 ----------
var TCOLS=[
  {k:"name",t:"지역"},{k:"price",t:""},{k:"streak",t:"연속"},{k:"wk",t:"주간"},{k:"w4",t:"4주"},{k:"w13",t:"13주"},{k:"w52",t:"52주"},{k:"ytd",t:"연초 이후"},{k:"cum",t:"선택기간"},{k:"peak",t:"고점 대비"},{k:"peakd",t:"지수 고점일"}];
function tableRows(){
  var rg=range(), s=rg[0], e=rg[1], yb=ytdBase(e);
  var rs=ORDER.filter(function(r){return S.ts==="all"?true:(S.ts==="sel"?S.sel.indexOf(r.k)>=0:r.g===S.ts);});
  return rs.map(function(r){var st=streakAt(r,e), pk=peakInfo(r,e);
    return {r:r,price:r.price,st:st,streak:st?st.dir*st.n:NaN,wk:r.pr[e],w4:chg(r,e,28),w13:chg(r,e,91),w52:chg(r,e,364),ytd:cumBetween(r,yb,e),cum:cumBetween(r,s,e),peak:pk&&valid(r.idx[e])?(r.idx[e]/pk.v-1)*100:NaN,peakd:pk?D.dates[pk.i]:"",ord:r.ord};});
}
function renderTable(){
  var rows=tableRows(), k=S.tk, dir=S.td;
  rows.sort(function(a,b){
    if(k==="price"&&dir===-1) return (a.ord-b.ord); // 기본: 그룹 순서 + 평균가격 높은 순
    var va=k==="name"?a.r.n:a[k], vb=k==="name"?b.r.n:b[k];
    if(k==="name") return dir*va.localeCompare(vb,"ko");
    if(k==="peakd"){return dir*(va<vb?-1:(va>vb?1:0));}
    var na=va==null||!valid(va), nb=vb==null||!valid(vb); if(na&&nb) return a.ord-b.ord; if(na) return 1; if(nb) return -1;
    return dir*(va-vb)||a.ord-b.ord;});
  var e=range()[1], CORE={name:1,price:1,streak:1,wk:1,cum:1};
  var thead='<tr>'+TCOLS.map(function(c){var on=c.k===k; return '<th data-k="'+c.k+'" class="'+(on?'sorted':'')+(CORE[c.k]?'':' xc')+'">'+(c.k==="price"?'<span class="lw2">평균매매가격</span><span class="sw2">평균가</span>':c.t)+(c.k==="price"?' <span class="pu">(<span class="pk">천원 · </span>억원, '+D.monthly.month.slice(0,4)+'.'+D.monthly.month.slice(4)+')</span>':'')+(on?'<span class="ar">'+(dir>0?'▲':'▼')+'</span>':'')+'</th>';}).join("")+'</tr>';
  var dag=POSTGAP[e]?"†":"";
  var tb=rows.map(function(x){var r=x.r, on=S.sel.indexOf(r.k)>=0;
    return '<tr data-k="'+r.k+'" class="'+(r.k===S.focus?'focus':'')+'"><td title="'+esc(r.path+(r.note?" — "+r.note:""))+'"><span class="ck'+(on?' on':'')+'" data-ck="'+r.k+'" style="'+(on?'background:'+colorOf(r.k):'')+'"></span><span class="rn">'+esc(r.n)+'</span><span class="gp">'+GROUPNAME[r.g]+'</span></td>'+
      '<td class="n pr"><span class="p1">'+fprice(x.price)+'</span>'+(x.price!=null?'<span class="ps"> · </span><span class="p2">'+fEok(x.price)+'</span>':'')+'</td>'+
      '<td class="n '+stCls(x.st)+'" title="'+esc(x.st?streakText(x.st)+(x.st.exact?"":" — "+streakWhy(x.st)):"판정 불가")+'">'+streakText(x.st,true)+'</td>'+
      ["wk","w4","w13","w52","ytd","cum","peak"].map(function(c){return '<td class="n '+cls(x[c])+(CORE[c]?'':' xc')+'"'+(c==="cum"&&!valid(x[c])&&valid(r.idx[e])?' title="선택 시작일에 자료 없음"':'')+'>'+fp(x[c])+(c==="wk"&&valid(x[c])?dag:"")+(c==="cum"&&!valid(x[c])&&valid(r.idx[e])?'<span class="nb2">시작일 자료 없음</span>':'')+'</td>';}).join("")+
      '<td class="n na xc">'+x.peakd+'</td></tr>';}).join("");
  $("tbl").querySelector("thead").innerHTML=thead; $("tbl").querySelector("tbody").innerHTML=tb;
  [].forEach.call($("tableScope").children,function(b){b.classList.toggle("on",b.dataset.s===S.ts);});
  $("tableBlock").classList.toggle("tall",!!S.tall); $("tableMore").textContent=S.tall?"핵심 열만 보기":"모든 열 보기 (4·13·52주·연초·고점) →";
  var rg=range();
  var mins=rows.filter(function(x){return x.st&&!x.st.exact;}), gapset={}; mins.forEach(function(x){gapset[x.st.gap||"시작"]=1;});
  $("tableWhy").innerHTML=mins.length?'<b>≥ 표시</b> '+mins.length+'개 지역은 최소 주수입니다 — '+esc(Object.keys(gapset).map(function(g){return g==="시작"?"관측 시작 이전 자료 없음":(g+" 주 미공표(명절 연휴)로 그 이전 주 확인 불가");}).join(" · "))+'.':""; $("tableWhy").style.display=mins.length?"":"none";
  var whyTxt=Object.keys(gapset).map(function(g){return g==="시작"?"관측 시작 이전 자료가 없어서":(g+" 주를 한국부동산원이 공표하지 않아(명절 연휴 주간)");}).join(", ");
  $("tableHint").textContent="기준일 "+D.dates[rg[1]]+" · 선택기간 "+D.dates[rg[0]]+"~"+D.dates[rg[1]]+" · 평균가격 "+monthLabel(D.monthly.month);
  $("tableNote").innerHTML="평균매매가격은 한국부동산원 월간 ‘아파트 호당 평균매매가격’("+monthLabel(D.monthly.month)+", 단위 천원)으로 정렬에만 사용하며 상승률 계산에는 쓰지 않습니다(표본 구성·면적의 영향). 과거 날짜를 보더라도 정렬은 최신 기준월 평균가격 순입니다. "+
    "연속: ↑상승·↓하락·＝보합 주수. "+(mins.length?"<b>‘≥’(최소) "+mins.length+"개 지역: "+esc(whyTxt)+" 그 이전 주와 이어지는지 확인할 수 없습니다. 실제 연속 기간은 더 길 수 있습니다.</b> ":"‘≥’는 이전 흐름을 확인할 수 없는 최소 주수. ")+(dag?"† "+esc(gapNoteAt(e))+". ":"")+" 4·13·52주는 실제 날짜 기준 28·91·364일 전 관측과 비교하며, 그날 자료가 없으면 결측(–)입니다. 연초 이후는 전년도 마지막 관측 지수 기준. 고점 대비는 기준일까지 공표된 지수 최고값 대비 변화율이며 개별 아파트 최고 거래가 대비 하락률이 아닙니다. 열 제목을 누르면 정렬이 바뀝니다.";
}

// ---------- 열지도 ----------
var HSTEPS=[0.05,0.1,0.2,0.3]; // 단계 경계(%)
var UPC=["#FBE3E3","#F5B9B9","#EC8585","#DC4C4C","#B42323"], DNC=["#E1ECFB","#B7D0F4","#82AEEB","#4A84DA","#2458AD"];
function hcolor(v){if(!valid(v)) return null; var a=Math.abs(+v.toFixed(2)); if(a===0) return "#E9EBEE"; var k=0; while(k<HSTEPS.length&&a>HSTEPS[k]) k++; return v>0?UPC[k]:DNC[k];}
function renderHeat(){
  var mob=window.innerWidth<760, NW=mob?26:52;
  var e=range()[1], cols=[]; for(var k=NW-1;k>=0;k--) cols.push(DAY[e]-7*k);
  var rs=ORDER.filter(function(r){return S.hs==="all"?true:(S.hs==="sel"?S.sel.indexOf(r.k)>=0:(S.hs==="capital"?(r.g==="capital"):(r.g===S.hs)));});
  if(S.hs==="seoul") rs=[RK.SEOUL].concat(rs);
  if(S.hs==="capital") rs=[RK.CAP,RK.GG,RK.IC].concat(rs);
  var el=$("heat"); el.style.gridTemplateColumns=mob?"56px repeat(26,minmax(9px,1fr))":"minmax(96px,140px) repeat(52,minmax(9px,1fr))"; el.style.minWidth=mob?"0":"720px";
  var h=['<div class="hx"></div>'];
  cols.forEach(function(dn,ci){var ds=fromDay(dn); var prev=ci?fromDay(cols[ci-1]):""; var chgM=(ci===0||ds.slice(5,7)!==prev.slice(5,7)); var lab=chgM&&(!mob||(+ds.slice(5,7))%2===1||ci===0)?(((ci===0||ds.slice(0,4)!==prev.slice(0,4)))?ds.slice(2,4)+"."+ds.slice(5,7):ds.slice(5,7)):""; var gi0=DAYIDX.get(dn); var dg=gi0!==undefined&&POSTGAP[gi0]; h.push('<div class="hx'+(dg?' hdag':'')+'"'+(dg?' title="'+esc(gapNoteAt(gi0))+'"':'')+'>'+(dg?'<b>†</b>':'')+lab+'</div>');});
  var lastG=null;
  rs.forEach(function(r){
    if(S.hs==="all"&&r.g!==lastG){lastG=r.g; h.push('<div class="hn grp" style="grid-column:1/-1">'+GROUPS.filter(function(g){return g[0]===r.g;})[0][1]+(r.g==="seoul"?" · 평균가격 높은 순":"")+'</div>');}
    h.push('<div class="hn" data-k="'+r.k+'" title="'+esc(r.path)+'">'+esc(r.n)+'</div>');
    cols.forEach(function(dn){var i=DAYIDX.get(dn); var v=i===undefined?NaN:r.pr[i]; var c=hcolor(v); var sel=S.hcell&&S.hcell.k===r.k&&S.hcell.d===dn; var dg=i!==undefined&&POSTGAP[i]&&c;
      h.push('<div class="hc'+(c?'':' miss')+(sel?' sel':'')+(dg?' dag':'')+'" data-k="'+r.k+'" data-d="'+dn+'"'+(c?' style="background:'+c+'"':'')+'>'+(dg?'†':'')+'</div>');});
  });
  el.innerHTML=h.join("");
  [].forEach.call($("heatScope").children,function(b){b.classList.toggle("on",b.dataset.s===S.hs);});
  $("heatHint").textContent=fromDay(cols[0])+" ~ "+fromDay(cols[NW-1])+" (선택 종료일 기준 최근 "+NW+"주"+(mob?" · 모바일은 26주, 넓은 화면에서 52주":"")+")";
  var lg=[['상승 >0.30%',UPC[4]],['0.20~0.30',UPC[3]],['0.10~0.20',UPC[2]],['0.05~0.10',UPC[1]],['0.01~0.05',UPC[0]],['보합 0.00',"#E9EBEE"],['−0.01~−0.05',DNC[0]],['−0.05~−0.10',DNC[1]],['−0.10~−0.20',DNC[2]],['−0.20~−0.30',DNC[3]],['하락 <−0.30%',DNC[4]]];
  $("hlegend").innerHTML=lg.map(function(x){return '<span><span class="sw" style="background:'+x[1]+'"></span>'+x[0]+'</span>';}).join("")+'<span><span class="sw" style="background:repeating-linear-gradient(45deg,#E3E6EA 0 3px,#fff 3px 6px);border:1px solid #E3E6EA"></span>결측(공표 전·원자료 누락 주)</span><span><b>†</b> 누락 주 직후: 공식 상승률이 2주간 변화</span>';
  showHInfo();
}
function showHInfo(c){
  c=c||S.hcell; if(!c){$("hinfo").innerHTML="셀을 선택(또는 커서 이동)하면 지역·기준일·공식 주간 상승률이 표시됩니다. 행 이름을 누르면 그 지역이 차트에 추가됩니다."; return;}
  var r=RK[c.k], i=DAYIDX.get(c.d), v=i===undefined?NaN:r.pr[i];
  var st=i===undefined?null:streakAt(r,i);
  $("hinfo").innerHTML='<b>'+esc(r.n)+'</b><span>기준일 '+fromDay(c.d)+'</span><span>공식 주간 상승률 <b class="'+cls(v)+'">'+(i===undefined?"결측(원자료 누락 주·미공표)":(valid(v)?fp(v)+(POSTGAP[i]?"†":""):"결측(공표 전)"))+'</b></span>'+(st?'<span class="na">'+streakText(st)+'</span>':'')+(i!==undefined&&POSTGAP[i]&&valid(v)?'<span class="na">'+esc(gapNoteAt(i))+'</span>':'');
}

// ---------- 문서 ----------
function renderDocs(){
  var w=D.weekly, m=D.monthly;
  $("docs").innerHTML=
  '<h3>출처</h3><ul>'+
  '<li>주간: 한국부동산원 R-ONE ‘'+esc(w.name||"(주) 매매가격지수")+'’(통계표 '+w.statbl+', 전국주택가격동향조사 주간아파트동향) — <a href="https://www.reb.or.kr/r-one/portal/stat/easyStatPage/T244183132827305.do" target="_blank" rel="noopener">R-ONE 통계표</a></li>'+
  '<li>월간: 한국부동산원 R-ONE ‘'+esc(m.name||"(월) 평균매매가격_아파트")+'’(통계표 '+m.statbl+', 단위 '+esc(m.unit)+') — <a href="https://www.reb.or.kr/r-one/portal/stat/easyStatPage/A_2024_00060.do" target="_blank" rel="noopener">R-ONE 통계표</a></li>'+
  '<li>조사 방법: <a href="https://www.reb.or.kr/reb/cm/cntnts/cntntsView.do?cntntsId=1033&mi=10333" target="_blank" rel="noopener">전국주택가격동향조사 안내</a></li></ul>'+
  (RATES?'<h3>금리 보조지표 (한국은행 ECOS)</h3><ul>'+RORDER.filter(function(k){return RATES.series[k];}).map(function(k){var x=RATES.series[k]; return '<li><b>'+esc(x.name)+'</b>: '+esc(x.detail)+' · 통계표 '+esc(x.stat)+' 항목 '+esc(x.item)+' ('+esc(x.item_name||"")+') · 월 '+x.first+'~'+x.last+(x.daily_last?" · 일별 결정일 계단 ~"+x.daily_last:"")+'</li>';}).join("")+
  '<li>수집 '+esc(RATES.fetched_at||"")+' · 금리 기준일은 가격 통계 기준일과 별도로 갱신됩니다(월 자료 최신 '+esc(RATES.rates_last||"")+(RATES.series.base&&RATES.series.base.daily_last?", 기준금리 일별 최신 "+RATES.series.base.daily_last:"")+'). 환경변수 ECOS_KEY가 있으면 그 키를, 없으면 공개 sample 키를 씁니다.</li>'+
  '<li>기준금리는 ECOS 일 주기(722Y001)의 <b>실제 결정일</b>에 계단으로 그립니다. 월 주기 값만 있으면 월 대표값으로 표시하고 그렇게 밝힙니다. 주담대·국고채는 월 자료입니다.</li>'+
  '<li><b>인상기·동결 음영</b>은 위 가격 차트(선 뒤)와 금리 패널에 같은 구간을 표시합니다. 기준금리 인상기: 첫 인상 결정일~마지막 인상 결정일(더 진한 회색). 동결(긴축 유지): 그 다음날~첫 인하 결정 전날(더 연한 회색). 시장금리 상승기는 근사치(6개월 변화로 찾은 뒤 국소 저점·고점에 맞춤, 짧은 구간 제외). 음영은 선택한 금리와 시차 설정을 따릅니다.</li>'+
  '<li>상관(피어슨·스피어만)은 참고용이며 인과가 아닙니다. 월별 52주 변화율의 자기상관이 커 유효표본은 적고, 24개월 블록 부트스트랩 95% 구간은 0을 포함하는 경우가 많아 통계적으로 유의하다고 보지 않습니다. 기본 표시를 기준금리로 둔 이유는 정책금리여서이지, 상관 크기 때문이 아닙니다.</li></ul>':'')+
  '<h3>날짜 구분</h3><ul><li>통계 기준일(조사 기준 주): '+w.first+' ~ '+w.last+' · '+w.count+'개 관측일</li><li>발표일: R-ONE 공표일정상 주간은 매주 목요일(최신분 '+(w.scheduled_release||"–")+' 예정일), 월간은 익월 15일경. 개별 발표 시각은 수집하지 않았습니다.</li><li>자료 수집일(이 파일에 반영한 시각): '+esc(D.fetched_at||"–")+' · 파일 생성 '+esc(D.built_at||"–")+'</li></ul>'+
  '<h3>지수 기준</h3><ul><li>'+esc(w.base||"")+'. 최신 공식 파일의 전체 시계열을 통째로 사용하며, 다른 기준시점 자료를 이어 붙이지 않습니다.</li><li>원자료 누락 주: '+(w.gaps||[]).map(function(g){return g[0]+"→"+g[1];}).join(", ")+' (그 사이 주는 공표되지 않음). 누락 주 직후의 공식 주간 상승률은 직전 관측일 대비 값입니다.</li></ul>'+
  '<h3>계산 방법</h3><ul><li>주간 상승률 = 공식 ‘전기대비증감률’ 그대로(R-ONE 표시값, 소수 둘째 자리). 각 지역 첫 관측일은 비교 대상이 없어 결측.</li><li>누적 = 지수(t) ÷ 시작 관측일 지수 − 1. 주간 상승률을 더하지 않습니다. 시작 관측일은 ‘선택 시작일과 같거나 그 이전의 가장 가까운 관측일’, 종료는 ‘종료일과 같거나 그 이전의 관측일’.</li><li>1·3·6개월, 1·3·5년은 달력 기준(종료일에서 N개월 전). 4·13·52주 지표는 정확히 28·91·364일 전 관측과 비교(행 수로 찾지 않음), 그날 자료가 없으면 결측.</li><li>연초 이후 = 전년도 마지막 관측일 지수 기준.</li><li>지수는 R-ONE 원정밀도 값을 소수 넷째 자리까지 저장해 계산합니다. 공식 발표 누적 변동률은 반올림된 주간 변동률이나 다른 정밀도의 지수로 계산될 수 있어 소수 둘째 자리에서 차이가 날 수 있습니다.</li><li>서울 전체는 공식 서울 지수이며 25개 구 평균이 아닙니다. 주간 매매가격지수·월간 평균매매가격·실거래가격지수는 서로 다른 지표이며, 이 대시보드는 실거래가격지수를 쓰지 않습니다.</li></ul>'+
  '<h3>지역 범위</h3><ul>'+R.filter(function(r){return r.note;}).map(function(r){return '<li><b>'+esc(r.n)+'</b>: '+esc(r.note)+'</li>';}).join("")+'<li>요청 범위 55개에 더해 공식 권역 지수인 서울 강북지역·강남지역 2개를 비교 기준으로 추가했습니다(서울 내부 흐름 비교용).</li></ul>'+
  '<h3>수동 갱신 절차</h3><ul><li>① R-ONE에서 ‘(주) 매매가격지수’ → 주기 ‘주’, 기간 전체, 지역 선택, 증감분석에서 ‘원자료’+‘전기대비증감률’ 선택 → CSV 다운로드.</li><li>② 위 ‘공식 주간 지수 CSV 불러오기’로 선택. <b>전부 통과해야만 반영</b>합니다: 대시보드 57개 지역이 모두 있어야 하고, 숫자가 아닌 칸(N/A·abc·1e999 등)·잘린 파일·중복 날짜·미래 기준일·지수와 증감률 불일치가 하나라도 있으면 전체를 거부하고 기존 자료를 그대로 둡니다. 기준시점이 바뀐 일부 기간 파일도 거부합니다(전체 시계열 파일 필요).</li><li>통과하면 ‘N개 지역, M건 변경’ 확인 후 [반영]을 눌러야 적용됩니다. 파일 지수가 소수 둘째 자리여도 반올림이 같은 기존 값(소수 넷째 자리)은 덮어쓰지 않습니다. 반영한 자료는 이 브라우저에 저장되어 새로고침해도 유지되며, 파일 내장 자료가 더 새로 바뀌면 저장 자료는 쓰지 않고 안내합니다.</li><li>③ 평균가격도 ‘(월) 평균매매가격_아파트’ CSV로 같은 방식으로 반영.</li><li>④ ‘현재 자료로 대시보드 파일 저장’으로 새 HTML을 저장. 이미 내려받은 다른 사본은 자동으로 바뀌지 않습니다.</li></ul>';
  $("foot").innerHTML="데이터: 한국부동산원 R-ONE 공식 통계. 이 파일은 인터넷 연결 없이 작동합니다(Pretendard 글꼴 내장, SIL OFL 1.1). 콘텐츠 해시 "+esc(D.content_hash||"–")+".";
  $("storeInfo").textContent=SOURCE==="local"?"현재: 브라우저에 저장된 불러온 자료 사용 중.":"현재: 파일에 내장된 자료 사용 중.";
  $("bRevert").style.display=SOURCE==="local"?"":"none";
}

// ---------- CSV ----------
function decodeBytes(buf){
  var u8=new Uint8Array(buf), t;
  if(u8[0]===0xEF&&u8[1]===0xBB&&u8[2]===0xBF) return {text:new TextDecoder("utf-8").decode(u8.subarray(3)),enc:"UTF-8(BOM)"};
  if(u8[0]===0xFF&&u8[1]===0xFE) return {text:new TextDecoder("utf-16le").decode(u8.subarray(2)),enc:"UTF-16LE"};
  try{t=new TextDecoder("utf-8",{fatal:true}).decode(u8); return {text:t,enc:"UTF-8"};}catch(e){}
  try{return {text:new TextDecoder("euc-kr").decode(u8),enc:"EUC-KR/CP949"};}catch(e){throw new Error("파일 인코딩을 읽을 수 없습니다.");}
}
function parseCSV(text){
  var rows=[],row=[],f="",q=false,i=0,c, sep=",";
  var firstLine=text.split(/\r?\n/,1)[0]; if(firstLine.split("\t").length>firstLine.split(",").length) sep="\t";
  for(;i<text.length;i++){c=text[i];
    if(q){ if(c==='"'){ if(text[i+1]==='"'){f+='"';i++;} else q=false; } else f+=c; }
    else if(c==='"') q=true; else if(c===sep){row.push(f);f="";} else if(c==="\n"){row.push(f);rows.push(row);row=[];f="";} else if(c!=="\r") f+=c;}
  if(f!==""||row.length){row.push(f);rows.push(row);}
  return rows.map(function(r){return r.map(function(x){return x.trim();});});
}
function parseDate(s){s=(s||"").replace(/\s/g,""); var m=s.match(/^(\d{4})[-./년](\d{1,2})[-./월](\d{1,2})일?$/); if(m) return m[1]+"-"+("0"+m[2]).slice(-2)+"-"+("0"+m[3]).slice(-2); m=s.match(/^(\d{4})(\d{2})(\d{2})$/); if(m) return m[1]+"-"+m[2]+"-"+m[3]; return null;}
function parseMonth(s){s=(s||"").replace(/\s/g,""); var m=s.match(/^(\d{4})[-./년](\d{1,2})월?$/); if(m) return m[1]+("0"+m[2]).slice(-2); m=s.match(/^(\d{4})(\d{2})$/); if(m&&+m[2]>=1&&+m[2]<=12) return m[1]+m[2]; return null;}
function numv(s){if(s==null) return NaN; s=String(s).replace(/,/g,"").trim(); if(s===""||s==="-"||s==="..") return NaN; var v=Number(s); return isFinite(v)?v:NaN;}
// 엄격한 숫자 판정: 빈칸·'-'만 결측으로 인정, 그 밖의 문자(N/A, abc, --, 1e999 등)는 오류
function strictNum(s){s=String(s==null?"":s).replace(/,/g,"").trim(); if(s===""||s==="-") return {ok:true,v:NaN,dp:0};
  if(!/^[+-]?(\d+(\.\d*)?|\.\d+)$/.test(s)) return {ok:false,raw:s}; var v=Number(s); if(!isFinite(v)) return {ok:false,raw:s};
  var p=s.indexOf("."); return {ok:true,v:v,dp:p<0?0:s.length-p-1};}
var TOPNORM=function(s){return s.replace(/특별자치시|특별자치도|특별시|광역시|도$/,"").replace(/^전남광주통합/,"");};
function normPath(arr){var out=[]; arr.forEach(function(x){x=TOPNORM(String(x).replace(/\s+/g,"")); if(x&&out[out.length-1]!==x) out.push(x);}); return out;}
function matchRegion(cates){
  // R-ONE CSV의 지역 열(CATE1~n, 하위가 없으면 같은 이름 반복)을 대시보드 지역 경로와 정확히 비교
  var cs=normPath(cates.filter(Boolean)); if(!cs.length) return null;
  var key=cs.join(">");
  var hit=R.filter(function(r){return normPath(r.path.split(" › ")).join(">")===key;});
  if(hit.length===1) return hit[0];
  if(cs.length===1){ // 지역명만 있는 단순 파일: 이름이 유일할 때만 인정
    hit=R.filter(function(r){var p=normPath(r.path.split(" › ")); return p[p.length-1]===cs[0]||TOPNORM(r.n.replace(/\s+/g,""))===cs[0];});
    if(hit.length===1) return hit[0];
  }
  return null;
}
// 표 형태(행=지역, 열=날짜[×항목]) 또는 전치(행=날짜) 모두 처리. 셀 하나라도 숫자가 아니면 bad에 기록
function readTable(rows, isMonthly){
  var dateRow=-1, best=0, pd=isMonthly?parseMonth:parseDate;
  for(var i=0;i<Math.min(rows.length,15);i++){var c=rows[i].filter(function(x){return pd(x);}).length; if(c>best){best=c;dateRow=i;}}
  var colDates=best>=1?rows[dateRow].map(pd):null;
  var firstColDates=rows.filter(function(r){return pd(r[0]||"");}).length;
  if(colDates&&best>=firstColDates){ // 날짜가 열에 있음
    var first=colDates.findIndex(function(x){return !!x;});
    var itemRow=-1; for(var j=dateRow+1;j<Math.min(rows.length,dateRow+4);j++){ if(rows[j].slice(first).some(function(x){return /증감률|원자료|지수|가격/.test(x);})) {itemRow=j;} else break; }
    var dataStart=(itemRow>=0?itemRow:dateRow)+1;
    if(!rows.slice(dataStart).some(function(r){return r.some(function(x){return x;});})) throw new Error("자료 행이 없습니다(머리행만 있는 파일).");
    var ncols=rows[dateRow].length; while(ncols>first&&!rows[dateRow][ncols-1]) ncols--;
    var cd=[], last=null; for(var c=0;c<ncols;c++){ if(c<first){cd.push(null);continue;} if(colDates[c]) last=colDates[c]; cd.push(last); }
    var kind=[], seen={}; for(c=0;c<cd.length;c++){var it=itemRow>=0?(rows[itemRow][c]||""):""; var kd=/전기대비증감률/.test(it)?"pr":(/증감|전년말/.test(it)?"skip":"od"); kind.push(kd);
      if(cd[c]&&kd!=="skip"){var sk=cd[c]+"|"+kd; if(seen[sk]) throw new Error("같은 날짜("+cd[c]+")의 "+(kd==="pr"?"증감률":"지수")+" 열이 두 번 있습니다. 날짜 머리행이 잘못된 파일입니다."); seen[sk]=1;}}
    var out=[], prevC=[];
    for(var r=dataStart;r<rows.length;r++){var row=rows[r]; if(!row.length||row.every(function(x){return !x;})) continue;
      var cc=row.slice(0,first).map(function(x,ii){return x||prevC[ii]||"";}); prevC=cc;
      var cates=cc.filter(function(x){return x&&!/^\d+$/.test(x)&&x!=="No";});
      var vals=[], bad=[]; for(c=first;c<ncols;c++){ if(cd[c]&&kind[c]!=="skip"){ var sv=strictNum(row[c]); if(!sv.ok) bad.push({d:cd[c],raw:sv.raw}); vals.push({d:cd[c],k:kind[c],v:sv.ok?sv.v:NaN,dp:sv.dp||0}); } }
      out.push({cates:cates,vals:vals,bad:bad,short:row.length<ncols,line:r+1});}
    return {rows:out,orient:"wide",dates:cd.filter(Boolean)};
  } else if(firstColDates>0){ // 날짜가 행에 있음
    var hdrEnd=rows.findIndex(function(r){return pd(r[0]||"");});
    var ncol=Math.max.apply(null,rows.slice(0,hdrEnd).map(function(r){return r.length;}));
    var cols=[]; for(var c2=1;c2<ncol;c2++){var path=[],it=""; for(var h=0;h<hdrEnd;h++){var x=rows[h][c2]||""; if(!x){for(var b=c2-1;b>=1;b--){if(rows[h][b]){x=rows[h][b];break;}}} if(/증감률|원자료|지수|가격|천원/.test(x)) it=x; else if(x) path.push(x);} cols.push({path:path,k:/전기대비증감률/.test(it)?"pr":(/증감|전년말/.test(it)?"skip":"od")});}
    var seenD={}; for(var r3=hdrEnd;r3<rows.length;r3++){var d3=pd(rows[r3][0]||""); if(!d3) continue; if(seenD[d3]) throw new Error("같은 날짜("+d3+") 행이 두 번 있습니다."); seenD[d3]=1;}
    var map={}; cols.forEach(function(cinfo,ci){var key=cinfo.path.join(">"); (map[key]=map[key]||{cates:cinfo.path,vals:[],bad:[],short:false}); for(var r=hdrEnd;r<rows.length;r++){var row=rows[r]; if(!row.length||row.every(function(x){return !x;})) continue; var d=pd(row[0]||""); if(!d) continue; if(row.length<ncol) map[key].short=true; if(cinfo.k!=="skip"){var sv=strictNum(row[ci+1]); if(!sv.ok) map[key].bad.push({d:d,raw:sv.raw}); map[key].vals.push({d:d,k:cinfo.k,v:sv.ok?sv.v:NaN,dp:sv.dp||0});}}});
    return {rows:Object.keys(map).map(function(k){return map[k];}),orient:"long"};
  }
  throw new Error("날짜 머리행을 찾지 못했습니다. R-ONE에서 받은 원본 CSV인지 확인해 주세요.");
}
function todayKST(){return new Date(Date.now()+9*3600e3).toISOString().slice(0,10);}
function listNames(a,n){n=n||6; return a.slice(0,n).join(", ")+(a.length>n?" 외 "+(a.length-n)+"개":"");}
// 반올림 일치: 파일 값이 기존(고정밀) 값을 파일 자릿수로 반올림한 것과 같으면 '같은 값'으로 보고 기존 정밀도를 유지
function sameRounded(oldv,newv,dp){return valid(oldv)&&Math.abs(oldv-newv)<=0.5*Math.pow(10,-dp)+1e-9;}
// ----- 주간: 전부 검증을 통과해야만 반영(하나라도 문제가 있으면 전체 거부) -----
function importWeekly(text){
  var t=readTable(parseCSV(text),false), matched={}, unmatched=[], dup=[];
  t.rows.forEach(function(x){var r=matchRegion(x.cates); if(!r){unmatched.push(x); return;} if(matched[r.k]){dup.push(r.n); return;} matched[r.k]=x;});
  var keys=Object.keys(matched);
  if(!keys.length) throw new Error("대시보드 지역과 일치하는 행이 없습니다. (예: "+unmatched.slice(0,3).map(function(x){return x.cates.join(">");}).join(", ")+")");
  if(dup.length) throw new Error("같은 지역 행이 두 번 이상 있습니다: "+listNames(dup)+".");
  var shortRows=t.rows.filter(function(x){return x.short;});
  if(shortRows.length) throw new Error("파일이 중간에 잘려 자료를 모두 읽지 못했습니다("+shortRows.length+"개 행의 열 수 부족, 예: "+(shortRows[0].line?shortRows[0].line+"번째 줄 ":"")+shortRows[0].cates.join(" ")+"). 다시 내려받아 주세요.");
  var miss=R.filter(function(r){return !matched[r.k];}).map(function(r){return r.n;});
  if(miss.length) throw new Error("지역이 부족합니다: 대시보드 "+R.length+"개 지역 중 "+keys.length+"개만 있습니다. 빠진 지역: "+listNames(miss,8)+". 모든 지역을 선택해 다시 받아 주세요.");
  var badCells=[]; keys.forEach(function(k){matched[k].bad.forEach(function(b){badCells.push(RK[k].n+" "+b.d+" ‘"+b.raw+"’");});});
  if(badCells.length) throw new Error("숫자가 아닌 값 "+badCells.length+"개: "+listNames(badCells,4)+". 원본 그대로의 파일만 반영합니다.");
  var nd={}; keys.forEach(function(k){matched[k].vals.forEach(function(v){nd[v.d]=1;});}); nd=Object.keys(nd).sort();
  if(!nd.length) throw new Error("날짜 열이 없습니다.");
  nd.forEach(function(d){if(new Date(d+"T00:00:00Z").getUTCDay()!==1) throw new Error("주간 기준일이 월요일이 아닌 날짜가 있습니다: "+d+" (주간 지수 파일이 맞는지 확인)");});
  var tk=todayKST(); var fut=nd.filter(function(d){return d>tk;}); if(fut.length) throw new Error("아직 오지 않은 기준일이 있습니다: "+fut.join(", ")+" (오늘 "+tk+"). 공식 파일이 아닌 것으로 보여 반영하지 않았습니다.");
  var hasPR=keys.every(function(k){return matched[k].vals.some(function(v){return v.k==="pr";});});
  var hasOD=keys.every(function(k){return matched[k].vals.some(function(v){return v.k==="od"&&valid(v.v);});});
  if(!hasOD) throw new Error("일부 지역에 지수(원자료) 값이 없습니다. 증감분석에서 ‘원자료’를 포함해 받아 주세요.");
  // 지역별 시계열 검사: 범위, 중간 결측, 지수↔증감률 일치
  var probs=[];
  keys.forEach(function(k){var vs=matched[k].vals, od={}, pr={}, dpm={}; vs.forEach(function(v){if(v.k==="od"){od[v.d]=v.v; dpm[v.d]=v.dp;} else pr[v.d]=v.v;});
    var seen=false, prevD=null;
    nd.forEach(function(d){var o=od[d]; if(o===undefined) return;
      if(!valid(o)){ if(seen) probs.push(RK[k].n+" "+d+" 지수 빈칸(중간 결측)"); return; }
      if(o<10||o>500) probs.push(RK[k].n+" "+d+" 지수 "+o+"(범위 밖)");
      var p=pr[d]; if(valid(p)&&Math.abs(p)>=30) probs.push(RK[k].n+" "+d+" 증감률 "+p+"%(범위 밖)");
      if(prevD&&valid(p)&&dayNum(d)-dayNum(prevD)===7){var calc=(o/od[prevD]-1)*100; var tol=0.006+100*Math.pow(10,-Math.min(dpm[d],dpm[prevD]))/o; if(Math.abs(calc-p)>tol) probs.push(RK[k].n+" "+d+" 지수 변화 "+calc.toFixed(3)+"% ≠ 증감률 "+p+"%");}
      seen=true; prevD=d;});
  });
  if(probs.length) throw new Error("값 검증 실패 "+probs.length+"건: "+listNames(probs,3)+". 반영하지 않았습니다.");
  // 기준시점 확인
  // 겹치는 날짜 대부분의 지수가 달라졌으면 기준시점 개편, 일부만 다르면 '수정(개정)'으로 봄
  var overlapDiff=0, overlapN=0, diffN=0, revMax=0;
  keys.forEach(function(k){var r=RK[k]; matched[k].vals.forEach(function(v){ if(v.k!=="od"||!valid(v.v)) return; var i=DAYIDX.get(dayNum(v.d)); if(i===undefined||!valid(r.idx[i])) return; overlapN++; var df=Math.abs(r.idx[i]-v.v); overlapDiff=Math.max(overlapDiff,df); if(df>0.011){diffN++;}});});
  var full=nd[0]<=D.dates[0];
  var rebased=overlapN>0&&diffN>overlapN*0.5;
  if(!rebased&&diffN){ var big=[]; keys.forEach(function(k){var r=RK[k]; matched[k].vals.forEach(function(v){ if(v.k!=="od"||!valid(v.v)) return; var i=DAYIDX.get(dayNum(v.d)); if(i===undefined||!valid(r.idx[i])) return; var df=Math.abs(r.idx[i]-v.v); if(df>0.011) revMax=Math.max(revMax,df); if(df>3) big.push(r.n+" "+v.d+" "+r.idx[i].toFixed(2)+"→"+v.v);});});
    if(big.length) throw new Error("기존 지수와 차이가 비정상적으로 큰 값 "+big.length+"건: "+listNames(big,3)+". 공식 개정으로 보기 어려워 반영하지 않았습니다."); }
  if(overlapN===0&&!full) throw new Error("기존 자료와 겹치는 날짜가 없고 전체 시계열도 아니어서 기준시점을 확인할 수 없습니다. 전체 기간 파일을 받아 주세요.");
  if(rebased&&!full) throw new Error("겹치는 날짜의 지수가 기존 자료와 최대 "+overlapDiff.toFixed(3)+" 차이 납니다. 지수 기준시점이 바뀐 것으로 보이며, 일부 기간만으로는 이어 붙일 수 없습니다. 전체 기간(2012-05-07~) 파일을 받아 주세요.");
  // 새 날짜축: 기준이 같으면 기존 자료 위에 덧붙임(기존 고정밀 값 유지), 기준이 바뀐 전체 파일이면 통째로 교체
  var all={}; if(!rebased) D.dates.forEach(function(d){all[d]=1;}); nd.forEach(function(d){all[d]=1;});
  var dates=Object.keys(all).sort(); var di={}; dates.forEach(function(d,i){di[d]=i;});
  var ndSet={}; nd.forEach(function(d){ndSet[d]=1;});
  var regions=[], prComputed=0, ch={add:0,rev:0,same:0,keep:0}, newDates=nd.filter(function(d){return !DAYIDX.has(dayNum(d));});
  R.forEach(function(r){
    var idx=new Array(dates.length).fill(NaN), pr=new Array(dates.length).fill(NaN), x=matched[r.k];
    if(!rebased){ for(var i=0;i<N;i++){var j=di[D.dates[i]]; idx[j]=r.idx[i]; pr[j]=r.pr[i];} }
    x.vals.forEach(function(v){var j=di[v.d]; if(j===undefined) return; var oi=DAYIDX.get(dayNum(v.d)); var old=(rebased||oi===undefined)?NaN:(v.k==="od"?r.idx[oi]:r.pr[oi]);
      if(!valid(v.v)){ if(rebased){ if(v.k==="od") idx[j]=NaN; else pr[j]=NaN; } return; }
      if(!rebased&&sameRounded(old,v.v,v.k==="od"?v.dp:2)){ if(Math.abs(old-v.v)>1e-9) ch.keep++; return; }
      if(v.k==="od") idx[j]=v.v; else pr[j]=v.v; });
    var prev=-1; for(var k=0;k<dates.length;k++){ if(!valid(idx[k])){prev=-1; pr[k]=NaN; continue;} if(prev<0) pr[k]=NaN; else if(!valid(pr[k])){ pr[k]=Math.round((idx[k]/idx[prev]-1)*1e4+1e-9)/100; prComputed++; } prev=k; }
    // 최종 결과를 기존 자료와 비교해 변경 건수 집계
    for(var q=0;q<dates.length;q++){var oi2=DAYIDX.get(dayNum(dates[q])); var pairs=[[idx[q],oi2===undefined?NaN:r.idx[oi2]],[pr[q],oi2===undefined?NaN:r.pr[oi2]]];
      pairs.forEach(function(pq){var nv=pq[0], ov=pq[1]; if(!valid(nv)&&!valid(ov)) return; if(valid(nv)&&valid(ov)&&Math.abs(nv-ov)<1e-9){if(ndSet[dates[q]]) ch.same++; return;} if(oi2===undefined||!valid(ov)) ch.add++; else ch.rev++;});}
    var f=idx.findIndex(valid); if(f<0) f=dates.length-1;
    var enc_i=[], enc_p=[], last=0; for(var k2=f;k2<dates.length;k2++){ if(valid(idx[k2])){var iv=Math.round(idx[k2]*1e4); enc_i.push(String(iv-last)); last=iv;} else enc_i.push(""); enc_p.push(valid(pr[k2])?String(Math.round(pr[k2]*100)):""); }
    regions.push({k:r.k,n:r.n,g:r.g,path:r.path,f:f,i:enc_i.join(","),p:enc_p.join(","),price:r.price,pm:r.pm,note:r.note,added:r.added});
  });
  var changes=ch.add+ch.rev;
  var gaps=[]; for(var g=1;g<dates.length;g++) if(dayNum(dates[g])-dayNum(dates[g-1])!==7) gaps.push([dates[g-1],dates[g]]);
  var nd2=JSON.parse(JSON.stringify(D)); nd2.dates=dates; nd2.regions=regions;
  nd2.weekly=Object.assign({},D.weekly,{first:dates[0],last:dates[dates.length-1],count:dates.length,gaps:gaps,scheduled_release:fromDay(dayNum(dates[dates.length-1])+3)});
  if(rebased) nd2.weekly.base="기준시점 변경됨(불러온 파일 기준) — 이전 표기: "+(D.weekly.base||"");
  nd2.fetched_at=new Date(Date.now()+9*3600e3).toISOString().slice(0,19)+"+09:00 (CSV 수동 반영)"; nd2.content_hash="manual-"+Date.now().toString(36);
  var minDp=99; keys.forEach(function(k){matched[k].vals.forEach(function(v){if(v.k==="od"&&valid(v.v)&&v.dp<minDp) minDp=v.dp;});});
  return {data:nd2,changes:changes,nreg:keys.length,
    summary:keys.length+"개 지역, "+changes+"건 변경",
    info:"날짜 "+nd[0]+"~"+nd[nd.length-1]+" ("+nd.length+"개) · "+(rebased?"지수 기준시점이 바뀐 전체 시계열로 교체":("새 기준일 "+newDates.length+"개"+(newDates.length?"("+listNames(newDates,3)+")":"")+" · 기존 값 수정 "+ch.rev+"건"+(ch.rev&&revMax?"(지수 최대 차이 "+revMax.toFixed(2)+")":"")+" · 파일 범위 안 동일 값 "+ch.same+"건"))+
      (ch.keep?" · 파일 지수가 소수 "+minDp+"자리여서 반올림이 같은 기존 값 "+ch.keep+"건은 기존 정밀도(소수 넷째 자리) 유지":"")+
      (newDates.length&&minDp<4?" · 새 기준일 지수는 파일 정밀도(소수 "+minDp+"자리)":"")+
      (hasPR?" · 공식 전기대비증감률 사용":" · 파일에 증감률이 없어 지수로 계산")+
      (unmatched.length?" · 대시보드 범위 밖 행 "+unmatched.length+"개 무시":"")};
}
// ----- 월간 평균가격: 현재 평균가격이 있는 모든 지역이 최신월 숫자를 가져야 반영 -----
function importMonthly(text){
  var t=readTable(parseCSV(text),true), got={}, dup=[], unmatched=0;
  t.rows.forEach(function(x){var r=matchRegion(x.cates); if(!r){unmatched++; return;} if(got[r.k]){dup.push(r.n); return;} got[r.k]=x;});
  var keys=Object.keys(got); if(!keys.length) throw new Error("대시보드 지역과 일치하는 행이 없습니다.");
  if(dup.length) throw new Error("같은 지역 행이 두 번 이상 있습니다: "+listNames(dup)+".");
  var shortRows=t.rows.filter(function(x){return x.short;}); if(shortRows.length) throw new Error("파일이 중간에 잘려 자료를 모두 읽지 못했습니다("+shortRows.length+"개 행의 열 수 부족).");
  var need=R.filter(function(r){return r.price!=null;});
  var miss=need.filter(function(r){return !got[r.k];}).map(function(r){return r.n;});
  if(miss.length) throw new Error("지역이 부족합니다: 평균가격이 있는 "+need.length+"개 지역 중 "+(need.length-miss.length)+"개만 있습니다. 빠진 지역: "+listNames(miss,8)+".");
  var badCells=[]; keys.forEach(function(k){got[k].bad.forEach(function(b){badCells.push(RK[k].n+" "+b.d+" ‘"+b.raw+"’");});});
  if(badCells.length) throw new Error("숫자가 아닌 값 "+badCells.length+"개: "+listNames(badCells,4)+".");
  var latest=null; keys.forEach(function(k){got[k].vals.forEach(function(v){if(valid(v.v)&&(!latest||v.d>latest)) latest=v.d;});});
  if(!latest) throw new Error("평균가격 값이 없습니다.");
  var tm=todayKST().replace(/-/g,"").slice(0,6); if(latest>tm) throw new Error("아직 오지 않은 기준월("+monthLabel(latest)+")이 있습니다.");
  var noLatest=need.filter(function(r){return !got[r.k].vals.some(function(v){return v.d===latest&&valid(v.v);});}).map(function(r){return r.n;});
  if(noLatest.length) throw new Error(monthLabel(latest)+" 평균가격이 없는 지역: "+listNames(noLatest,8)+". 정렬 기준이 섞이지 않도록 반영하지 않았습니다.");
  var bad=keys.filter(function(k){return got[k].vals.some(function(v){return v.d===latest&&valid(v.v)&&(v.v<10000||v.v>1e8);});});
  if(bad.length) throw new Error("평균가격 값의 범위가 천원 단위로 보기 어렵습니다(예: "+RK[bad[0]].n+"). 단위가 천원인 원본 파일인지 확인해 주세요.");
  if(D.monthly.month&&latest<D.monthly.month) throw new Error("불러온 파일의 최신월("+monthLabel(latest)+")이 현재 기준월("+monthLabel(D.monthly.month)+")보다 이전입니다.");
  var nd2=JSON.parse(JSON.stringify(D)), changes=0;
  nd2.regions.forEach(function(r){var x=got[r.k]; var v=x&&x.vals.filter(function(y){return y.d===latest&&valid(y.v);})[0]; var np=v?Math.round(v.v*10)/10:null; var npm=v?latest:null; if(np!==r.price||npm!==r.pm) changes++; r.price=np; r.pm=npm;});
  nd2.monthly=Object.assign({},D.monthly,{month:latest,month_label:monthLabel(latest)});
  nd2.content_hash="manual-"+Date.now().toString(36);
  return {data:nd2,changes:changes,nreg:keys.length,summary:keys.length+"개 지역, "+changes+"건 변경",info:monthLabel(latest)+" 평균매매가격 · 정렬 기준 갱신"+(unmatched?" · 범위 밖 행 "+unmatched+"개 무시":"")};
}
// ----- 저장(새로고침 후 유지): 어떤 내장 자료 위에 불러왔는지 함께 기록 -----
function persist(data){try{localStorage.setItem(LS_DATA,JSON.stringify({v:2,based_on:EMBED.content_hash,saved_at:todayKST(),data:data})); return true;}catch(e){return false;}}
function handleFile(input,msgEl,fn){
  var f=input.files&&input.files[0]; if(!f) return; msgEl.className="msg"; msgEl.textContent="읽는 중…";
  var rd=new FileReader(); rd.onerror=function(){msgEl.className="msg err"; msgEl.textContent="파일을 읽지 못했습니다. 기존 자료를 유지합니다.";};
  rd.onload=function(){ input.value="";
    var dec, res;
    try{ if(!rd.result||!rd.result.byteLength) throw new Error("빈 파일입니다."); dec=decodeBytes(rd.result); if(/^\s*</.test(dec.text)) throw new Error("CSV가 아니라 웹페이지(HTML)입니다."); res=fn(dec.text); }
    catch(e){ msgEl.className="msg err"; msgEl.textContent="반영하지 않았습니다 — 기존 자료를 유지합니다.\n사유: "+e.message; return; }
    if(!res.changes){ msgEl.className="msg ok"; msgEl.textContent="변경 사항 없음 — 파일 내용이 현재 자료와 같습니다("+res.nreg+"개 지역 확인, "+dec.enc+"). "+res.info; return; }
    msgEl.className="msg confirm"; msgEl.innerHTML='<b>확인: '+esc(res.summary)+'</b>\n'+esc("("+dec.enc+") "+res.info)+'\n<span class="cfrow"><button class="btn primary cfApply">반영</button><button class="btn cfCancel">취소</button></span>';
    msgEl.querySelector(".cfCancel").onclick=function(){msgEl.className="msg"; msgEl.textContent="취소했습니다. 기존 자료를 그대로 둡니다.";};
    msgEl.querySelector(".cfApply").onclick=function(){
      var backup=D, bsrc=SOURCE;
      try{ load(res.data,"local"); assignColors(); renderAll(); }catch(e2){ load(backup,bsrc); assignColors(); renderAll(); msgEl.className="msg err"; msgEl.textContent="반영 중 오류로 되돌렸습니다: "+e2.message; return; }
      var saved=persist(res.data);
      msgEl.className="msg ok"; msgEl.textContent="반영 완료 · "+res.summary+" ("+dec.enc+") · "+res.info+(saved?" · 이 브라우저에 저장되어 새로고침해도 유지됩니다.":" · 브라우저 저장 공간이 부족해 새로고침하면 사라집니다. ‘현재 자료로 대시보드 파일 저장’을 이용하세요.");
      if(!saved){ var b=$("banner"); b.className="banner on warn"; b.innerHTML="불러온 자료를 브라우저에 저장하지 못했습니다. 새로고침 전에 ‘현재 자료로 대시보드 파일 저장’을 눌러 주세요."; }
    };
  };
  rd.readAsArrayBuffer(f);
}
function download(name,content,type){var b=new Blob([content],{type:type}); var a=document.createElement("a"); a.href=URL.createObjectURL(b); a.download=name; document.body.appendChild(a); a.click(); setTimeout(function(){URL.revokeObjectURL(a.href); a.remove();},500);}
function exportCSV(){
  var rg=range(), s=rg[0], e=rg[1], m=S.m;
  var hdr=["날짜"]; S.sel.forEach(function(k){var n=RK[k].n; hdr.push(n+" 지수",n+" 공식 주간 상승률(%)",n+" "+METRICS[m].t+(m==="reb"?"":"(%)"));});
  var lines=[hdr]; for(var i=s;i<=e;i++){var row=[D.dates[i]]; S.sel.forEach(function(k){var r=RK[k], v=metricAt(r,m,i,s); row.push(valid(r.idx[i])?r.idx[i].toFixed(4):"", valid(r.pr[i])?r.pr[i].toFixed(2):"", valid(v)?v.toFixed(m==="reb"?4:4):"");}); lines.push(row);}
  var csv="\uFEFF"+lines.map(function(r){return r.map(function(x){x=String(x); return /[",\n]/.test(x)?'"'+x.replace(/"/g,'""')+'"':x;}).join(",");}).join("\n")+"\n";
  download("아파트지수_"+D.dates[s]+"_"+D.dates[e]+"_"+m+".csv",csv,"text/csv;charset=utf-8");
  $("mSave").className="msg ok"; $("mSave").textContent="CSV 내려받기: "+S.sel.length+"개 지역 × "+(e-s+1)+"개 관측일";
}
function exportMeta(){
  var rg=range(), s=rg[0], e=rg[1], m=S.m;
  var t=["아파트 가격 대시보드 CSV 설명","","출처(주간): 한국부동산원 R-ONE "+(D.weekly.name||"(주) 매매가격지수")+" (통계표 "+D.weekly.statbl+")","지수 기준: "+(D.weekly.base||""),"출처(월간 평균가격): 한국부동산원 R-ONE "+(D.monthly.name||"")+" (통계표 "+D.monthly.statbl+", 단위 "+D.monthly.unit+", 기준월 "+D.monthly.month_label+")",
    "통계 기준일: "+D.weekly.first+" ~ "+D.weekly.last+" ("+D.weekly.count+"개 관측일)","자료 수집: "+D.fetched_at,"선택 기간: "+D.dates[s]+" ~ "+D.dates[e],"선택 지역: "+S.sel.map(function(k){return RK[k].n;}).join(", "),"",
    "열 설명","- 지수: R-ONE 원자료(소수 넷째 자리까지 저장)","- 공식 주간 상승률(%): R-ONE 전기대비증감률 그대로","- "+METRICS[m].t+": "+METRICS[m].d,
    "- 원자료 누락 주(미공표): "+(D.weekly.gaps||[]).map(function(g){return g[0]+"→"+g[1];}).join(", ")+". 누락 주 직후 공식 주간 상승률은 2주간 변화입니다.","- 빈칸 = 결측(공표 전 또는 비교 시점 자료 없음)"];
  download("아파트지수_"+D.dates[s]+"_"+D.dates[e]+"_설명.txt","\uFEFF"+t.join("\r\n")+"\r\n","text/plain;charset=utf-8");
}
function saveDashboard(){
  var json=JSON.stringify(D).replace(/</g,"\\u003c");
  var html=PRISTINE.replace(/(<script id="dashboard-data" type="application\/json">)[\s\S]*?(<\/script>)/,function(_,a,b){return a+json+b;});
  if(html===PRISTINE&&SOURCE==="local"){ $("mSave").className="msg err"; $("mSave").textContent="저장 실패: 데이터 영역을 찾지 못했습니다."; return; }
  download("Seoul_Apartment_Dashboard_"+D.weekly.last+".html",html,"text/html;charset=utf-8");
  $("mSave").className="msg ok"; $("mSave").textContent="주간 "+D.weekly.last+" · 평균가격 "+D.monthly.month_label+" 자료가 들어 있는 대시보드 파일을 저장했습니다. 기존에 내려받은 사본은 바뀌지 않습니다.";
}
function revert(){try{localStorage.removeItem(LS_DATA);}catch(e){} STORE_NOTE=""; load(EMBED,"embed"); assignColors(); renderAll(); $("mSave").className="msg ok"; $("mSave").textContent="파일에 내장된 자료로 되돌렸습니다.";}

// ---------- 전체 렌더 ----------
function fitSide(){var pk=document.querySelector(".picker"), cc=document.querySelector(".chartcard"), sk=$("streak"); if(!pk||!cc) return;
  if(window.innerWidth<=1100){pk.style.height=""; return;} pk.style.height=Math.max(200,cc.offsetHeight-sk.offsetHeight-12)+"px";}
function renderAllLight(){renderKPIs(); renderLegend(); renderChart(); renderRate(); renderDetail(); renderStreak(); renderTable(); renderHeat(); fitSide();}
function renderAll(){ if(S.pin>=N) S.pin=-1; renderStamps(); renderControls(); renderPicker(); renderAllLight(); renderDocs(); }
function bind(){
  $("metricBig").onclick=$("metricSeg").onclick=function(ev){var b=ev.target.closest("button"); if(!b) return; S.m=b.dataset.m; saveUI(); renderControls(); renderLegend(); renderChart(); renderRate(); renderDetail();};
  $("periodSeg").onclick=function(ev){var b=ev.target.closest("button"); if(!b) return; S.p=b.dataset.p; S.cs=S.ce=null; S.dmsg=""; S.pin=-1; saveUI(); renderAll();};
  function onDate(){var a=$("dStart").value, b=$("dEnd").value; if(!a||!b) return;
    if(a>b){ S.dmsg="⚠ 시작일("+a+")이 종료일("+b+")보다 늦습니다. 날짜를 다시 선택해 주세요. (그래프는 이전 기간 그대로)"; $("dateMsg").textContent=S.dmsg; $("dateMsg").style.display=""; return; }
    var w=[]; if(b>D.dates[N-1]) w.push("종료일 "+b+" 이후 자료는 아직 없어 최신 기준일 "+D.dates[N-1]+"까지 표시합니다");
    if(a<D.dates[0]) w.push("시작일 "+a+"은 첫 관측일("+D.dates[0]+") 이전이라 첫 관측일부터 표시합니다");
    if(a>D.dates[N-1]) { S.dmsg="⚠ 시작일 "+a+"은 최신 기준일("+D.dates[N-1]+") 이후입니다. 날짜를 다시 선택해 주세요."; $("dateMsg").textContent=S.dmsg; $("dateMsg").style.display=""; return; }
    S.dmsg=w.length?"ⓘ "+w.join(" · ")+".":""; S.p="custom"; S.cs=a; S.ce=b; S.pin=-1; saveUI(); renderAll();}
  (function fillLag(){ var h="", L; for(L=-12;L<=12;L++){ var lab=L===0?"0개월 (동행)":(L>0?L+"개월 (금리 선행)":(-L)+"개월 (가격 선행)"); h+='<option value="'+L+'">'+lab+"</option>"; } $("rateLag").innerHTML=h; })();
  $("rateOn").onchange=function(){S.rate=this.checked; saveUI(); renderChart(); renderRate(); renderDetail(); fitSide();};
  if($("rateBand")) $("rateBand").onchange=function(){S.rband=this.checked; saveUI(); renderChart(); renderRate();};
  $("rateSeg").onclick=function(ev){var b=ev.target.closest("button"); if(!b||!RATES) return; S.rid=b.dataset.r; saveUI(); renderChart(); renderRate(); renderDetail();};
  $("rateLag").onchange=function(){S.rlag=+this.value; saveUI(); renderChart(); renderRate(); renderDetail();};
  $("optToggle").onclick=function(){S.opt=!S.opt; renderControls();};
  $("tableMore").onclick=function(){S.tall=!S.tall; renderTable();};
  $("bMeta").onclick=exportMeta;
  $("dStart").onchange=onDate; $("dEnd").onchange=onDate;
  $("plist").onclick=function(ev){var b=ev.target.closest(".chip"); if(b) toggleSel(b.dataset.k);};
  $("q").oninput=renderPicker;
  $("legend").onclick=function(ev){var x=ev.target.closest("[data-x]"); if(x){toggleSel(x.dataset.x); return;} var l=ev.target.closest(".lg"); if(l){S.focus=l.dataset.k; saveUI(); renderAllLight();}};
  $("tbl").onclick=function(ev){var th=ev.target.closest("th"); if(th){var k=th.dataset.k; if(S.tk===k) S.td=-S.td; else {S.tk=k; S.td=(k==="name"||k==="peakd")?1:-1;} renderTable(); return;}
    var ck=ev.target.closest("[data-ck]"); if(ck){toggleSel(ck.dataset.ck); return;}
    var tr=ev.target.closest("tr[data-k]"); if(tr){S.focus=tr.dataset.k; saveUI(); renderStreak(); renderTable(); renderLegend(); renderChart(); var sc=$("streak"); if(window.innerWidth<1100) sc.scrollIntoView({behavior:"smooth",block:"center"});}};
  $("tableScope").onclick=function(ev){var b=ev.target.closest("button"); if(!b) return; S.ts=b.dataset.s; saveUI(); renderTable();};
  $("tableReset").onclick=function(){S.tk="price"; S.td=-1; renderTable();};
  $("heatScope").onclick=function(ev){var b=ev.target.closest("button"); if(!b) return; S.hs=b.dataset.s; saveUI(); renderHeat();};
  $("heat").onclick=function(ev){var c=ev.target.closest(".hc"); if(c){S.hcell={k:c.dataset.k,d:+c.dataset.d}; [].forEach.call($("heat").querySelectorAll(".hc.sel"),function(x){x.classList.remove("sel");}); c.classList.add("sel"); S.focus=c.dataset.k; showHInfo(); renderStreak(); return;} var n=ev.target.closest(".hn[data-k]"); if(n&&S.sel.indexOf(n.dataset.k)<0) toggleSel(n.dataset.k); else if(n){S.focus=n.dataset.k; renderAllLight();}};
  $("heat").onmouseover=function(ev){var c=ev.target.closest(".hc"); if(c) showHInfo({k:c.dataset.k,d:+c.dataset.d});};
  $("heat").onmouseleave=function(){showHInfo();};
  $("fWeekly").onchange=function(){handleFile(this,$("mWeekly"),importWeekly);};
  $("fMonthly").onchange=function(){handleFile(this,$("mMonthly"),importMonthly);};
  $("bCsv").onclick=exportCSV; $("bSave").onclick=saveDashboard; $("bRevert").onclick=revert;
  var rt, lastMob=window.innerWidth<760; window.addEventListener("resize",function(){clearTimeout(rt); rt=setTimeout(function(){renderChart(); renderRate(); fitSide(); var mb=window.innerWidth<760; if(mb!==lastMob){lastMob=mb; renderHeat();}},120);});
  bindChart();
}
// ---------- 시작 ----------
(function init(){
  var raw=null; try{raw=JSON.parse(localStorage.getItem(LS_DATA)||"null");}catch(e){}
  var stored=raw&&raw.v===2?raw.data:raw, basedOn=raw&&raw.v===2?raw.based_on:null;
  STORE_NOTE="";
  if(stored&&stored.dates&&stored.regions&&stored.weekly){
    var newer=stored.weekly.last>EMBED.weekly.last||(stored.weekly.last===EMBED.weekly.last&&stored.monthly.month>EMBED.monthly.month);
    if(basedOn===EMBED.content_hash||newer){ try{load(stored,"local");}catch(e){load(EMBED,"embed");} }
    else { STORE_NOTE="이 브라우저에 저장돼 있던 직접 불러온 자료(주간 "+stored.weekly.last+", 평균가격 "+(stored.monthly.month_label||"")+")는 이 파일의 내장 자료(주간 "+EMBED.weekly.last+")보다 새롭지 않고 다른 내장 자료 위에서 만든 것이라 사용하지 않았습니다. 필요하면 CSV를 다시 불러오세요.";
      try{localStorage.removeItem(LS_DATA);}catch(e){} load(EMBED,"embed"); }
  } else load(EMBED,"embed");
  restoreUI(); assignColors(); bind(); renderAll();
  window.__dash={corrAt:function(){return corrAt.apply(null,arguments);},corrStats:function(){return corrStats.apply(null,arguments);},corrThin:corrThin,thinNote:thinNote,rateAt:function(){return rateAt.apply(null,arguments);},rateAtDay:function(){return rateAtDay.apply(null,arguments);},risingBands:function(){return risingBands.apply(null,arguments);},RATES:function(){return RATES;},S:S,get D(){return D;},R:function(){return R;},RK:function(){return RK;},range:range,metricAt:metricAt,streakAt:streakAt,chg:chg,cumBetween:cumBetween,ytdBase:ytdBase,importWeekly:importWeekly,importMonthly:importMonthly,decodeBytes:decodeBytes};
})();
})();
