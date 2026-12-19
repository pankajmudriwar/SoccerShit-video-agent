import React from 'react';
import {AbsoluteFill,useCurrentFrame} from 'remotion';
import type {LongformProps} from './types';
import shots from './episode.json';

const navy='#101931', blue='#2345e8', paper='#f7f5ea', lime='#d7ff48', red='#ff6945', sky='#adcbff';
const clamp=(n:number)=>Math.min(1,Math.max(0,n));
const ease=(n:number)=>1-(1-clamp(n))**3;
const wave=(n:number)=>Math.sin(n*2*Math.PI);
const rect=(x:number,y:number,w:number,h:number,fill:string,r=24)=><rect x={x} y={y} width={w} height={h} rx={r} fill={fill}/>;
const dot=(cx:number,cy:number,r:number,fill:string)=><circle {...{cx,cy,r,fill}}/>;
const line=(d:string,stroke:string,strokeWidth=12)=><path {...{d,stroke,strokeWidth}} fill="none" strokeLinejoin="round" strokeLinecap="round"/>;
const type=(x:number,y:number,value:string,size:number,color:string,max=950,mono=false,anchor:'start'|'middle'|'end'='middle')=>
  <text x={x} y={y} fontFamily={mono?'monospace':'Arial, sans-serif'} fontWeight={mono?700:900} textAnchor={anchor}
   fontSize={Math.min(size,max/(Math.max(value.length,1)*(mono?.615:.56)))} letterSpacing={mono?1:-.045* Math.min(size,max/(value.length*.56))} fill={color}>{value}</text>;
const group=(x:number,y:number,body:React.ReactNode,scale=1,angle=0,opacity=1)=>
  <g opacity={opacity} transform={`translate(${x} ${y}) rotate(${angle}) scale(${scale})`}>{body}</g>;
const tick=(x:number,y:number,ok=true)=>group(x,y,<>{dot(0,0,47,ok?lime:red)}{line(ok?'M-22 0l16 16 28 -34':'M-16 -16l32 32m0 -32 -32 32',navy,11)}</>);
const jacket=(color:string)=><>
  <path d="M-44 -108L-102 -79 -147 48 -94 75 -72 12 -78 115H78L72 12 94 75 147 48 102 -79 44 -108Z" fill={color} stroke={navy} strokeWidth="9" strokeLinejoin="round"/>
  <path d="M-44 -108H44L0 -48Z" fill={paper} stroke={navy} strokeWidth="8"/>
  {line('M0 -48V110M-55 53l25 -20M55 53l-25 -20',navy,8)}
  {rect(0,-36,14,24,navy,2)}
</>;
const envelope=<>{rect(-87,-58,174,116,lime,14)}{line('M-81 -48L0 10 81 -48',navy,9)}</>;
const ticket=(id:string,color=lime)=><>
  {rect(-262,-119,524,238,color,26)}{dot(-262,0,29,navy)}{dot(262,0,29,navy)}
  <path d="M112 -118V118" stroke={navy} strokeWidth="6" strokeDasharray="12 11"/>
  {type(-70,-52,'RETURN',32,navy,268,true)}{type(-70,60,id,110,navy,255)}
  {Array.from({length:12},(_,i)=><rect key={i} x={135+8*i} y={-80} width={i%3?3:7} height={160} fill={navy}/>)}
</>;
const stamp=(text:string,color:string)=><>{rect(-294,-61,588,122,color,13)}{type(0,22,text,60,navy,528,true)}</>;
const heads=['THE MYSTERY','THE LOST REPLY','THE EXTRA $50','ONE TICKET','A SECOND RETURN','THE TEST'];
const pageColors=[blue,paper,navy,paper,blue,navy,paper];

function illustration(kind:string,i:number,p:number,t:number,fg:string,accent:string,bg:string){
  const show=(at:number)=>ease((p-at)*6);
  const float=wave(t/4)*14;
  const dark=bg===navy?'#253459':navy;
  const result=(value:string,color=lime,at=.56)=>group(450,511+35*(1-show(at)),stamp(value,color),.82+.18*show(at),-4+float*.12,show(at));
  const edge=bg===paper?blue:sky;
  const face=(x:number,y:number,caption:string,mode='person')=>group(x,y,<>{rect(-102,-104,204,208,dark,38)}
    {mode==='person'?<>{dot(0,-32,36,sky)}<path d="M-64 66a64 62 0 0 1 128 0" fill={sky}/></>:mode==='store'?<>
      {[36,0,-36].map((yp,k)=><g key={k}>{rect(-65,yp,130,36,blue,0)}<ellipse cy={yp+36} rx={65} ry={21} fill={blue}/><ellipse cy={yp} rx={65} ry={21} fill={sky}/>{dot(-32,yp+29,5,lime)}</g>)}
      </>:<>{rect(-68,-46,136,100,sky,26)}{dot(-27,0,12,navy)}{dot(27,0,12,navy)}{line('M0 -50V-71',sky,9)}{dot(0,-72,11,lime)}</>}
    {type(0,166,caption,33,fg,240,true)}</>);
  if(kind==='receipt'||kind==='ledger0'||kind==='ledger1'||kind==='ledger2'||kind==='stack'){
    const num=kind==='ledger2'||i===40?2:kind==='ledger1'?1:0;
    const n=kind==='stack'?4:num;
    const step=i===40?.58:n>1?.57/n:.32;
    const count=Array.from({length:n},(_,k)=>show(.13+k*step)).reduce((a,b)=>a+b,0);
    return group(450,300,<>{rect(-354,-267,742,556,dark,20)}{rect(-376,-292,744,558,paper,17)}
      {type(-320,-217,'MAYA   /   ORDER  04',32,navy,620,true,'start')}
      {line('M-320 -184H307',navy,4)}
      {type(-320,-124,'4 jackets × $50',46,navy,460,false,'start')}{type(312,-124,'$200',48,navy,150,false,'end')}
      {kind==='receipt'?Array.from({length:4},(_,k)=><g key={k}>{group(-235+k*154,-10+float*.25,jacket(k===0?red:sky),.43,0,show(.06+k*.13))}</g>):null}
      {Array.from({length:n},(_,k)=><g key={k} opacity={show(.13+k*step)}>{rect(-323,-95+k*(n>2?41:75),636,n>2?38:67,k===1&&n===2&&i!==40?red:lime,8)}
      {type(-293,-95+k*(n>2?41:75)+(n>2?29:48),kind==='stack'?'Possible return '+(k+1):'Refund '+(k+1),n>2?29:40,navy,410,false,'start')}
      {type(290,-95+k*(n>2?41:75)+(n>2?29:48),'−$50',n>2?29:40,navy,147,false,'end')}</g>)}
      {line('M-320 93H307',navy,4)}{type(-320,191,kind==='receipt'?'Total':'Remaining',51,navy,300,false,'start')}
      {type(312,201,'$'+(200-50*Math.round(count)),96,blue,300,false,'end')}
    </>,.96+.04*p,-3+5*p);
  }
  if(kind==='jacket'||kind==='coat'){
    const count=i===1?1:i===28?2:1;
    return <>{line('M54 84H846',fg,10)}
      {[0,1,2,3].map(k=><g key={k}>{group(138+k*208,235+(k<count?show(.27)*112:0)+wave(t/4+k*.12)*11,<>
        {line('M0 -114v-32q-6 -19 11 -31',fg,8)}
        {jacket(k<count?red:sky)}</>,.67,k===0?-7+float*.43:float*.24)}</g>)}
      {kind==='coat'?group(530,383,ticket('#42'),.87,-8+float*.14,show(.23)):result(i===28?'RETURN 02':'RETURN 01',lime,.46)}
    </>;
  }
  if(['send','drop','reply','fork','replay'].includes(kind)){
    const back=kind==='reply',lost=kind==='drop'||back;
    const q=clamp((p-.08)*1.55),x=(back?-1:1)*((lost?225:464)*q-232);
    return <>{face(118,261,'AGENT','bot')}{face(782,261,'PAYMENTS','store')}
      <path d="M227 261H672" stroke={fg} strokeWidth="7" strokeDasharray="15 18" strokeDashoffset={t*(back?75:-75)}/>
      {kind==='fork'?<>
        {group(450,165,stamp('A  /  $200',lime),.65,0)}{group(450,357,stamp('B  /  $150',sky),.65,0,show(.2))}
        {result('TIMEOUT',red)}
      </>:<>
        {group(450+x,261-85*Math.sin(q*Math.PI)+float,envelope,.81,10*wave(p),lost?1-show(.59):1)}
        {lost?group(450,242,tick(0,0,false),1.48,0,show(.6)):null}
        {result(lost?(back?'REPLY LOST':'NOT RECEIVED'):kind==='replay'?'SAME TICKET':i===2?'AWAITING REPLY':'DELIVERED',lost?red:lime,.62)}
      </>}
    </>;
  }
  if(kind==='timeout'||kind==='clock'||kind==='rewind'||kind==='restart'){
    const clock=kind==='clock',reverse=kind==='rewind';
    return <>{dot(447,274,236,dark)}
      {Array.from({length:48},(_,k)=><g key={k} transform={`rotate(${k*7.5} 447 274)`}>
        {rect(441,49,12,k%4?21:42,k/48<=p?(clock?lime:red):sky,5)}</g>)}
      {group(447,274,line('M0 0V-166',sky,16),1,(reverse?-1:1)*p*600)}
      {dot(447,274,108,dark)}
      {type(447,303,clock?(i===34?'?':'24h'):reverse?'↶':kind==='restart'?'↻':'?',97,paper,193)}
      {result(clock?(i===34?'KEY LIFETIME':'MINIMUM AGE'):reverse?'REPLAY':kind==='restart'?'LOAD RECORD':'UNKNOWN',clock?lime:red)}
    </>;
  }
  if(kind==='ticket'||kind==='two'||kind==='key'){
    const two=kind==='two',extra=two&&i===17;
    return <>{group(450,265+float-81*show(.32),ticket('#42'),1.21,4-9*p)}
      {two?group(448,434-float,ticket(extra?'NEW':'#43',extra?red:sky),1.12,-6+9*p,show(.4)):null}
      {!two&&result(kind==='key'?(i===36?'SAME INPUTS':'SAME KEY'):'ONE DECISION',sky,.34)}
    </>;
  }
  if(kind==='lock'||kind==='human'){
    return <>{face(130,189,'WORKER A','bot')}{face(770,189,kind==='human'?'REVIEWER':'WORKER B',kind==='human'?'person':'bot')}
      {line('M266 190H634',fg,6)}{group(450+149*wave(t/5),189,envelope,.51)}
      {group(450,420+float,ticket('#42'),.77,0,show(.2))}
      {group(640,454,tick(0,0),1,0,show(.65))}</>;
  }
  if(kind==='compare'){
    const separate=i===30;
    return <>{[0,1].map(k=><g key={k}>{group(231+444*k,290+float*(k?1:-1),<>
      {rect(-205,-215,410,430,dark,30)}
      {type(0,-130,separate?'RETURN 0'+(k+1):k?'SAME KEY':'FRESH KEY',36,sky,350,true)}
      {type(0,17,separate?'$50':k?'$150':'$100',117,paper,343)}
      {rect(-170,80,340,90,k||separate?lime:red,13)}
      {type(0,140,separate?'#'+(42+k):k?'1 refund':'2 refunds',49,navy,296)}
    </>,.97,0,k?show(.24):1)}</g>)}</>;
  }
  const items:Record<string,string[]>={choice:['Send again','Assume failure','Check the ledger'],save:i===32?['Return approved','Claim once','Load existing ID']:['Ticket 42','Refund $50','Status pending'],cache:i===37?['Error saved','Same error','Verify the ledger']:['Same request','Stored status','Original response'],test:['Drop the reply','Restart worker','Replay ticket 42'],check:['Save one ID','Reuse on retry','Verify the ledger']};
  return <>{items[kind].map((value,k)=><g key={k}>{group(446+float*(k%2?-1:1),111+k*181,<>
    {rect(-398,-76,796,152,k===2?accent:dark,22)}
    {dot(-305,0,43,k===2?bg:lime)}
    {type(-305,14,String(k+1),40,k===2?accent:navy,80)}
    {type(-235,19,value,58,k===2?bg:paper,589,false,'start')}
  </>,1,0,k?show(k*.27):1)}</g>)}</>;
}

export function Page({t,props}:{t:number,props:LongformProps}){
  const i=shots.reduce((n,s,k)=>s.start<=t?k:n,0);
  const shot=shots[i],age=Math.max(0,t-shot.start),p=clamp(age/(shot.end-shot.start));
  const bg=pageColors[(i+Math.floor(i/7)*2)%7],fg=bg===paper?navy:paper,accent=bg===paper?blue:lime;
  const cap=props.caption_groups?.find(g=>t>=g.start_sec-.025&&t<g.end_sec+.06);
  const length=cap?.words.map(w=>w.w).join(' ').length||0;
  const angle=wave(age/6)*1.1;
  const zoom=.92+.075*ease(age*1.6)+.072*p;
  const art=illustration(shot.kind,i,p,age,fg,accent,bg);
  const slide=(1-ease(age*2.2))*56;
  const mirror=i%4===3 || i%4===2;
  const x=mirror?1072:84;
  const edge=mirror?505:1375;
  const progress=clamp(t/props.total_duration_sec);
  return <AbsoluteFill style={{backgroundColor:bg}}>
    <svg width="1920" height="1080" viewBox="0 0 1920 1080">
      {rect(80,46,1760,7,fg,3)}{rect(80,46,1760*progress,7,red,3)}
      {dot(98,111,13,accent)}{type(134,122,'OPENSTACK DAILY',31,fg,481,true,'start')}
      {type(1836,122,'0'+(Math.floor(i/7)+1)+'   /   '+heads[Math.floor(i/7)],31,fg,750,true,'end')}
      {line('M82 158H1838',fg,3)}
      {group(x,475-slide,<>
        {type(0,-144,'CASE  042    /    SIMULATION',27,fg,580,true,'start')}
        {type(0,0,shot.top,127,fg,750,false,'start')}
        {type(0,129+slide,shot.bottom,127,accent,750,false,'start')}
        {rect(1,213,385,11,fg,4)}{rect(1,213,385*p,11,red,4)}
        {type(422,229,String(i+1).padStart(2,'0')+'  /  42',27,fg,250,true,'start')}
      </>)}
      {group(edge+wave(age/5)*13,512+wave(age/4)*16,group(-450,-300,art),zoom,angle)}
      {line('M82 875H1838',fg,3)}
      {cap&&<text x={960} y={988} textAnchor="middle" fontWeight="900" fontSize={Math.min(62,1650/(.57*length))} fontFamily="Arial, sans-serif" letterSpacing="-1.6">
        {cap.words.map((w,k)=><tspan key={k} fill={t>=w.start-.02&&t<=w.end+.04?accent:fg}>{(k?' ':'')+w.w}</tspan>)}
      </text>}
      {i>0&&age<.32&&<circle cx={mirror?480:1420} cy={500} r={1700*(1-ease(age/.32))} fill={pageColors[(i-1+Math.floor((i-1)/7)*2)%7]}/>}
    </svg>
  </AbsoluteFill>;
}
export function Thumbnail(){
 return <svg width="1280" height="720" viewBox="0 0 1280 720">
   {rect(0,0,1280,720,blue,0)}
   {dot(78,82,16,lime)}{type(114,95,'AI AGENTS',39,paper,610,true,'start')}
   {type(48,360,'$50',284,paper,614,false,'start')}
   {type(48,570,'TWICE?',166,lime,602,false,'start')}
   {group(946,262,ticket('#42',sky),1.02,-11)}
   {group(975,444,ticket('#42'),.97,9)}
   {group(1077,524,tick(0,0,false),1.65)}
   {line('M62 644H1216',paper,5)}
 </svg>
}
export const InsiderForceLongform:React.FC<LongformProps>=props=>{
  const frame=useCurrentFrame();
  return <Page t={frame/props.fps} props={props}/>;
};
