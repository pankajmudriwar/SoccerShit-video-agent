// Seekable vector stage, identical time base in Remotion and HyperFrames.
export function paint(s, t, wide=false) {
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
 card=(x,y,w,h)=>rect(x,y,w,h,'url(#glass)',25,muted);
 let labels=(s.labels||[]).slice();
 if(opening&&Array.isArray(s.hookFocus)&&s.hookFocus.length){const pool=[...s.hookFocus,...labels].map(x=>String(x||'').slice(0,14)).filter((x,i,a)=>x&&a.indexOf(x)===i);labels=[pool[phase%pool.length],pool[(phase+1)%pool.length],pool[(phase+2)%pool.length]];}
 const [A,B,C]=labels, dir=s.seed%2?1:-1, spin=s.seed%7, art=[];
 const put=v=>art.push(v), flow=(x,y,X,Y,v=t)=>line(x,y,X,Y,muted,12)+line(x,y,x+(X-x)*v,y+(Y-y)*v,a,6)+dot(x+(X-x)*v,y+(Y-y)*v);
 const portrait=()=>s.asset&&/^data:image\/(jpeg|png|webp);base64,[a-zA-Z0-9+/=]+$/.test(s.asset)?'<image x="-330" y="-270" width="660" height="540" preserveAspectRatio="xMidYMid meet" href="'+s.asset+'"/>':'';
 const blade=(r,z=0)=>group(0,0,path('M0 0 L0 -'+r+' A'+r+' '+r+' 0 0 1 '+r*.7+' -'+r*.71+' Z','none',0,'url(#fade)')+line(0,0,0,-r,a),z);
 if(f==='hud'){
  put(rep(15,i=>line(-350,-350+i*50,350,-350+i*50,muted,1)+line(-350+i*50,-350,-350+i*50,350,muted,1)));
  if(k==='radar')put(group(0,0,ring(330,80)+rep(4,i=>circle(0,0,70+i*70,'none',muted))+blade(295,t*410)+dot(110,-135)+label(-42,152,A),0,.7+enter*.3));
  if(k==='scope')put(rep(3,j=>group(0,(j-1)*195,card(-360,-80,720,160)+txt(-325,-8,labels[j],30,b,'start',205)+path('M-95 0 '+rep(70,i=>'L'+(-90+6*i)+' '+(sin(i*.34+q+j)*cos(i*.1+j)*56)),j===1?a:ink)))+line(700*t-350,-310,700*t-350,310,ink));
  if(k==='lock')put(group(0,0,rep(4,i=>group(0,0,path('M-210 -100V-210H-100',a,15),90*i)),dir*(1-beat)*36,1.4-.4*beat)+circle(0,0,145+12*pulse)+label(0,0,B));
  if(k==='layers')put(rep(3,i=>group((i-1)*47,150-i*155+(opening?0:60*(1-ease(6*t-i))),card(-282,-92,564,184)+circle(-195,0,32,a)+txt(15,11,labels[i],44),-10,1-i*.06)));
  if(k==='relay')put(group(0,0,ring(150,36)+blade(123,q*45))+rep(6,i=>group(0,0,flow(0,150,0,315,(t+i/6)%1)+circle(0,315,24,a),60*i+spin*4))+label(0,0,A,220));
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
  const word=(i,x,y,sz,rot=0)=>group(x,y+(opening?0:90*(1-ease(5*t-i*.55))),txt(0,0,String(labels[i]||'').toUpperCase(),sz,i===1?a:ink),rot,opening?1:.83+.17*ease(6*t-i*.6));
  if(k==='stack')put(rep(3,i=>word(i,0,(i-1)*205+42,190)));
  if(k==='poster')put(group(0,0,rect(-355,-250,710,500,a)+txt(0,40,A,169,bg,'middle',650),opening?-4:-7*enter)+word(2,0,292,78));
  if(k==='hinge')put(line(-330,0,330,0,a,10)+word(0,0,-48,140,8*(1-enter))+word(2,0,158,140,-14*(1-beat)));
  if(k==='dial')put(group(0,0,ring(338,50),t*92)+circle(0,0,256,'none',ink,6)+word(1,0,32,115)+group(0,0,dot(0,-256),t*285));
  if(k==='strip')put(rep(3,i=>group((i%2?1:-1)*(opening?0:1-ease(4*t-i*.4))*460,(i-1)*201,rect(-370,-85,740,170,i===1?a:ink)+txt(0,36,labels[i],127,bg,'middle',700),i===1?-6:4)));
 }
 if(f==='iso'){
  const cube=(x,y,z,v,i)=>group(x,y+(opening?0:80*(1-ease(5*t-i*.55))),path('M-112 0L0 55L112 0V83L0 143L-112 83Z',a,3,'#124e62')+path('M0 55V143M0 55L112 0V83L0 143Z',a,2,'#163149')+path('M-112 0L0 -58L112 0L0 55Z',a,4,'#287881')+txt(0,10,v,32,ink,'middle',165),0,z);
  const routes={chain:[[-250,90],[0,-45],[250,-180]],fan:[[0,-246],[-218,108],[218,108]],stack:[[0,167],[0,-48],[0,-260]],bus:[[-240,-207],[245,-207],[0,126]],bridge:[[-255,-81],[0,124],[255,-81]]};
  const coords=routes[k];
  if(k==='bus')put(rep(5,i=>line(-360,i*17-52,360,i*17-52,i===2?a:muted,5)));
  if(k==='bridge')put(path('M-262 0 Q0 -500 262 0',a,7)+dot(524*t-262,-1000*t*(1-t)));
  if(k==='stack')put(rep(2,i=>line(i*300-150,-250,i*300-150,250,b)));
  for(let i=1;i<3;i++)put(flow(...coords[k==='fan'?0:i-1],...coords[i],clamp(2*t-i+1)));
  coords.forEach(([x,y],i)=>put(cube(x,y,1,labels[i],i)));
 }

 if(f==='data'){
  const rows=s.metrics||[], max=Math.max(...rows.map(r=>r.value),1);
  if(rows.length<2)throw Error('comparison requires verified metrics');
  const bar=(x,y,i)=>group(x,y,txt(-325,-32,rows[i].label,33,ink,'start',388)+txt(325,-32,rows[i].display,41,a,'end',232)+rect(-325,0,650,49,muted,10)+rect(-325,0,650*rows[i].value/max*inn(3*t-i*.27),49,a,10));
  if(k==='rank'||k==='bars')rows.forEach((r,i)=>put(bar(0,180*(i-(rows.length-1)/2+(k==='rank'?beat*(rows.filter(x=>x.value>r.value).length-i):0)),i)));
  if(k==='columns')rows.forEach((r,i)=>{const h=420*inn(3*t-i*.3)*r.value/max;put(group(610*(i+.5)/rows.length-305,194,rect(-65,-h,130,h,i?a:ink,10)+txt(0,54,r.label,31,ink,'middle',189)+txt(0,-h-26,r.display,40,a,'middle',172)))});
  if(k==='slope')put(flow(-260,160-320*rows[0].value/max,260,160-320*rows[1].value/max,beat)+rep(2,i=>label(i*520-260,60-320*rows[i].value/max,rows[i].display,215)+txt(i*520-260,261,rows[i].label,40,ink,'middle',255)));
  if(k==='counter')put(group(0,0,ring(300,80)+txt(0,24,rows[beat>.5?1:0].display,114,a,'middle',530)+txt(0,104,rows[beat>.5?1:0].label,43,ink,'middle',400)+group(0,0,dot(0,-299),beat*215)));
  put(txt(0,355,s.source,24,b));
 }
 if(f==='dev'){
  const editor=(x,y,w,h,name)=>group(x,y,card(0,0,w,h)+rep(3,i=>circle(34+i*32,38,8,[a,b,ink][i]))+line(0,75,w,75,muted)+txt(w-29,50,name,26,b,'end',w-154,true));
  const code=s.code||A;
  if(k==='terminal')put(editor(-370,-215,740,430,code===A?'CONCEPT':'INPUT')+txt(-326,-8,'› '+code.slice(0,Math.round(26*(opening?1:enter))),40,a,'start',576,true)+rect(288,-41,21,42,beat>.85?b:a)+txt(-323,96,'Preview only',33,b,'start',540,true));
  if(k==='tree')put(editor(-360,-310,720,620,'NAVIGATOR')+line(-275,-145,-275,188)+rep(3,i=>group(-273,i*145-116,line(0,0,75,0)+rect(76,-38,380,76,i===Math.floor(t*2.99)?a:muted,11)+txt(100,12,labels[i],36,i===Math.floor(t*2.99)?bg:ink,'start',335,true),0,inn(5*t-i*.55))));
  if(k==='request')put(editor(-340,-287,680,192,'REQUEST')+txt(0,-145,A,44,a)+flow(-130,-90,-130,100,beat)+flow(130,100,130,-90,t)+editor(-340,100,680,192,'RESPONSE')+txt(0,243,C,44));
  if(k==='diff')put(rep(2,i=>group(0,i*308-160,editor(-340,-112,680,224,i?'FOCUS':'CONTEXT')+txt(-297,49,(i?'+ ':'− ')+labels[i*2],47,i?a:'#fc9a93','start',585,true),0,i?.94+.06*beat:1)));
  if(k==='editor'&&s.code)put(editor(-385,-255,770,510,'SOURCE EXCERPT')+txt(-327,-40,s.code.split(' ')[0],39,a,'start',575,true)+txt(-300,42,s.code.split(' ').slice(1).join(' '),38,ink,'start',599,true)+line(-325,104,-324+590*beat,104,a,7)+txt(-320,180,'Illustrative input',28,b,'start',500,true));
  if(k==='editor'&&!s.code)put(editor(-385,-294,770,588,'SOURCE')+rep(5,i=>group(-320,-146+i*86,txt(0,0,String(i+1),28,b)+rect(45,-26,55+i*9,28,i%2?a:'#ad9bff',5)+rect(134+i*8,-26,210-i*17,28,muted,5)+rect(389,-26,70+30*i,28,b,5),0,1,ease(6*t-i*.45)))+label(0,245,B,510));
 }
 if(f==='documentary'){
  const frame=(x,y,w,h,r)=>group(x,y,rect(-w/2,-h/2,w,h,'#152b42')+group(0,0,portrait()||rep(11,i=>rect(i*56-303,-140*cos(i*3+spin)-42,48,264+140*cos(i*3+spin),i%3?'#356581':'#81aabc')),0,Math.min(w/660,h/540)*(.92+.07*t)),r);
  if(k==='archive')put(rep(3,i=>frame((i-1)*73,(i-1)*90,535,346,dir*(i-1)*(5+5*t)))+label(20,223,B,392));
  if(k==='timeline')put(line(-285,-286,-285,286,b)+rep(3,i=>group(-285,213*(i-1),dot(0,0)+txt(62,12,labels[i],54,ink,'start',512),0,1,inn(5*t-i)))+circle(-285,t*510-255,38));
  if(k==='pan')put(frame(-21+42*t,-46,725,432,0)+rect(-368,-68,736,40,a)+txt(0,275,A,89));
  if(k==='press')put(rect(-335,-280,670,560,ink)+txt(0,-145,A,86,bg,'middle',568)+rep(6,i=>line(-272,-83+52*i,-270+inn(t*5-i*.3)*(500-i%2*70),-83+52*i,bg,14))+group(102,119,label(0,0,C,399),-12,beat));
  if(k==='split')put(frame(-190,-80*t,331,510,-3)+frame(190,80*t,331,510,3)+line(-15,-329,15,329,a,11)+label(0,3,B,360));
 }
 if(!art.length)throw Error('unknown component');
 const W=wide?1920:1080,H=wide?1080:1920, cx=wide?1382:512, cy=wide?483:f==='product'?531:f==='documentary'?512:f==='type'?748:860;
 const cam=({'push':1-.13*(1-t),'drift':1,'orbit':.96+.035*pulse,'crane':.96,'snap':.94+.06*beat})[s.camera]||1;
 const scene=group(cx+(s.camera==='drift'?dir*38*(t-.5):0),cy+(s.camera==='crane'?62*(.5-t):0),art.join(''),s.camera==='orbit'?dir*4*pulse:0,cam*(wide?.98:1.01));
 const heads=String(s.headline||'').split(' ').filter(Boolean);let split=Math.max(1,Math.ceil(heads.length/2)),best=1e9;
 for(let i=1;i<heads.length;i++){const diff=Math.abs(heads.slice(0,i).join(' ').length-heads.slice(i).join(' ').length);if(diff<best){best=diff;split=i;}}
 if(heads[split]&&/^(up|out|off|on|in|to)$/i.test(heads[split])&&split+1<heads.length)split+=1;
 const section=s.purpose==='cta'?'NEXT STEP':s.purpose==='conclusion'?'TAKEAWAY':({product:'DESIGN NOTES',documentary:'FIELD NOTES',hud:'SYSTEM VIEW',dev:'DEVELOPER DESK',data:'MEASURED',iso:'HOW IT WORKS',type:'IN BRIEF'})[f];
 const header=group(92,wide?374:f==='product'?1090:f==='documentary'?1040:f==='type'?292:347,txt(0,-104,section,31,a,'start',750,true)+[heads.slice(0,split),heads.slice(split)].map((part,i)=>group(0,i*110+(opening?0:22*(1-enter)),txt(0,0,part.join(' '),103,ink,'start',wide?780:830),0,1,opening?1:ease(7*t+.3-i*.28))).join(''));
 const l=enter,clip=opening||s.transition==='cut'||s.transition==='none'?rect(0,0,W,H,'white'):s.transition==='iris'?circle(W/2,H/2,1300*l,'white','none'):s.transition==='shutter'?rect(0,H*(1-l)/2,W,H*l,'white'):s.transition==='wipe'?rect(0,0,W*l,H,'white'):rect(0,0,W,H,'white');
 const accent=f==='dev'?rep(12,i=>line(95+62*i,535,119+62*i,535,i/12<t?a:muted,6)):f==='documentary'?line(91,907,883,907,ink,6):f==='iso'?rep(9,i=>line(98+i*86,560,98+i*86,586,muted,4)):'';
 const stage=rect(0,0,W,H,bg)+(wide?'':accent)+(s.credit?txt(92,wide?870:1560,s.credit,26,b,'start',790):'')+group(92,wide?110:118,rect(0,-35,49,49,a,13)+path('M12 -1L24 -18L36 -1M24 -18V6',bg,5)+txt(72,4,'FetchUp',44,ink,'start'))+'<g class="motion-headline">'+header+'</g>'+scene+rect(91,wide?908:1480,wide?1738:802,5,muted)+rect(91,wide?908:1480,(wide?1738:802)*t,5,a);
 const slideX=opening||s.transition!=='slide'?0:dir*310*(1-enter), zoom=opening||s.transition!=='zoom'?1:.87+.13*enter;
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+W+' '+H+'" width="100%" height="100%"><defs><linearGradient id="glass" x2="1" y2="1"><stop stop-color="#243956"/><stop offset="1" stop-color="#0d192a"/></linearGradient><linearGradient id="metal"><stop stop-color="#929da9"/><stop offset=".43" stop-color="#e6e9ff"/><stop offset=".64" stop-color="#6c79a9"/><stop offset="1" stop-color="#ded7fa"/></linearGradient><linearGradient id="fade"><stop stop-color="'+a+'" stop-opacity=".6"/><stop offset="1" stop-color="'+a+'" stop-opacity=".03"/></linearGradient><radialGradient id="halo"><stop stop-color="#6960cf"/><stop offset="1" stop-color="'+bg+'"/></radialGradient><clipPath id="reveal">'+clip+'</clipPath></defs>'+rect(0,0,W,H,bg)+'<g clip-path="url(#reveal)">'+group(slideX,0,stage,0,zoom)+'</g></svg>';
}
