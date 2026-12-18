"use strict";
const el = id => document.getElementById(id);
const fmt = (n,k=3) => n == null ? "—" : n.toFixed(k).replace(".",",");
const colors=["#b7652c","#132440","#008573","#2456ef"];
const labels=["Chưa lọc","Chuyển động thật","Lọc chuẩn","Lọc thích nghi"];
const methods={B0:"Không lọc",B1:"Lọc chuẩn",rls100:"Lọc theo động cơ",motion_fir:"Lọc thích nghi"};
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
  read.textContent=spectral?"Xanh lam · chuyển động 0–80 Hz. Xanh lục · rung 100–900 Hz. Đỉnh càng cao, tín hiệu càng mạnh ở tần số đó.":"Từ giây "+fmt(start)+" đến "+fmt(start+1)+" · Rê chuột hoặc chạm để đọc từng mẫu.";
  if(cursor!=null){
    const n=Math.max(0,Math.min(a[0].length-1,Math.round((cursor-x(0))/(x(1000)-x(0))*(spectral?1000:2000))));
    line(g,x(spectral?n:n/2),y(lo),x(spectral?n:n/2),y(hi),"#50627a");
    read.textContent=(spectral?n+" Hz":fmt(start+n/2000,4)+" s")+" · "+ids.map(i=>labels[i]+" "+fmt(a[i][n])).join("  /  ");
  }
  const row=scores["1C/ringdown/"+name][s],fir=row.motion_fir;
  el("numbers").innerHTML=["Sai số chuyển động ("+u+")","Độ trễ (ms)","Rung còn lại (dB)"].map((title,i)=>"<div>"+title+"<strong>"+fmt(fir[i+3])+"</strong>"+methods[compare]+" · "+fmt(row[compare][i+3])+"</div>").join("");
  el("explain").textContent=verdict(row,"motion_fir",s)+" Sai số chuyển động "+(fir[3]<row[compare][3]?"thấp":"cao")+" hơn khi "+methods[compare].toLowerCase()+".";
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
const names={
  COMMON:"Chuẩn chung",ringdown:"Rung tắt dần",resonance_drift:"Cộng hưởng thay đổi",
  rpm_telemetry:"Lỗi tốc độ động cơ",demo:"Bay hỗn hợp",line:"Bay thẳng",circle:"Bay vòng",hover:"Bay treo",
  t1_circle:"Bay vòng",t2_line_osc:"Bay thẳng dao động",t3_vertical_osc:"Dao động lên xuống",
  t4_random:"Bay ngẫu nhiên (chỉnh tham số)",e1_lemniscate:"Bay hình số 8",
  e2_spin_climb:"Xoay và leo cao",e3_random:"Bay ngẫu nhiên (kiểm thử)",e4_side_osc:"Dao động ngang",
  motor_mismatch:"Sai lệch động cơ",adv_none_hover:"Bay treo cơ bản",adv_easy_hover:"Bay treo có nhiễu",
  adv_medium_straight_roll:"Bay thẳng và nghiêng",adv_hard_aggressive_mix:"Bay hỗn hợp mạnh"
};
const pretty=k=>k.split("/").filter(part=>part!=="ADV-V01").map(part=>names[part]||part).join(" · ");
const status=r=>r[6]==="yes"?"Đạt":r[6]==="no"?"Trượt":"Chỉ báo cáo";
function verdict(data,method,s){
  const r=data[method],limit=data.B1[5];
  const delay=r[4]==null?"Chuyển động quá nhỏ để đo độ trễ.":
    "Độ trễ "+fmt(r[4])+" ms "+(r[4]<=3?"nằm trong":"vượt")+" giới hạn 3 ms.";
  const vibration=r[5]===limit?"bằng":r[5]<limit?"thấp hơn":"cao hơn";
  const reason=methods[method]+" · "+status(r)+". ";
  if(s==="acc")return reason+"Gia tốc kế không dùng để xét đạt. Rung còn lại "+fmt(r[5],2)+" dB, "+vibration+" mức chuẩn "+fmt(limit,2)+" dB.";
  return reason+delay+" Rung còn lại "+fmt(r[5],2)+" dB, "+vibration+" mức chuẩn "+fmt(limit,2)+" dB.";
}
function results(){
  const split=el("split").value,method=el("method").value,s=el("measure").value;
  const keys=Object.keys(scores).filter(k=>split==="all"||scores[k].split===split);
  const previous=el("case").value;
  el("case").replaceChildren(...keys.map(k=>new Option(pretty(k),k)));
  if(keys.includes(previous))el("case").value=previous;
  let pass=0,sum=0;
  const unit=units(s);
  csv=[["Ca bay","Tập dữ liệu","Phương pháp","Cảm biến",...["X","Y","Z"].map(axis=>"Độ lệch "+axis+" ("+unit+")"),"Sai số chuyển động ("+unit+")","Độ trễ (ms)","Rung còn lại (dB)","Mức chuẩn (dB)","Đánh giá"]];
  el("rows").innerHTML=keys.map(k=>{
    const data=scores[k][s],r=data[method],ok=r[6]==="yes";
    sum+=r[3];if(ok)pass++;
    const group={common:"Chuẩn chung",test:"Kiểm thử",tune:"Chỉnh tham số"}[scores[k].split];
    csv.push([pretty(k),group,methods[method],s==="gyro"?"Con quay":"Gia tốc kế",...r.slice(0,6),data.B1[5],status(r)]);
    const cells=[fmt(r[4]),fmt(r[5],2),fmt(data.B1[5],2),fmt(r[3],4),r.slice(0,3).map(x=>fmt(x,4)).join(" / ")];
    const cls=s==="acc"?"":ok?"good":"bad";
    return '<tr><td><button data-case="'+k+'">'+pretty(k)+'</button></td><td class="'+cls+'">'+status(r)+'</td>'+cells.map(v=>"<td>"+v+"</td>").join("")+"</tr>";
  }).join("");
  el("summary").textContent=(s==="gyro"?pass+"/"+keys.length+" ca đạt":"Gia tốc kế chỉ báo cáo")+" · Sai số chuyển động trung bình "+fmt(sum/keys.length,4)+" "+unit+". Độ lệch cũng tính bằng "+unit+".";
  trade();
}
function trade(){
  const s=el("measure").value, data=scores[el("case").value][s], quiet=data.B1[4]==null;
  el("verdict").textContent=verdict(data,el("method").value,s);
  const values=Object.values(data),lo=Math.floor(Math.min(...values.map(r=>r[5]))/5)*5-5;
  const max=quiet?4:Math.max(4,Math.ceil(Math.max(...values.map(r=>r[4])))+1);
  const {g,x,y}=axes("trade",lo,4,max,quiet?"":"ms","Rung còn lại (dB)",(ctx,X,Y)=>{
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
    while(points.some(([u,v])=>Math.abs(a-u)<110&&Math.abs(labelY-v)<15))labelY+=16;
    points.push([a,labelY]);g.font="bold 13px Arial";const label=methods[m];
    g.textAlign=a+g.measureText(label).width+8>x(max)?"right":"left";
    g.fillText(label,a+(g.textAlign==="right"?-7:7),labelY);
  });
  el("tradeNote").textContent=(quiet?"Độ trễ không xác định, các phương pháp được đặt cách đều. ":"Trục ngang là độ trễ, trục dọc là mức rung còn lại. ")+(s==="gyro"?"Vùng xanh biểu thị điều kiện đạt.":"Gia tốc kế chỉ báo cáo.");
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
  a.download=["DSP-1C",el("split").value,el("measure").value,methods[el("method").value]].join("-")+".csv";
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
legend();plot();pulse();mix();results();
window.addEventListener("resize",()=>{plot();pulse();trade()});
