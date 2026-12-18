"use strict";
const el = id => document.getElementById(id);
const fmt = (n,k=3) => n == null ? "—" : n.toFixed(k).replace(".",",");
const colors=["#b7652c","#132440","#008573","#2456ef"];
const labels=["Đo (B0)","Thật","B1","FIR thích nghi"];
const methods={B0:"B0",B1:"B1",rls100:"RLS",motion_fir:"FIR"};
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
    g.fillText(Number(v.toFixed(2)).toLocaleString("vi-VN")+" "+xUnit,x(v),h-13);
  }
  g.textAlign="left";
  return {g,x,y};
}
let spectral=false;
const active=[true,true,true,true];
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
const visible=()=>[0,2,3,1].filter(i=>active[i]&&(i!==2||el("compare").value==="B1"));
function plot(cursor){
  const name=el("flight").value,s=el("sensor").value,compare=el("compare").value;
  const [start,time,psd]=signals[name][(s==="acc"?3:0)+el("axis").selectedIndex];
  const a=spectral?psd:time, ids=visible(), u=units(s);
  let lo=Math.min(...ids.map(i=>Math.min(...a[i]))),hi=Math.max(...ids.map(i=>Math.max(...a[i])));
  const pad=Math.max((hi-lo)*.08,.01);
  lo-=pad;hi+=pad;
  const {g,x,y}=axes("plot",lo,hi,1000,spectral?"Hz":"ms",spectral?"dB · ("+u+")²/Hz":u,spectral?(ctx,X,Y)=>{
    ctx.fillStyle="#dbe9ff";ctx.fillRect(X(0),Y(hi),X(80)-X(0),Y(lo)-Y(hi));
    ctx.fillStyle="#e5f7f1";ctx.fillRect(X(100),Y(hi),X(900)-X(100),Y(lo)-Y(hi));
  }:null);
  ids.forEach(i=>{
    if(i===1)g.setLineDash([6,4]);
    curve(g,a[i],n=>x(spectral?n:n/2),y,colors[i],i===3?2.6:1.35);
    g.setLineDash([]);
  });
  const read=el("readout");
  read.textContent=spectral?"Xanh lam · 0–80 Hz (M1)     /     Xanh lục · 100–900 Hz (M3). PSD cho biết công suất phân bố theo tần số.":"Từ giây "+fmt(start)+" đến "+fmt(start+1)+" · Rê chuột hoặc chạm để đọc từng mẫu.";
  if(cursor!=null){
    const n=Math.max(0,Math.min(a[0].length-1,Math.round((cursor-x(0))/(x(1000)-x(0))*(spectral?1000:2000))));
    line(g,x(spectral?n:n/2),y(lo),x(spectral?n:n/2),y(hi),"#50627a");
    read.textContent=(spectral?n+" Hz":fmt(start+n/2000,4)+" s")+" · "+ids.map(i=>labels[i]+" "+fmt(a[i][n])).join("  /  ");
  }
  const row=scores["1C/ringdown/"+name][s],fir=row.motion_fir;
  el("numbers").innerHTML=["M1 · "+u,"M2 · ms","M3 · dB"].map((title,i)=>"<div>"+title+"<strong>"+fmt(fir[i+3])+"</strong>"+compare+" · "+fmt(row[compare][i+3])+"</div>").join("");
  el("explain").textContent="FIR thích nghi · "+(s==="acc"?"Gia tốc kế chỉ dùng để báo cáo.":fir[6]==="yes"?"Đạt điều kiện M2 và M3.":"Chưa đạt.")+" M1 "+(fir[3]<row[compare][3]?"thấp":"cao")+" hơn "+compare+".";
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
function mix(){
  const speed=10**el("speed").value, gain=t=>speed**2/(speed**2+t**2);
  const a=gain(.002),b=gain(.35),weights=[1-a,a*(1-b),a*b];
  el("speedLabel").textContent=fmt(speed,4)+" rad/s";
  const palette=["#18386e","#008573","#2456ef"];
  el("mix").innerHTML=weights.map((v,i)=>'<div style="background:'+palette[i]+';width:'+v*100+'%"></div>').join("");
  el("weights").innerHTML=weights.map((v,i)=>'<span style="color:'+palette[i]+'">'+["Chậm","Giữa","Nhanh"][i]+" "+fmt(v*100,1)+"%</span>").join("");
}
el("speed").oninput=mix;el("tau").oninput=pulse;
let csv=[];
const pretty=k=>k.replaceAll("/"," · ").replaceAll("_"," ");
function results(){
  const split=el("split").value,method=el("method").value,s=el("measure").value;
  const keys=Object.keys(scores).filter(k=>split==="all"||scores[k].split===split);
  const previous=el("case").value;
  el("case").replaceChildren(...keys.map(k=>new Option(pretty(k),k)));
  if(keys.includes(previous))el("case").value=previous;
  let pass=0,sum=0;
  csv=[["dataset","split","method","sensor","M0_x","M0_y","M0_z","M1","M2_ms","M3_dB","B1_M3_dB","eligible"]];
  el("rows").innerHTML=keys.map(k=>{
    const data=scores[k][s],r=data[method],ok=r[6]==="yes";
    sum+=r[3];if(ok)pass++;
    csv.push([k,scores[k].split,method,s,...r.slice(0,6),data.B1[5],r[6]]);
    const cells=[pretty(k),r.slice(0,3).map(x=>fmt(x,4)).join(" / "),fmt(r[3],4),fmt(r[4]),fmt(r[5],2),fmt(data.B1[5],2)];
    return "<tr>"+cells.map(v=>"<td>"+v+"</td>").join("")+(s==="acc"?"<td>—</td>":ok?'<td class="good">Đạt</td>':'<td class="bad">Trượt</td>')+"</tr>";
  }).join("");
  el("summary").textContent=(s==="gyro"?pass+"/"+keys.length+" ca đạt":"Không xếp hạng")+" · M1 trung bình "+fmt(sum/keys.length,4)+" "+units(s)+" · M0 và M1 cùng đơn vị.";
  trade();
}
function trade(){
  const s=el("measure").value, data=scores[el("case").value][s], quiet=data.B1[4]==null;
  const values=Object.values(data),lo=Math.floor(Math.min(...values.map(r=>r[5]))/5)*5-5;
  const max=quiet?4:Math.max(4,Math.ceil(Math.max(...values.map(r=>r[4])))+1);
  const {g,x,y}=axes("trade",lo,4,max,quiet?"":"ms","M3 (dB)",(ctx,X,Y)=>{
    if(s==="gyro"){
      ctx.fillStyle="#d8f3e9";ctx.fillRect(X(0),Y(data.B1[5]),X(quiet?max:3)-X(0),Y(lo)-Y(data.B1[5]));
    }
  });
  if(quiet){g.clearRect(0,235,el("trade").clientWidth,30)}
  const points=[];
  Object.keys(methods).forEach((m,i)=>{
    const r=data[m],a=x(quiet?i+.5:r[4]),b=y(r[5]);
    const color=[colors[0],colors[2],colors[1],colors[3]][i];
    g.fillStyle=color;g.beginPath();g.arc(a,b,5,0,Math.PI*2);g.fill();
    let labelY=b-7;
    while(points.some(([u,v])=>Math.abs(a-u)<48&&Math.abs(labelY-v)<15))labelY+=16;
    points.push([a,labelY]);g.font="bold 13px Arial";g.fillText(methods[m],a+6,labelY);
  });
  el("tradeNote").textContent=(quiet?"M2 không xác định, các phương pháp được đặt cách đều. ":"Trục ngang là độ trễ M2, trục dọc là M3. ")+(s==="gyro"?"Vùng xanh biểu thị điều kiện đạt.":"Gia tốc kế chỉ báo cáo.");
}
for(const id of ["method","split","measure"])el(id).onchange=results;
el("case").onchange=trade;
el("download").onclick=()=>{
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([csv.map(r=>r.join(",")).join("\n")],{type:"text/csv"}));
  a.download=["DSP-1C",el("split").value,el("measure").value,el("method").value].join("-")+".csv";
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
legend();plot();pulse();mix();results();
window.addEventListener("resize",()=>{plot();pulse();trade()});
