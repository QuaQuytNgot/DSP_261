"use strict";
const english=document.documentElement.lang==="en";
const tr=(vi,en)=>english?en:vi;
const el = id => document.getElementById(id);
const fmt = (n,k=3) => n == null ? "—" : n.toFixed(k).replace(".",english?".":",");
const colors=["#b7652c","#132440","#008573","#2456ef","#774bb0"];
const labels=[tr("Chưa lọc","Unfiltered"),tr("Chuyển động thật","True motion"),tr("Lọc chuẩn","Reference"),tr("Lọc thích nghi","Adaptive"),"RLS"];
const methods={B0:tr("Không lọc","Unfiltered"),B1:tr("Lọc chuẩn","Reference"),rls100:tr("Lọc theo động cơ","Motor-based"),motion_fir:tr("Lọc thích nghi","Adaptive")};
const units=s=>s==="gyro"?"°/s":"m/s²";

function context(id){
  const c=el(id), w=c.clientWidth, h=c.clientHeight, ratio=window.devicePixelRatio||1;
  c.width=w*ratio;c.height=h*ratio;
  const g=c.getContext("2d");
  g.scale(ratio,ratio);g.font="12px Arial";g.fillStyle="#455975";
  return {g,w,h};
}
function line(g,x,y,a,b,color="#dce4ee"){
  g.beginPath();g.moveTo(x,y);g.lineTo(a,b);g.strokeStyle=color;g.lineWidth=1;g.stroke();
}
function curve(g,values,x,y,color,width){
  g.beginPath();values.forEach((v,i)=>g.lineTo(x(i),y(v)));
  g.strokeStyle=color;g.lineWidth=width;g.stroke();
}
function axes(id,lo,hi,right,xUnit,yUnit,background){
  const {g,w,h}=context(id), x=n=>54+(w-69)*n/right, y=v=>h-37-(h-68)*(v-lo)/(hi-lo);
  if(background)background(g,x,y);
  g.fillStyle="#455975";g.fillText(yUnit,4,16);
  g.textAlign="right";
  for(let i=0;i<=4;i++){
    const v=lo+(hi-lo)*i/4;
    line(g,x(0),y(v),x(right),y(v));
    g.fillText(fmt(v,hi-lo<2?2:hi-lo<12?1:0),48,y(v)+4);
  }
  const count=w<500?2:5;
  for(let i=0;i<=count;i++){
    const v=right*i/count;
    line(g,x(v),y(lo),x(v),y(hi),"#e8eef6");
    g.textAlign=i===count?"right":"center";
    g.fillText(Number(v.toFixed(2)).toLocaleString(english?"en-US":"vi-VN")+" "+xUnit,x(v),h-13);
  }
  g.textAlign="left";
  return {g,x,y};
}
let spectral=false;
const active=[true,true,true,true,false];
function legend(){
  el("legend").replaceChildren();
  labels.forEach((label,i)=>{
    if(i===2&&el("compare").value==="B0")return;
    const l=document.createElement("label"), box=document.createElement("input");
    box.type="checkbox";box.checked=active[i];box.style.accentColor=colors[i];
    box.onchange=()=>{
      active[i]=box.checked;
      if(!visible().length)active[i]=box.checked=true;
      plot();
    };
    l.append(box,label);el("legend").append(l);
  });
}
const visible=()=>[0,2,4,3,1].filter(i=>active[i]&&(i!==2||el("compare").value==="B1"));
// Small, independent per-flight scripts also work when opening index.html offline.
const signals=Object.create(null), loading=new Set();
const labFlight=()=>el("flight").value.includes("/")?el("flight").value:"1C/ringdown/"+el("flight").value;
function requestTrace(key,canvas,read){
  context(canvas);
  el(read).textContent=tr("Đang tải tín hiệu…","Loading signals…");
  if(loading.has(key))return;
  loading.add(key);
  const script=document.createElement("script");
  script.src="web/signals/"+scores[key].file;
  script.onload=()=>{
    loading.delete(key);
    if(labFlight()===key)plot();
    if(el("case").value===key)trace();
  };
  script.onerror=()=>{
    loading.delete(key);
    const message=tr("Không tải được tín hiệu. Hãy chọn lại ca.","Signal unavailable. Select this flight again.");
    if(labFlight()===key)el("readout").textContent=message;
    if(el("case").value===key)el("traceRead").textContent=message;
  };
  document.head.append(script);
}
function drawSignal(canvas,read,key,sensor,axis,psd,ids,cursor){
  if(!signals[key])return requestTrace(key,canvas,read);
  const [start,time,power]=signals[key][(sensor==="acc"?3:0)+axis];
  const a=psd?power:time, u=units(sensor), fs=scores[key].fs;
  const upper=Math.min(1000,.45*fs),right=psd?fs/2:1000;
  let lo=Math.min(...ids.map(i=>Math.min(...a[i]))),hi=Math.max(...ids.map(i=>Math.max(...a[i])));
  const pad=Math.max((hi-lo)*.08,.01);
  lo-=pad;hi+=pad;
  const {g,x,y}=axes(canvas,lo,hi,right,psd?"Hz":"ms",psd?"PSD · dB · ("+u+")²/Hz":u,psd?(ctx,X,Y)=>{
    ctx.fillStyle="#dbe9ff";ctx.fillRect(X(0),Y(hi),X(80)-X(0),Y(lo)-Y(hi));
    ctx.fillStyle="#e5f7f1";ctx.fillRect(X(100),Y(hi),X(upper)-X(100),Y(lo)-Y(hi));
  }:null);
  const pos=n=>x(psd?n:n*1000/fs);
  ids.forEach(i=>{
    if(i===1)g.setLineDash([6,4]);
    curve(g,a[i],pos,y,colors[i],i===3?2.6:1.35);
    g.setLineDash([]);
  });
  const output=el(read);
  output.textContent=psd?tr("Phổ Welch toàn bản ghi","Full-record Welch PSD")+" · M1 0–80 Hz · M3 100–"+upper+" Hz":
    fmt(start)+"–"+fmt(start+1)+" s · "+tr("Rê chuột hoặc chạm để đọc từng mẫu.","Hover or tap to inspect samples.");
  if(cursor!=null){
    const n=clamp(Math.round((cursor-x(0))/(x(right)-x(0))*(psd?fs/2:fs)),0,a[0].length-1);
    line(g,pos(n),y(lo),pos(n),y(hi),"#50627a");
    output.textContent=(psd?n+" Hz":fmt(start+n/fs,4)+" s")+" · "+ids.map(i=>labels[i]+" "+fmt(a[i][n])).join("  /  ");
  }
}
function trace(cursor){
  const index={B0:0,B1:2,motion_fir:3,rls100:4}[el("method").value];
  const ids=[...new Set([0,index,1])];
  el("traceKey").innerHTML=ids.map(i=>'<b style="color:'+colors[i]+'">'+(i===1?"┄ ":"━ ")+labels[i]+'</b>').join("　");
  drawSignal("trace","traceRead",el("case").value,el("measure").value,el("traceAxis").selectedIndex,
    el("traceFreq").getAttribute("aria-pressed")==="true",ids,cursor);
}
el("traceAxis").onchange=()=>trace();
for(const mode of ["traceFreq","traceTime"])el(mode).onclick=()=>{
  for(const id of ["traceFreq","traceTime"])el(id).setAttribute("aria-pressed",id===mode);
  trace();
};
el("trace").onpointermove=el("trace").onpointerdown=e=>trace(e.offsetX);
el("trace").onpointerleave=()=>trace();
el("openLab").onclick=()=>{
  const key=el("case").value;
  el("flight").value=key.startsWith("1C/")?key.split("/").pop():key;
  el("axis").value=el("traceAxis").value;
  el("sensor").value=el("measure").value;
  el("compare").value="B1";
  active.fill(true);
  active[4]=el("method").value==="rls100";
  legend();
  el(el("traceFreq").getAttribute("aria-pressed")==="true"?"freq":"time").click();
};
function plot(cursor){
  const name=labFlight(),s=el("sensor").value,compare=el("compare").value;
  drawSignal("plot","readout",name,s,el("axis").selectedIndex,spectral,visible(),cursor);
  const row=scores[name][s],fir=row.motion_fir,u=units(s);
  el("numbers").innerHTML=[tr("Sai số chuyển động (","Motion error (")+u+")",tr("Độ trễ (ms)","Delay (ms)"),"M3 (dB)"].map((title,i)=>"<div>"+title+"<strong>"+fmt(fir[i+3])+"</strong>"+methods[compare]+" · "+fmt(row[compare][i+3])+"</div>").join("");
  el("explain").textContent=verdict(row,"motion_fir",s)+tr(" Sai số chuyển động "," Motion error is ")+(fir[3]<row[compare][3]?tr("thấp","lower"):tr("cao","higher"))+tr(" hơn khi "," than with ")+methods[compare].toLowerCase()+".";
}
for(const id of ["flight","sensor","axis","compare"])el(id).onchange=()=>{
  if(id==="compare")active[el("compare").value==="B0"?0:2]=true;
  legend();plot();
};
for(const id of ["time","freq"])el(id).onclick=()=>{
  spectral=id==="freq";
  for(const mode of ["time","freq"])el(mode).setAttribute("aria-pressed",mode===id);
  plot();
};
el("plot").onpointermove=e=>plot(e.offsetX);
el("plot").onpointerdown=e=>plot(e.offsetX);
el("plot").onpointerleave=()=>plot();
function pulse(){
  const {g,w,h}=context("pulse"),tau=+el("tau").value;
  el("tauLabel").textContent=tau+" ms";
  line(g,0,h/2,w,h/2);
  curve(g,Array.from({length:1001},(_,i)=>Math.exp(-i*.5/tau)*Math.sin(i*.075*Math.PI)),i=>w*i/1000,v=>h*(.5-.46*v),colors[3],1.6);
}
// The trace holds outputs from the three Python FIR branches before mixing.
const model=el("model"), moment=el("moment");
const branches=[
  [tr("Chậm","Slow"),tr("Làm mượt khi ít chuyển động","Smooths small movements"),"#60ceff","#09679b"],
  [tr("Giữa","Middle"),tr("Cân bằng độ mượt và độ trễ","Balances smoothing and delay"),"#54edbf","#007859"],
  [tr("Nhanh","Fast"),tr("Bám sát cú đổi hướng","Follows rapid turns"),"#ffbc76","#ad5005"]
];
let yaw=.32, pitch=.38, drag=null;
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));

function renderLayers(sample,weights){
  const {g,w,h}=context("model");
  // Orthographic camera. Rotate the time axis around the vertical axis.
  g.scale(w/680,h/435);
  const sin=Math.sin(yaw),cos=Math.cos(yaw);
  function project(x,y,z){
    return [340+x*cos-z*sin,217+y*Math.cos(pitch)+(x*sin+z*cos)*Math.sin(pitch)];
  }
  function path(points,color,width,fill){
    g.beginPath();
    for(const p of points) g.lineTo(...p);
    if(fill){g.closePath();g.fillStyle=fill;g.fill()}
    g.strokeStyle=color;g.lineWidth=width;g.stroke();
  }
  function dot([x,y],color,r){
    g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.fillStyle=color;g.fill();
  }
  const size=w<460?23:17;
  const out=[615,217],input=[65,217];
  branches.forEach(([name,desc,color],i)=>{
    const y=(i-1)*139;
    const p=(x,z,dy=0)=>project(x,y+dy,z);
    const left=p(-201,0),right=p(201,0),gain=weights[i];
    const wire=[right,[right[0]+18,right[1]],[592,217],out];
    path([input,[88,217],[left[0]-18,left[1]],left],"#6283b6",2);
    path(wire,color,1.3+gain*7);
    const top=[p(-201,-66),p(201,-66),p(201,66),p(-201,66)];
    const front=yaw>=0?1:3;
    const side=front===1?2:0;
    path([top[front],top[side],top[side].map((v,k)=>v+k*10),top[front].map((v,k)=>v+k*10)],color+"8c",1,"#203759");
    path([top[2],top[3],p(-201,66,11),p(201,66,11)],color+"99",1,"#0a182e");
    path(top,color,1.3,"#112847");
    path(top,color+"55",1,color+Math.round(12+gain*55).toString(16).padStart(2,"0"));
    for(let j=-5;j<=5;j++)path([p(j*36,-66),p(j*36,66)],color+"38",1);
    for(let z=-44;z<=44;z+=22)path([p(-201,z),p(201,z)],color+"38",1);
    const wave=[];
    for(let j=0;j<=500;j++){
      wave.push(p(-187+374*j/500,0,-motionTrace[i+1][sample-500+j]*30));
    }
    g.shadowColor=color;g.shadowBlur=3+gain*12;
    path(wave,color,2+gain*2.5);
    dot(wave[500],color,6);dot(wave[500],"#fff",3);g.shadowBlur=0;
    const [tx,ty]=p(-170,66,11);
    g.font="bold "+size+"px Arial";g.fillStyle=color;g.textAlign="left";
    g.fillText(name+"  "+fmt(gain*100,1)+"%",tx,ty+size+4);
  });
  [input,out].forEach(([x,y],i)=>{
    dot([x,y],"#244879",18);dot([x,y],"#d7f3ff",6);
    g.fillStyle="#edf6ff";g.font="bold "+size+"px Arial";g.textAlign="center";
    g.fillText(i?tr("Đầu ra","Output"):tr("Đầu vào","Input"),x,y+46);
  });
}

function mix(){
  const n=+moment.value,energy=motionTrace[0][n];
  document.querySelectorAll("[data-sample]").forEach(btn=>btn.setAttribute("aria-pressed",+btn.dataset.sample===n));
  const gain=t=>energy/(energy+t*t);
  const a=gain(.002),b=gain(.35),weights=[1-a,a*(1-b),a*b];
  const values=motionTrace.slice(1).map(trace=>trace[n]);
  const sum=weights.reduce((s,v,i)=>s+v*values[i],0);
  const dominant=weights.indexOf(Math.max(...weights));
  el("stamp").textContent=fmt(41.25+n/2000,4)+" s";
  moment.setAttribute("aria-valuetext",el("stamp").textContent);
  el("dominant").textContent=tr("Nhánh ","The ")+branches[dominant][0].toLowerCase()+tr(" chiếm ưu thế"," branch leads");
  el("branches").innerHTML=branches.map(([name,desc,,ink],i)=>
    '<div style="--inkBranch:'+ink+'"><b>'+name+'</b><b>'+fmt(weights[i]*100,1)+'%</b><small>'+desc+'</small></div>').join("");
  el("mix").innerHTML=weights.map((v,i)=>'<div style="background:'+branches[i][3]+';width:'+v*100+'%"></div>').join("");
  el("answer").textContent=fmt(sum,5)+" rad/s";
  el("level").textContent=fmt(Math.sqrt(energy),5);
  el("gains").innerHTML=tr("0,002 rad/s → a = ","0.002 rad/s → a = ")+fmt(100*a,2)+tr("%<br>0,35 rad/s → b = ","%<br>0.35 rad/s → b = ")+fmt(100*b,2)+"%";
  el("terms").innerHTML=weights.map((v,i)=>'<div style="color:'+branches[i][3]+'">'+branches[i][0]+'<i>'+fmt(v*100,3)+'% × ('+fmt(values[i],5)+')</i></div>').join("");
  el("total").textContent="≈ "+el("answer").textContent;
  renderLayers(n,weights);
  renderDrone(n);
}
function rotate(x,y){
  yaw=clamp(x,-.38,.38);pitch=clamp(y,.2,.42);mix();
}
model.onpointerdown=e=>{
  model.setPointerCapture(e.pointerId);
  drag=[e.clientX,e.clientY,yaw,pitch];
};
model.onpointermove=e=>{
  if(drag)rotate(drag[2]+(e.clientX-drag[0])/200,drag[3]+(e.clientY-drag[1])/250);
};
model.onlostpointercapture=()=>{drag=null};
model.onkeydown=e=>{
  if(["ArrowLeft","ArrowRight"].includes(e.key)){
    e.preventDefault();rotate(yaw+(e.key==="ArrowLeft"?-.06:.06),pitch);
  }
};
el("rotateReset").onclick=()=>rotate(.32,.38);
let frame=0;
function pause(){
  cancelAnimationFrame(frame);frame=0;
  el("play").textContent=tr("▶ Phát chậm","▶ Slow play");
  el("play").setAttribute("aria-label",tr("Phát chậm đoạn bay","Play flight in slow motion"));
}
el("play").onclick=()=>{
  if(frame){pause();return}
  if(+moment.value===4500)moment.value=500;
  const start=performance.now(),first=+moment.value;
  el("play").textContent=tr("Ⅱ Tạm dừng","Ⅱ Pause");
  el("play").setAttribute("aria-label",tr("Tạm dừng","Pause"));
  function tick(now){
    moment.value=first+Math.round((now-start)*.4);
    mix();
    if(+moment.value>=4500)pause();
    else frame=requestAnimationFrame(tick);
  }
  frame=requestAnimationFrame(tick);
};
moment.oninput=()=>{pause();mix()};
document.querySelectorAll("[data-sample]").forEach(btn=>{
  btn.onclick=()=>{pause();moment.value=btn.dataset.sample;mix()};
});
el("tau").oninput=pulse;
let csv=[];
const names={
  COMMON:tr("Chuẩn chung","Common"),ringdown:tr("Rung tắt dần","Ringdown"),resonance_drift:tr("Cộng hưởng thay đổi","Drifting resonance"),
  rpm_telemetry:tr("Lỗi tốc độ động cơ","Motor telemetry fault"),demo:tr("Bay hỗn hợp","Mixed flight"),line:tr("Bay thẳng","Straight flight"),circle:tr("Bay vòng","Circular flight"),hover:tr("Bay treo","Hover"),
  t1_circle:tr("Bay vòng","Circular flight"),t2_line_osc:tr("Bay thẳng dao động","Oscillating straight flight"),t3_vertical_osc:tr("Dao động lên xuống","Vertical oscillation"),
  t4_random:tr("Bay ngẫu nhiên (chỉnh tham số)","Random flight (tuning)"),e1_lemniscate:tr("Bay hình số 8","Figure eight"),
  e2_spin_climb:tr("Xoay và leo cao","Spinning climb"),e3_random:tr("Bay ngẫu nhiên (kiểm thử)","Random flight (test)"),e4_side_osc:tr("Dao động ngang","Lateral oscillation"),
  motor_mismatch:tr("Sai lệch động cơ","Motor mismatch"),adv_none_hover:tr("Bay treo cơ bản","Basic hover"),adv_easy_hover:tr("Bay treo có nhiễu","Noisy hover"),
  adv_medium_straight_roll:tr("Bay thẳng và nghiêng","Straight flight with roll"),adv_hard_aggressive_mix:tr("Bay hỗn hợp mạnh","Aggressive mixed flight")
};
const pretty=k=>k.split("/").filter(part=>part!=="ADV-V01").map(part=>names[part]||part).join(" · ");
const status=r=>r[6]==="yes"?"PASS":r[6]==="no"?"FAIL":tr("Chỉ báo cáo","Report only");
function verdict(data,method,s){
  const r=data[method],limit=data.B1[5];
  const delay=r[4]==null?"M2 · N/A · "+tr("Chuyển động quá nhỏ để đo độ trễ.","Too little motion to measure delay."):
    tr("Độ trễ ","Delay of ")+fmt(r[4])+" ms "+(r[4]<=3?tr("nằm trong","is within"):tr("vượt","exceeds"))+tr(" giới hạn 3 ms."," the 3 ms limit.");
  const vibration=r[5]===limit?tr("bằng","equal to"):r[5]<limit?tr("thấp hơn","below"):tr("cao hơn","above");
  const reason=methods[method]+" · "+status(r)+". ";
  if(s==="acc")return reason+tr("Gia tốc kế không dùng để xét đạt. Rung còn lại ","Accelerometer scores do not affect the verdict. Residual vibration is ")+fmt(r[5],2)+" dB, "+vibration+tr(" mức chuẩn "," the reference of ")+fmt(limit,2)+" dB.";
  return reason+delay+tr(" Rung còn lại "," Residual vibration is ")+fmt(r[5],2)+" dB, "+vibration+tr(" mức chuẩn "," the reference of ")+fmt(limit,2)+" dB.";
}
const flights=Object.keys(scores);
const bySplit=split=>flights.filter(k=>{
  if(split==="all")return true;
  if(split==="cross")return scores[k].split==="test"&&!k.startsWith("1C/");
  if(["1A","1B","1C"].includes(split))return scores[k].split==="test"&&k.startsWith(split+"/");
  return scores[k].split===split;
});
const subsets={test:tr("Kiểm thử","Test"),cross:"Cross-test","1A":"1A · Cross-test","1B":"1B · Cross-test",
  "1C":"1C · Self-test",tune:tr("Hiệu chỉnh","Calibration"),common:"COMMON",all:tr("Tất cả","All")};
for(const [value,label] of Object.entries(subsets)){
  el("split").add(new Option(label+" · "+bySplit(value).length,value));
}
for(const key of flights){
  if(!key.startsWith("1C/"))el("flight").add(new Option(key,key));
}
function results(){
  const split=el("split").value,method=el("method").value,s=el("measure").value;
  const keys=bySplit(split);
  const previous=el("case").value;
  el("case").replaceChildren(...keys.map(k=>new Option(k,k)));
  if(keys.includes(previous))el("case").value=previous;
  let pass=0,sum=0;
  const unit=units(s);
  csv=[["dataset","split","method","sensor","unit","M0_x","M0_y","M0_z","M1","M2_ms","M3_db","B1_M3_db","verdict"]];
  el("rows").innerHTML=keys.map(k=>{
    const data=scores[k][s],r=data[method],ok=r[6]==="yes";
    sum+=r[3];if(ok)pass++;
    const group=scores[k].split==="test"?(k.startsWith("1C/")?"Self-test":"Cross-test"):scores[k].split==="tune"?"Calibration":"COMMON";
    csv.push([k,group,method,s,unit,...r.slice(0,6),data.B1[5],s==="gyro"?status(r):"N/A"]);
    const cells=[fmt(r[4]),fmt(r[5],2),fmt(data.B1[5],2),fmt(r[3],5),r.slice(0,3).map(x=>fmt(x,5)).join(" / ")];
    const cls=s==="acc"?"":ok?"good":"bad";
    return '<tr><td><button data-case="'+k+'" title="'+pretty(k)+'">'+k+'</button><small>'+group+'</small></td><td class="'+cls+'">'+status(r)+'</td>'+cells.map(v=>"<td>"+v+"</td>").join("")+"</tr>";
  }).join("");
  el("summary").textContent=(s==="gyro"?pass+"/"+keys.length+" PASS · "+(keys.length-pass)+" FAIL":tr("Gia tốc kế chỉ báo cáo","Accelerometer results only"))+tr(" · M1 trung bình "," · Mean M1 ")+fmt(sum/keys.length,5)+" "+unit+" · M0, M1 ("+unit+")";
  trade();
}
function trade(){
  const s=el("measure").value, data=scores[el("case").value][s], quiet=data.B1[4]==null;
  trace();
  for(const button of el("rows").querySelectorAll("button"))button.setAttribute("aria-pressed",button.dataset.case===el("case").value);
  el("verdict").classList.toggle("failed",data[el("method").value][6]==="no");
  el("verdict").textContent=verdict(data,el("method").value,s);
  const values=Object.values(data),lo=Math.floor(Math.min(...values.map(r=>r[5]))/5)*5-5;
  const max=quiet?4:Math.max(4,Math.ceil(Math.max(...values.map(r=>r[4])))+1);
  const {g,x,y}=axes("trade",lo,4,max,quiet?"":"ms","M3 (dB)",(ctx,X,Y)=>{
    if(s==="gyro"){
      ctx.fillStyle="#fff0ec";ctx.fillRect(X(0),Y(4),X(max)-X(0),Y(lo)-Y(4));
      ctx.fillStyle="#d8f3e9";ctx.fillRect(X(0),Y(data.B1[5]),X(quiet?max:3)-X(0),Y(lo)-Y(data.B1[5]));
    }
  });
  if(quiet){g.clearRect(0,235,el("trade").clientWidth,30);g.fillText("M2 · N/A",54,253)}
  if(!quiet&&s==="gyro"){
    g.setLineDash([4,3]);
    line(g,x(3),y(lo),x(3),y(data.B1[5]),"#087461");
    line(g,x(0),y(data.B1[5]),x(3),y(data.B1[5]),"#087461");
    g.setLineDash([]);
  }
  const points=[];
  Object.keys(methods).forEach((m,i)=>{
    const r=data[m],a=x(quiet?i+.5:r[4]),b=y(r[5]);
    const color=[colors[0],colors[2],colors[4],colors[3]][i];
    g.fillStyle=color;g.beginPath();g.arc(a,b,m===el("method").value?7:4,0,Math.PI*2);g.fill();
    let labelY=b-7;
    while(points.some(([u,v])=>Math.abs(a-u)<54&&Math.abs(labelY-v)<15))labelY+=16;
    points.push([a,labelY]);g.font="bold 13px Arial";const label=["B0","B1","RLS","FIR"][i];
    g.textAlign=a+g.measureText(label).width+8>x(max)?"right":"left";
    g.fillText(label,a+(g.textAlign==="right"?-7:7),labelY);
  });
  el("tradeNote").textContent=(quiet?tr("Độ trễ không xác định, các phương pháp được đặt cách đều. ","Delay is undefined. Methods are evenly spaced. "):tr("Trục ngang là độ trễ, trục dọc là mức rung còn lại. ","Horizontal axis: delay. Vertical axis: residual vibration. "))+(s==="gyro"?tr("Xanh lục là PASS, đỏ nhạt là FAIL.","Green indicates PASS and pale red indicates FAIL."):tr("Gia tốc kế chỉ báo cáo.","Accelerometer results only."));
}
for(const id of ["method","split","measure"])el(id).onchange=results;
el("case").onchange=trade;
el("rows").onclick=e=>{
  const key=e.target.dataset.case;
  if(!key)return;
  el("case").value=key;
  trade();
  el("case").focus({preventScroll:true});
  el("case").scrollIntoView({block:"center"});
};
el("download").onclick=()=>{
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob(["\uFEFF",csv.map(r=>r.join(",")).join("\n")],{type:"text/csv"}));
  a.download=["DSP-1C",el("split").value,el("measure").value,el("method").value].join("-")+".csv";
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
window.addEventListener("resize",()=>{plot();pulse();mix();trade()});

// Keep the current experiment when opening the other static language page.
const controls=["flight","sensor","axis","compare","tau","moment","method","split","measure","traceAxis"];
const state=new URLSearchParams(location.search);
for(const key of controls){
  const node=el(key),value=state.get(key);
  if(value!==null && (node.type==="range" || [...node.options].some(o=>o.value===value)))node.value=value;
}
legend();plot();pulse();mix();results();
if([...el("case").options].some(o=>o.value===state.get("case"))){
  el("case").value=state.get("case");trade();
}
if(state.get("trace")==="freq")el("traceFreq").click();
if(state.get("view")==="freq")el("freq").click();
el("language").onclick=()=>{
  const url=new URL(el("language").href);
  for(const key of [...controls,"case"])url.searchParams.set(key,el(key).value);
  url.searchParams.set("trace",el("traceFreq").getAttribute("aria-pressed")==="true"?"freq":"time");
  url.searchParams.set("view",spectral?"freq":"time");
  const current=[...document.querySelectorAll("section")].filter(s=>s.getBoundingClientRect().top<innerHeight*.42).pop();
  url.hash=current?.id||"top";
  el("language").href=url;
};
