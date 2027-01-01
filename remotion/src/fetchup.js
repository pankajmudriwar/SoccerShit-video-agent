// Seekable vector stage, identical time base in Remotion and HyperFrames.
function paintOpening(s, t, wide=false) {
 const clamp=x=>Math.min(1,Math.max(0,x)), ease=x=>1-(1-clamp(x))**3;
 t=clamp(t);
 const scene=s.openingScene||{}, cues=Array.isArray(scene.cues)&&scene.cues.length?scene.cues:[{at:0,state:'show',phrase:s.headline||'Watch this'}];
 const dur=Math.max(.1, +(s.duration||5)), sec=t*dur;
 let idx=0; for(let i=0;i<cues.length;i++) if(sec+1e-6>=(+cues[i].at||0)) idx=i;
 const cue=cues[idx], local=ease((sec-(+cue.at||0))/.28);
 const W=wide?1920:1080, H=wide?1080:1920, bg='#f5f2e9', ink='#101c32', accent='#e94723', mute='#53647a', ok='#1f8a4c';
 const esc=x=>String(x).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
 const shRect=(x,y,w,h,r=0,dy=12)=>'<rect x="'+x+'" y="'+(y+dy)+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="rgba(16,28,50,0.11)"/>';
 const rect=(x,y,w,h,c,r=0,stroke='none')=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'" stroke="'+stroke+'" stroke-width="4"/>';
 const txt=(x,y,v,size,c=ink,anchor='middle',max=640)=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" font-family="Inter, Arial, sans-serif" font-weight="800" font-size="'+Math.min(size,max/Math.max(1,[...String(v)].length*.58))+'" fill="'+c+'">'+esc(v)+'</text>';
 const wrap=(text,max=22)=>{const words=String(text||'').split(/\s+/).filter(Boolean), lines=['']; for(const w of words){const next=(lines[lines.length-1]+' '+w).trim(); if(next.length>max && lines[lines.length-1]) lines.push(w); else lines[lines.length-1]=next;} return lines.filter(Boolean);};
 const stripZeroCountdown=v=>String(v||'').replace(/\b0(?:\.0+)?\s*(?:%|percent|verified)\b/gi,'').replace(/\s{2,}/g,' ').trim();
 const headlineText=stripZeroCountdown(scene.headline||s.headline||'');
 const headline=wrap(headlineText, wide?34:18);
 const headSize=headline.length>3?(wide?44:48):(wide?50:54);
 const phrase=stripZeroCountdown(cue.phrase||headline[0]||'')||headline[0]||'';
 const kind=scene.kind||'neutral', state=cue.state||'show';
 const spoken=String(scene.spoken||s.spoken||headlineText);
 const source=String(scene.source||s.source||'');
 const backed=/\bbacked up\b/i.test(spoken+' '+source);
 const dbNamed=/\bdatabase\b/i.test(spoken+' '+source);
 const dbMissing=dbNamed && /\b(missing|half)\b/i.test(spoken+' '+source);
 const slotLines=dbMissing?['DATABASE','MISSING']:wrap(phrase, 10);
 const card=(x,y,w,h,fill,label)=>shRect(x,y,w,h,28,12)+rect(x,y,w,h,fill,28,ink)+txt(x+w/2,y+h/2+12,label,wide?40:46,fill==='#fff'||fill===bg||fill==='#fff7f4'?ink:'#fff','middle',w-56);
 const photo=(x,y,w,h)=>shRect(x,y,w,h,18,8)+rect(x,y,w,h,'#fff',18,ink)+rect(x+18,y+18,w-36,28,'#e9edf3',8)+'<circle cx="'+(x+w-32)+'" cy="'+(y+32)+'" r="6" fill="'+accent+'"/>'+rect(x+22,y+64,Math.round((w-44)*0.78),16,'#1f3354',6)+rect(x+22,y+92,Math.round((w-44)*0.58),14,'#7aa0c4',6)+rect(x+22,y+118,Math.round((w-44)*0.86),14,'#c5d3e3',6);
 const db=(x,y,w,h,hot)=>rect(x,y+28,w,h-56,'#fff',20,hot?accent:ink)+'<ellipse cx="'+(x+w/2)+'" cy="'+(y+28)+'" rx="'+(w/2)+'" ry="28" fill="#fff" stroke="'+(hot?accent:ink)+'" stroke-width="4"/><ellipse cx="'+(x+w/2)+'" cy="'+(y+h-28)+'" rx="'+(w/2)+'" ry="28" fill="#f3efe4" stroke="'+(hot?accent:ink)+'" stroke-width="4"/>'+(dbNamed?txt(x+w/2,y+h/2+8,'database',28,hot?accent:ink,'middle',w-36):'');
 const pill=(x,y,w,h,label,fill,color)=>shRect(x,y,w,h,16,6)+rect(x,y,w,h,fill,16,ink)+txt(x+w/2,y+h/2+10,label,32,color,'middle',w-28);
 const money=(x,y,s,fill)=>'<circle cx="'+x+'" cy="'+y+'" r="'+s+'" fill="'+fill+'" stroke="'+ink+'" stroke-width="4"/>'+txt(x,y+12,'$',Math.round(s*1.1),fill==='#fff'||fill==='#f3efe4'?ink:'#fff','middle',s*1.6);
 const lock=(x,y,open)=>rect(x,y+34,78,58,'#fff',12,accent)+'<path d="M'+(x+18)+' '+(y+34)+' V'+(y+(open?8:16))+' a21 21 0 0 1 42 0'+(open?'':' V'+(y+34))+'" fill="none" stroke="'+accent+'" stroke-width="8"/>';
 let art='';
 if(kind==='split'){
  const gone=state==='split'||state==='empty';
  const drop=state==='split'?300*local:state==='empty'?340:0;
  const fade=state==='empty'?0:state==='split'?Math.max(0,1-local):1;
  if(wide){
   const gx=980, gy=390, pw=210, ph=176, gap=18;
   art+=photo(gx,gy,pw,ph)+photo(gx+pw+gap,gy,pw,ph)+photo(gx,gy+ph+gap,pw,ph)+photo(gx+pw+gap,gy+ph+gap,pw,ph);
   if(state!=='whole') art+=pill(gx, gy+ph*2+gap+24, pw*2+gap, 64, backed?'backed up':'✓', '#e7f6ec', ok);
   const dx=1460, dy=430, dw=250, dh=250;
   if(!gone) art+=db(dx, dy, dw, dh, state==='paired');
   else {
    if(fade>0.02) art+='<clipPath id="db-fall"><rect x="'+dx+'" y="'+(dy+dh+44)+'" width="'+dw+'" height="240"/></clipPath><g clip-path="url(#db-fall)" opacity="'+fade+'" transform="translate(0 '+drop+')">'+db(dx, dy, dw, dh, true)+'</g>';
    art+=rect(dx, dy, dw, dh+40, state==='empty'?'#ffe8e1':'#fff7f4', 22, accent);
    slotLines.forEach((line,i)=>art+=txt(dx+dw/2, dy+130+i*42, line, 30, accent, 'middle', dw-36));
   }
  } else {
   const gx=72, gy=500, pw=286, ph=246, gap=20;
   art+=photo(gx,gy,pw,ph)+photo(gx+pw+gap,gy,pw,ph)+photo(gx,gy+ph+gap,pw,ph)+photo(gx+pw+gap,gy+ph+gap,pw,ph);
   if(state!=='whole') art+=pill(gx, gy+ph*2+gap+24, pw*2+gap, 76, backed?'backed up':'✓', '#e7f6ec', ok);
   const dx=680, dy=560, dw=250, dh=320;
   if(!gone) art+=db(dx, dy, dw, dh, state==='paired');
   else {
    if(fade>0.02) art+='<clipPath id="db-fall"><rect x="'+dx+'" y="'+(dy+dh+24)+'" width="'+dw+'" height="260"/></clipPath><g clip-path="url(#db-fall)" opacity="'+fade+'" transform="translate(0 '+drop+')">'+db(dx, dy, dw, dh, true)+'</g>';
    art+=rect(dx, dy, dw, dh+20, state==='empty'?'#ffe8e1':'#fff7f4', 22, accent);
    slotLines.forEach((line,i)=>art+=txt(dx+dw/2, dy+150+i*46, line, 32, accent, 'middle', dw-36));
   }
  }
 } else if(kind==='break'){
  const fail=state!=='working';
  const x=wide?860:80, y=wide?400:520, w=wide?860:840, h=wide?380:620;
  art+=shRect(x,y,w,h,28,14)+rect(x,y,w,h,'#101c32',28);
  art+=txt(x+40,y+78,'$ deploy',40,'#9ee890','start',280);
  if(fail) art+=txt(x+40,y+168,'failed',56,'#ffb4a8','start',360);
  else art+=rect(x+40,y+148,28,8,'#9ee890',2);
  if(fail) art+=txt(x+40,y+250,'deploy failed',36,'#f3f9ff','start',w-80);
  if(state==='locked') art+=lock(x+w-130, y+70, false);
  if(state==='trace'||state==='hidden'||state==='locked'){
   art+=rect(x, y+h+28, w, 110, '#3a1d1d', 20);
   if(state==='hidden'||state==='locked'){
    art+=rect(x+36, y+h+58, w-72, 48, '#1a1010', 10);
    art+=txt(x+w/2, y+h+92, 'hid the crash', 34, '#ffb4a8', 'middle', w-80);
   } else art+=txt(x+w/2, y+h+96, 'the crash', 36, '#ffb4a8', 'middle', w-48);
  }
 } else if(kind==='before_after'){
  const after=state!=='before';
  const paidW=wide?380:340, paidH=wide?340:560;
  const px=wide?820:78, py=wide?390:540;
  const beforeLabel=String(scene.beforeLabel||'');
  const afterLabel=String(scene.afterLabel||'');
  const paidCard=(x,y,w,h,fill,drop)=>{
   const yy=y+drop;
   return '<g opacity="'+(drop>20?0.72:1)+'">'+shRect(x,yy,w,h,28,12)+rect(x,yy,w,h,fill,28,ink)+money(x+w/2, yy+h*0.38, wide?46:54, '#f3efe4')+(beforeLabel?txt(x+w/2, yy+h*0.72, beforeLabel, wide?34:40, '#fff', 'middle', w-48):'')+'</g>';
  };
  const freeCard=(x,y,w,h,tick)=>{
   const pw=Math.min(w-72, wide?280:360), ph=Math.min(h*0.46, wide?160:240), px=x+(w-pw)/2;
   return shRect(x,y,w,h,28,12)+rect(x,y,w,h,'#fff',28,ink)+photo(px,y+36,pw,ph)+(afterLabel?txt(x+w/2, y+h*0.72, afterLabel, wide?34:40, ink, 'middle', w-48):'')+(tick?txt(x+w/2, y+h*0.88, '✓', 48, ok, 'middle', 80):'');
  };
  if(!after) art+=paidCard(wide?980:150, py, wide?460:680, paidH, '#101c32', 0);
  else if(state==='kept') art+=freeCard(wide?1040:160, py, wide?520:680, wide?380:paidH, true);
  else {
   const drop=state==='replaced'?88*local:0;
   art+=paidCard(px, py, paidW, paidH, '#101c32', drop);
   const fx=wide?1320:530;
   art+=txt(wide?1260:486, py+paidH/2+16, '→', 64, accent);
   art+=freeCard(fx, py, paidW, paidH, false);
  }
 } else if(kind==='reveal'){
  const open=state==='shown'||state==='opened';
  const x=wide?980:180, y=wide?400:560;
  art+=shRect(x,y,wide?420:640,wide?300:420,28,12)+rect(x,y,wide?420:640,wide?300:420,'#fff',28,ink)+lock(x+(wide?170:280), y+90, open);
  if(open) art+=card(wide?1460:120, wide?500:1040, wide?340:760, 180, '#fff7f4', phrase);
 } else if(kind==='compare'){
  const left=cues[0]&&cues[0].phrase||phrase, right=(cues[1]&&cues[1].phrase)||phrase;
  art+=card(wide?820:72, wide?430:540, wide?400:390, wide?300:340, '#fff', left);
  if(state!=='left') art+=card(wide?1300:490, wide?430:540, wide?400:390, wide?300:340, '#fff', right);
  if(state==='mark') art+=pill(wide?820:72, wide?780:940, wide?880:808, 80, phrase, '#fff7f4', accent);
 } else {
  art+=card(wide?860:80, wide?400:540, wide?820:840, wide?360:560, '#fff', phrase);
  if(state==='hold'||state==='pulse') art+=pill(wide?860:80, wide?800:1140, wide?820:840, 80, phrase, '#fff7f4', accent);
  if(state==='pulse') art+=rect(wide?860:80, wide?900:1240, wide?820:840, 18, accent, 8);
 }
 const headX=wide?120:80, headY=wide?230:250, headMax=wide?820:860;
 const heads=headline.map((line,i)=>txt(headX, headY+i*(headSize+16), line, headSize, ink, 'start', headMax)).join('');
 const openRule='<rect x="'+(wide?120:92)+'" y="148" width="'+(wide?760:848)+'" height="2" fill="rgba(16,28,50,0.16)"/><rect x="'+(wide?120:92)+'" y="146" width="'+Math.round((wide?220:240)*(0.35+0.65*local))+'" height="6" rx="3" fill="'+accent+'"/>';
 const barY=wide?960:1310, barW=wide?760:860, barX=wide?120:80;
 const phraseBar=shRect(barX,barY,barW,84,18,10)+rect(barX, barY, barW, 84, '#101c32', 18)+rect(barX+20, barY+10, Math.max(40,(barW-40)*(0.28+0.72*local)), 4, accent, 2)+txt(barX+barW/2, barY+56, phrase, 36, '#fff', 'middle', barW-48);
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+W+' '+H+'" width="100%" height="100%" data-spoken="'+esc(spoken)+'"><rect width="'+W+'" height="'+H+'" fill="'+bg+'"/><g class="opening-scene">'+
  rect(wide?120:92, wide?78:78, 49, 49, accent, 13)+txt(wide?190:168, wide?112:112, 'FetchUp', 40, ink, 'start', 240)+openRule+
  '<g class="motion-headline">'+heads+'</g>'+art+phraseBar+
  '</g><clipPath id="reveal"><rect width="'+W+'" height="'+H+'" fill="#fff"/></clipPath></svg>';
}
export function paint(s, t, wide=false) {
 if(s.open||s.start===0) return paintOpening(s,t,wide);
 const clamp=x=>Math.min(1,Math.max(0,x)), ease=x=>1-(1-clamp(x))**3;
 t=clamp(t);
 const opening=!!(s.open||s.start===0), inn=x=>opening?1:ease(x);
 const beats=Array.isArray(s.hookBeats)?s.hookBeats:[], phase=opening?beats.reduce((n,b)=>t+1e-6>=b?n+1:n,0):0;
 const {sin,cos,PI}=Math, tau=2*PI, q=t*tau, enter=opening?1:ease(t*5), beat=ease((t-s.cue+.09)*4), pulse=sin(q);
 const esc=x=>String(x).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
 const [f,k]=s.component.split('/'), light=['type','data','documentary'].includes(f),
 bg=light?'#f5f2e9':'#081426', ink=light?'#101c32':'#f3f9ff',
 a=({hud:'#50e6ff',product:'#b7adff',type:'#e94723',iso:'#62ecd0',data:'#274ece',dev:'#9ee890',documentary:'#bd3c22'})[f],
 b=light?'#53647a':'#a6bcd2', muted=light?'#cdd3d6':'#293954';
 if(!a)throw Error('unknown family');
 const group=(x,y,v,r=0,z=1,o=1)=>'<g transform="translate('+x+' '+y+') rotate('+r+') scale('+z+')" opacity="'+o+'">'+v+'</g>',
 rect=(x,y,w,h,c,r=0,stroke='none')=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'" stroke="'+stroke+'" stroke-width="3"/>',
 circle=(x,y,r,c='none',stroke=a,w=3)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'" stroke="'+stroke+'" stroke-width="'+w+'"/>',
 path=(d,c=a,w=4,fill='none')=>'<path d="'+d+'" fill="'+fill+'" stroke="'+c+'" stroke-width="'+w+'" stroke-linecap="round" stroke-linejoin="round"/>',
 txt=(x,y,v,size=38,c=ink,anchor='middle',max=790,mono=false)=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" font-family="'+(mono?'monospace':'Inter, Arial, sans-serif')+'" font-weight="800" font-size="'+Math.min(size,max/Math.max(1,[...String(v)].length*.72))+'" fill="'+c+'">'+esc(v)+'</text>',
 rep=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join(''),
 line=(x,y,X,Y,c=a,w=3)=>path('M'+x+' '+y+' L'+X+' '+Y,c,w),
 dot=(x,y)=>circle(x,y,16,a,ink),
 label=(x,y,v,w=260)=>group(x,y,rect(-w/2,-37,w,74,bg,16,a)+txt(0,11,v,35,ink,'middle',w-24)),
 ring=(r,n)=>rep(n,i=>group(0,0,line(0,-r,0,-r+(i%5?9:28),i%5?b:a,4),360*i/n)),
 shadow=(x,y,w,h,r=25,dy=14)=>'<rect x="'+x+'" y="'+(y+dy)+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+(light?'rgba(16,28,50,0.12)':'rgba(0,0,0,0.34)')+'"/>',
 card=(x,y,w,h)=>shadow(x,y,w,h,25,14)+rect(x,y,w,h,'url(#glass)',25,muted);
 let labels=(s.labels||[]).slice();
 if(opening&&Array.isArray(s.hookFocus)&&s.hookFocus.length){const pool=[...s.hookFocus,...labels].map(x=>String(x||'').slice(0,14)).filter((x,i,a)=>x&&a.indexOf(x)===i);labels=[pool[phase%pool.length],pool[(phase+1)%pool.length],pool[(phase+2)%pool.length]];}
 const [A,B,C]=labels, dir=s.seed%2?1:-1, spin=s.seed%7, art=[];
 const put=v=>art.push(v);
 const spring=x=>{const u=clamp(x);return u<=0?0:u>=1?1:1-Math.pow(1-u,3)+0.14*sin(u*PI)*(1-u);};
 const draw=(x,y,X,Y,v,c=a,w=6)=>{const len=Math.hypot(X-x,Y-y)||1;return '<path d="M'+x+' '+y+' L'+X+' '+Y+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" stroke-linecap="round" stroke-dasharray="'+len+'" stroke-dashoffset="'+(len*(1-clamp(v)))+'"/>';};
 const packet=(x,y,X,Y,v)=>circle(x+(X-x)*clamp(v),y+(Y-y)*clamp(v),11,a,ink,3);
 const flow=(x,y,X,Y,v=t)=>line(x,y,X,Y,muted,12)+draw(x,y,X,Y,v,a,6)+packet(x,y,X,Y,v);
 const portrait=()=>s.asset&&/^data:image\/(jpeg|png|webp);base64,[a-zA-Z0-9+/=]+$/.test(s.asset)?'<image x="-330" y="-270" width="660" height="540" preserveAspectRatio="xMidYMid meet" href="'+s.asset+'"/>':'';
 const blade=(r,z=0)=>group(0,0,path('M0 0 L0 -'+r+' A'+r+' '+r+' 0 0 1 '+r*.7+' -'+r*.71+' Z','none',0,'url(#fade)')+line(0,0,0,-r,a),z);
 if(f==='hud'){
  put(group(18*sin(q*.4),12*cos(q*.3),rep(15,i=>line(-350,-350+i*50,350,-350+i*50,muted,1)+line(-350+i*50,-350,-350+i*50,350,muted,1)),0,.92,.55));
  if(k==='radar')put(group(0,0,ring(330,80)+rep(4,i=>circle(0,0,70+i*70,'none',muted))+blade(295,t*410)+dot(110,-135)+circle(110,-135,22+10*pulse,'none',a,3)+label(-42,152,A),0,.7+enter*.3));
  if(k==='scope')put(rep(3,j=>group(0,(j-1)*195+(opening?0:36*(1-spring(5*t-j*.45))),card(-360,-80,720,160)+txt(-325,-8,labels[j],30,b,'start',205)+path('M-95 0 '+rep(70,i=>'L'+(-90+6*i)+' '+(sin(i*.34+q+j)*cos(i*.1+j)*56)),j===1?a:ink),0,1,spring(4.2*t-j*.4)))+line(700*t-350,-310,700*t-350,310,ink));
  if(k==='lock')put(group(0,0,rep(4,i=>group(0,0,path('M-210 -100V-210H-100',a,15),90*i)),dir*(1-beat)*36,1.4-.4*beat)+circle(0,0,145+12*pulse)+circle(0,0,168+18*pulse,'none',a,2)+label(0,0,B));
  if(k==='layers')put(rep(3,i=>group((i-1)*36,172-i*172+(opening?0:48*(1-ease(6*t-i))),card(-280,-68,560,136)+circle(-208,0,24,a)+txt(-154,12,labels[i]||'',42,ink,'start',394),-6,1-i*.04)));
  if(k==='relay')put(group(0,0,ring(150,36)+blade(123,q*45))+rep(6,i=>group(0,0,flow(0,150,0,315,(t+i/6)%1)+circle(0,315,24+6*pulse,a),60*i+spin*4))+label(0,0,A,220));
 }
 if(f==='product'){
  const plate=(w,h,r)=>rect(-w/2,-h/2,w,h,'url(#metal)',r,ink)+rect(-w/2+14,-h/2+14,w-28,h-28,'url(#glass)',r-4,a);
  const model=portrait()||plate(297,512,45)+circle(0,0,104,'none',a,10)+ring(86,32)+circle(0,0,34,a)+line(-50,223,50,223,b,7);
  put(circle(0,0,345,'url(#halo)','none'));
  const tilt=(x,y,r,z,m)=>group(x,y,'<g transform="scale('+(.72+.26*cos(q))+ ' 1) skewY('+(16*pulse)+')">'+m+'</g>',r,z);
  if(k==='orbit')put(group(0,0,'<ellipse rx="380" ry="110" fill="none" stroke="'+b+'" stroke-width="2"/>'+dot(380*cos(q),110*sin(q)),-22)+tilt(45*pulse,10*cos(q),dir*10,portrait()?.85:1.07,model));
  if(k==='explode')put(rep(4,i=>group(0,(i-1.5)*(16+112*beat),'<g transform="scale(1 .36) rotate(36)">'+plate(310,490,42)+'</g>',0,.94)));
  if(k==='lens')put(group(-65,0,rep(6,i=>circle(i*15,0,231-i*32,i%2?bg:'url(#metal)',b))+ring(252,70)+rep(8,i=>group(0,0,path('M0 -145L72 -48L-'+(20+45*beat)+' -91Z',bg,2,a),45*i+q*9)))+label(180,265,B));
  if(k==='detail')put(group(-128,20,model,-10,portrait()?.57:.78)+flow(-60,-95,150,-172,beat)+group(182,-154,circle(0,0,144,bg)+ring(123,42)+txt(0,14,B,39,ink,'middle',205),0,.55+.45*beat));
  if(k==='profile')put(group(0,0,rep(9,i=>rect(i*9-180,-32+i*2,340,49,'url(#metal)',23,'none'))+line(-180,110,230,110)+txt(25,175,A,42),-48+12*pulse,1.22));
  put(txt(0,372,portrait()&&['orbit','detail'].includes(k)?'PRODUCT VIEW':'CONCEPT ILLUSTRATION',26,b));
 }
 if(f==='type'){
  const word=(i,x,y,sz,rot=0,max=790)=>group(x,y+(opening?0:90*(1-ease(5*t-i*.55))),txt(0,0,String(labels[i]||'').toUpperCase(),sz,i===1?a:ink,'middle',max),rot,opening?1:.83+.17*ease(6*t-i*.6));
  if(k==='stack')put(rep(3,i=>word(i,0,(i-1)*205+42,190,0,700)));
  if(k==='poster')put(group(0,-39,shadow(-340,-200,680,400,0,0),opening?-4:-7*enter)+group(0,-55,rect(-340,-200,680,400,a)+txt(0,40,A,162,bg,'middle',620),opening?-4:-7*enter)+word(2,0,295,74));
  if(k==='hinge')put(line(-330,0,330,0,a,10)+word(0,0,-48,140,8*(1-enter),640)+word(2,0,158,140,-14*(1-beat),640));
  if(k==='dial')put(group(0,0,ring(338,50),t*92)+circle(0,0,256,'none',ink,6)+word(1,0,32,115,0,420)+group(0,0,dot(0,-256),t*285));
  if(k==='strip'){const sw=wide?640:740,sh=wide?160:170,sx=wide?80:460,fs=wide?110:127,tm=wide?560:700;put(rep(3,i=>group((i%2?1:-1)*(opening?0:1-ease(4*t-i*.4))*sx,(i-1)*(wide?194:201),shadow(-sw/2,-sh/2,sw,sh,0,12)+rect(-sw/2,-sh/2,sw,sh,i===1?a:ink)+txt(0,wide?33:36,labels[i],fs,bg,'middle',tm),i===1?-6:4)));}
 }
 if(f==='iso'){
  const active=Math.min(2,Math.floor(clamp((t-(s.cue||.35)+.18)/.28)));
  const cube=(x,y,z,v,i)=>{
   const innI=opening?1:spring(4.6*t-i*.62);
   const hot=i===active|| (t>(s.cue||.4)&&i===2);
   const glow=hot?1.06+.04*pulse:1;
   return group(x,y+(opening?0:92*(1-innI)),path('M-112 96L0 156L112 96L0 42Z','none',0,'rgba(0,0,0,0.34)')+path('M-112 0L0 55L112 0V83L0 143L-112 83Z',a,3,hot?'#1a6d78':'#124e62')+path('M0 55V143M0 55L112 0V83L0 143Z',a,2,'#163149')+path('M-112 0L0 -58L112 0L0 55Z',a,4,hot?'#3aa8a4':'#287881')+(hot?circle(0,-8,78,'none',a,3):'')+txt(0,10,v,32,ink,'middle',165),0,z*glow*innI,innI);
  };
  const routes={chain:[[-250,90],[0,-45],[250,-180]],fan:[[0,-246],[-218,108],[218,108]],stack:[[0,167],[0,-48],[0,-260]],bus:[[-240,-207],[245,-207],[0,126]],bridge:[[-255,-81],[0,124],[255,-81]]};
  const coords=routes[k];
  if(k==='bus')put(rep(5,i=>draw(-360,i*17-52,360,i*17-52,clamp(3*t-i*.12),i===2?a:muted,5)));
  if(k==='bridge')put('<path d="M-262 0 Q0 -500 262 0" fill="none" stroke="'+a+'" stroke-width="7" stroke-linecap="round" stroke-dasharray="620" stroke-dashoffset="'+(620*(1-clamp(t*1.4)))+'"/>'+packet(-262,0,262,0,t)+dot(524*t-262,-1000*t*(1-t)));
  if(k==='stack')put(rep(2,i=>draw(i*300-150,-250,i*300-150,250,clamp(2.4*t-i*.2),b,3)));
  for(let i=1;i<3;i++){
   const [x1,y1]=coords[k==='fan'?0:i-1], [x2,y2]=coords[i];
   const drawn=clamp(3.6*t-i*.42);
   put(line(x1,y1,x2,y2,muted,12)+draw(x1,y1,x2,y2,drawn,a,6));
   if(drawn>.92){
    const travel=((t*1.35)+i*.27)%1;
    put(packet(x1,y1,x2,y2,travel));
    put(packet(x1,y1,x2,y2,(travel+.45)%1));
   }
  }
  coords.forEach(([x,y],i)=>put(cube(x,y,1,labels[i],i)));
 }

 if(f==='data'){
  const rows=s.metrics||[], max=Math.max(...rows.map(r=>r.value),1);
  if(rows.length<2)throw Error('comparison requires verified metrics');
  const bar=(x,y,i)=>group(x,y,txt(-325,-32,rows[i].label,33,ink,'start',388)+txt(325,-32,rows[i].display,41,a,'end',232)+rect(-325,0,650,49,muted,10)+rect(-325,0,650*rows[i].value/max*inn(3*t-i*.27),49,a,10));
  if(k==='rank'||k==='bars')rows.forEach((r,i)=>put(bar(0,180*(i-(rows.length-1)/2+(k==='rank'?beat*(rows.filter(x=>x.value>r.value).length-i):0)),i)));
  if(k==='columns')rows.forEach((r,i)=>{const h=420*inn(3*t-i*.3)*r.value/max;put(group(610*(i+.5)/rows.length-305,194,rect(-65,-h,130,h,i?a:ink,10)+txt(0,54,r.label,31,ink,'middle',189)+txt(0,-h-26,r.display,40,a,'middle',172)))});
  if(k==='slope')put(flow(-260,160-320*rows[0].value/max,260,160-320*rows[1].value/max,beat)+rep(2,i=>label(i*520-260,60-320*rows[i].value/max,rows[i].display,215)+txt(i*520-260,261,rows[i].label,40,ink,'middle',255)));
  if(k==='counter'){const isZeroBad=r=>!r||/^\s*\$?\s*0(?:\.0+)?\s*(?:%|percent|verified)?\s*$/i.test(String(r.display||''))||/\b0(?:\.0+)?\s*(?:%|percent|verified)\b/i.test(String(r.label||''));const validRows=rows.filter(r=>!isZeroBad(r));if(validRows.length){const activeRow=validRows[beat>.5&&validRows.length>1?1:0];put(group(0,0,ring(300,80)+txt(0,24,activeRow.display,114,a,'middle',530)+txt(0,104,activeRow.label,43,ink,'middle',400)+group(0,0,dot(0,-299),beat*215)));}else{put(group(0,0,ring(300,80)+txt(0,20,s.source||s.headline||'',48,ink,'middle',480)));}}
  put(txt(0,355,s.source,24,b));
 }
 if(f==='dev'){
  const editor=(x,y,w,h,name)=>group(x,y,card(0,0,w,h)+rep(3,i=>circle(34+i*32,38,8,[a,b,ink][i]))+line(0,75,w,75,muted)+txt(w-29,50,name,26,b,'end',w-154,true));
  const code=s.code||A;
  if(k==='terminal'){const termNote=String(s.source||s.chapter||'').trim();const outLines=Array.isArray(s.output)?s.output.slice(0,2):s.output?String(s.output).split('\n').filter(Boolean).slice(0,2):[];const cmdLen=Math.max(1,code.length);put(editor(-370,-215,740,430,code===A?'OUTPUT':'TERMINAL')+txt(-326,-8,'› '+code.slice(0,Math.round(Math.min(cmdLen,42)*(opening?1:enter))),36,a,'start',612,true)+(outLines.length?outLines.map((ln,i)=>txt(-326,56+i*46,String(ln).slice(0,48),28,ink,'start',640,true)).join(''):(termNote?txt(-323,96,termNote,33,b,'start',540,true):''))+(termNote&&outLines.length?txt(-323,168,termNote,26,b,'start',540,true):''));}
  if(k==='tree')put(editor(-360,-310,720,620,'NAVIGATOR')+line(-275,-145,-275,188)+rep(3,i=>group(-273,i*145-116,line(0,0,75,0)+rect(76,-38,380,76,i===Math.floor(t*2.99)?a:muted,11)+txt(100,12,labels[i],36,i===Math.floor(t*2.99)?bg:ink,'start',335,true),0,inn(5*t-i*.55))));
  if(k==='request')put(editor(-340,-287,680,192,'REQUEST')+txt(0,-145,A,44,a)+flow(-130,-90,-130,100,beat)+flow(130,100,130,-90,t)+editor(-340,100,680,192,'RESPONSE')+txt(0,243,C,44));
  if(k==='diff')put(rep(2,i=>group(0,i*308-160,editor(-340,-112,680,224,i?'FOCUS':'CONTEXT')+txt(-297,49,(i?'+ ':'− ')+labels[i*2],47,i?a:'#fc9a93','start',585,true),0,i?.94+.06*beat:1)));
  if(k==='editor'&&s.code)put(editor(-385,-255,770,510,'SOURCE EXCERPT')+txt(-327,-40,s.code.split(' ')[0],39,a,'start',575,true)+txt(-300,42,s.code.split(' ').slice(1).join(' '),38,ink,'start',599,true)+line(-325,104,-324+590*beat,104,a,7)+txt(-320,180,String(s.source||'Source excerpt'),28,b,'start',500,true));
  if(k==='editor'&&!s.code){const lines=[A,B,C,s.source||''].filter(Boolean);put(editor(-385,-294,770,588,'SOURCE')+lines.map((ln,i)=>group(-320,-146+i*98,txt(0,0,String(i+1),28,b)+txt(52,0,String(ln),34,i===1?a:ink,'start',590,true)+line(52,24,620,24,muted,2),0,1,ease(6*t-i*.45))).join('')+(B?label(0,235,B,510):''));}
 }
 if(f==='documentary'){
  const frame=(x,y,w,h,r)=>group(x,y,shadow(-w/2,-h/2,w,h,0,12)+rect(-w/2,-h/2,w,h,'#152b42')+group(0,0,portrait()||(rect(-280,-190,560,380,'#0f2134',12,'#2c4b68')+rep(5,i=>line(-220,-115+i*56,i===4?40:220,-115+i*56,'#3f6384',6))+path('M-240 -140V-175H-205M240 140V175H205',a,6)),0,Math.min(w/660,h/540)*(.92+.07*t)),r);
  if(k==='archive')put(rep(3,i=>frame((i-1)*73,(i-1)*90,535,346,dir*(i-1)*(5+5*t)))+label(20,223,B,392));
  if(k==='timeline')put(draw(-285,-286,-285,286,clamp(t*1.35),b,4)+rep(3,i=>group(-285,213*(i-1),dot(0,0)+circle(0,0,26+8*pulse,'none',a,3)+txt(62,12,labels[i],54,ink,'start',512),0,spring(4.4*t-i*.5),spring(4.4*t-i*.5)))+circle(-285,t*510-255,38));
  if(k==='pan')put(frame(-21+42*t,-46,725,432,0)+rect(-368,-68,736,40,a)+txt(0,275,A,89));
  if(k==='press')put(shadow(-335,-280,670,560,0,16)+rect(-335,-280,670,560,ink)+txt(0,-145,A,86,bg,'middle',568)+rep(6,i=>line(-272,-83+52*i,-270+inn(t*5-i*.3)*(500-i%2*70),-83+52*i,bg,14))+group(102,119,label(0,0,C,399),-12,beat));
  if(k==='split')put(frame(-190,-80*t,331,510,-3)+frame(190,80*t,331,510,3)+line(-15,-329,15,329,a,11)+label(0,3,B,360));
 }
 if(f!=='type'){
  put(group(-10*dir*t,8*t,rep(10,i=>{const px=((+(s.seed||1)+i*79)%720)-360, py=((+(s.seed||1)*5+i*47)%560)-280; return circle(px+8*sin(q+i*.37), py+6*cos(q+i*.29), 1.4+(i%2), a, 'none', 0);}),0,1,.35));
  put(rep(14,i=>{const px=((+(s.seed||1)+i*97)%760)-380, py=((+(s.seed||1)*3+i*53)%600)-300; return circle(px+16*sin(q+i*.41), py+12*cos(q+i*.33), 2+(i%3), a, 'none', 0);}));
 }
 if(!art.length)throw Error('unknown component');
 const W=wide?1920:1080,H=wide?1080:1920, diagramFirst=f!=='type'&&s.motionFirst!==false;
 const cx=wide?(diagramFirst?980:1382):512, cy=wide?(diagramFirst?590:483):f==='product'?700:f==='documentary'?820:f==='type'?748:940;
 const cam=({'push':1+.08*t,'drift':1.01,'orbit':.97+.04*pulse,'crane':.98+.03*t,'snap':.95+.07*beat})[s.camera]||1;
 const artScale=diagramFirst?(f==='documentary'?(wide?1.08:1.06):(wide?1.18:1.14)):1;
 const scene=group(cx+(s.camera==='drift'?dir*46*(t-.5):dir*10*t),cy+(s.camera==='crane'?70*(.5-t):-18*t),art.join(''),s.camera==='orbit'?dir*5*pulse:dir*1.2*t,cam*(wide?.98:1.01)*artScale);
 const heads=String(s.headline||'').split(' ').filter(Boolean);let split=Math.max(1,Math.ceil(heads.length/2)),best=1e9;
 for(let i=1;i<heads.length;i++){const diff=Math.abs(heads.slice(0,i).join(' ').length-heads.slice(i).join(' ').length);if(diff<best){best=diff;split=i;}}
 if(heads[split]&&/^(up|out|off|on|in|to)$/i.test(heads[split])&&split+1<heads.length)split+=1;
 const section=s.purpose==='cta'?'NEXT STEP':s.purpose==='conclusion'?'TAKEAWAY':({product:'DESIGN NOTES',documentary:'FIELD NOTES',hud:'SYSTEM VIEW',dev:'DEVELOPER DESK',data:'MEASURED',iso:'HOW IT WORKS',type:'IN BRIEF'})[f];
 const microBar=diagramFirst?rect(wide?280:220,-46,(wide?360:400)*(opening?1:inn(t*5)),5,a,2.5):rect(wide?320:300,-116,(wide?380:420)*(opening?1:inn(t*5)),5,a,2.5);
 const headSize=diagramFirst?(wide?42:48):103, headGap=diagramFirst?58:110, headMax=diagramFirst?(wide?1680:860):(wide?780:830);
 const headerY=wide?(diagramFirst?252:374):diagramFirst?276:f==='product'?1090:f==='documentary'?1040:f==='type'?292:347;
 const kickerOff=diagramFirst?-50:-104;
 const header=group(92,headerY,txt(0,kickerOff,section,diagramFirst?22:31,a,'start',750,true)+microBar+[heads.slice(0,split),heads.slice(split)].map((part,i)=>group(0,i*headGap+(opening?0:24*(1-enter)),txt(0,0,part.join(' '),headSize,ink,'start',headMax),0,1,opening?1:ease(7*t+.3-i*.28))).join(''));
 const l=enter, morph=Math.round(40+860*l);
 const clip=opening||s.transition==='cut'||s.transition==='none'?rect(0,0,W,H,'white'):s.transition==='iris'||s.transition==='zoom'?circle(W/2,H/2,1300*l,'white','none'):s.transition==='shutter'?rect(0,H*(1-l)/2,W,H*l,'white'):s.transition==='wipe'?rect(0,0,W*l,H,'white'):s.transition==='morph'?'<polygon points="0,0 '+morph+',0 '+(morph-80)+','+H+' 0,'+H+'" fill="white"/>':s.transition==='slide'?rect(dir>0?0:W*(1-l),0,W*l,H,'white'):rect(0,0,W,H,'white');
 const wideDivider=diagramFirst?(line(92,148,1828,148,muted,2)+rect(92,145,Math.max(40,320*(opening?1:inn(t*6))),6,a,3)):(line(92,154,872,154,muted,2)+rect(92,151,Math.max(40,260*(opening?1:inn(t*6))),6,a,3)+line(932,168,932,888,muted,2)+rect(929,168,6,Math.max(60,120+520*t),a,3));
 const accent=diagramFirst?(line(92,168,988,168,muted,2)+rect(92,165,Math.max(40,240*(opening?1:inn(t*6))),6,a,3)):f==='dev'?rep(12,i=>line(95+62*i,535,119+62*i,535,i/12<t?a:muted,6)):f==='documentary'?line(91,907,883,907,ink,6):f==='iso'?rep(9,i=>line(98+i*86,560,98+i*86,586,muted,4)):'';
 const sweepX=Math.round(((t*1.15)%1)*(W+280)-140);
 const backdrop=rect(0,0,W,H,'url(#bgWash)')+group(12*sin(q*.25),8*cos(q*.2),rep(diagramFirst?9:0,i=>line(0,140+i*(wide?90:180),W,140+i*(wide?90:180),muted,1)+line(80+i*(wide?200:110),0,80+i*(wide?200:110),H,muted,1)),0,1,.18)+'<rect x="'+sweepX+'" y="0" width="160" height="'+H+'" fill="url(#sweep)"/>'+'<rect width="'+W+'" height="'+H+'" fill="url(#vignette)"/>';
 const stage=rect(0,0,W,H,bg)+backdrop+(wide?wideDivider:accent)+(s.credit?txt(92,wide?870:1560,s.credit,26,b,'start',790):'')+group(92,wide?110:118,rect(0,-35,49,49,a,13)+path('M12 -1L24 -18L36 -1M24 -18V6',bg,5)+txt(72,4,'FetchUp',44,ink,'start'))+'<g class="motion-headline">'+header+'</g>'+scene+rect(wide?0:91,wide?0:1480,wide?W:802,5,muted)+rect(wide?0:91,wide?0:1480,(wide?W:802)*t,5,a);
 const slideX=opening||s.transition!=='slide'?0:dir*310*(1-enter), zoom=opening||(s.transition!=='zoom'&&s.transition!=='morph')?1:.82+.18*enter;
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+W+' '+H+'" width="100%" height="100%"><defs><linearGradient id="glass" x2="1" y2="1"><stop stop-color="#243956"/><stop offset="1" stop-color="#0d192a"/></linearGradient><linearGradient id="metal"><stop stop-color="#929da9"/><stop offset=".43" stop-color="#e6e9ff"/><stop offset=".64" stop-color="#6c79a9"/><stop offset="1" stop-color="#ded7fa"/></linearGradient><linearGradient id="fade"><stop stop-color="'+a+'" stop-opacity=".6"/><stop offset="1" stop-color="'+a+'" stop-opacity=".03"/></linearGradient><radialGradient id="halo"><stop stop-color="#6960cf"/><stop offset="1" stop-color="'+bg+'"/></radialGradient><linearGradient id="bgWash" x1="0" y1="0" x2="1" y2="1"><stop stop-color="'+(light?'#fffaf0':'#10243d')+'"/><stop offset="1" stop-color="'+bg+'"/></linearGradient><linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0"><stop stop-color="'+a+'" stop-opacity="0"/><stop offset=".5" stop-color="'+a+'" stop-opacity=".16"/><stop offset="1" stop-color="'+a+'" stop-opacity="0"/></linearGradient><radialGradient id="vignette" cx="50%" cy="46%" r="72%"><stop offset=".55" stop-color="'+bg+'" stop-opacity="0"/><stop offset="1" stop-color="'+(light?'#d9d1c3':'#02060d')+'" stop-opacity=".55"/></radialGradient><clipPath id="reveal">'+clip+'</clipPath></defs>'+rect(0,0,W,H,bg)+'<g clip-path="url(#reveal)">'+group(slideX,0,stage,0,zoom)+'</g></svg>';
}
