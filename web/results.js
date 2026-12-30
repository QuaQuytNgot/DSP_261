"use strict";
// The scored values stay at CSV precision until display. Each flight has equal weight.
const gyro=key=>scores[key].gyro;
const fir=key=>gyro(key).motion_fir;
const tests=bySplit("test"), cross=bySplit("cross"), common=bySplit("common");
const teams=["1A","1B","1C"];
const meanM1=(keys,method)=>keys.reduce((total,k)=>total+gyro(k)[method][3],0)/keys.length;
const drop=(before,after,places=2)=>fmt(100*(1-after/before),places)+"%";
const improvement=keys=>drop(meanM1(keys,"B1"),meanM1(keys,"motion_fir"));
const passes=keys=>keys.filter(k=>fir(k)[6]==="yes").length;
const passText=keys=>passes(keys)+"/"+keys.length+" PASS";
const timed=tests.filter(k=>fir(k)[4]!=null);
const margin=k=>gyro(k).B1[5]-fir(k)[5];
const safety=tests.reduce((a,b)=>margin(a)<margin(b)?a:b);
const slowest=timed.reduce((a,b)=>fir(a)[4]>fir(b)[4]?a:b);
const circle="1C/ringdown/circle";
const example=fir(circle);
el("circleExample").textContent=`Ringdown / Circle · M2 = ${fmt(example[4])} ms ≤ 3 ms · M3 = ${fmt(example[5],2)} dB ≤ ${fmt(gyro(circle).B1[5],2)} dB (B1) → ${status(example)}`;

function table(head,rows){
  return `<div class="scroll" tabindex="0"><table class="comparison"><thead><tr>${head.map(v=>`<th>${v}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row=>`<tr>${row.map((cell,i)=>`<td data-label="${head[i]}">${cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function inspect(key,label=key){
  return `<button class="inspect" data-flight="${key}">${label} ↗</button>`;
}
const overallRows=[...teams,tr("Tổng","Total")].map((label,i)=>{
  const keys=i===3?tests:bySplit(label);
  const scope=i<2?"Cross-test":i===2?"Self-test":"";
  return [`<b>${label}</b> ${scope}`,`<span class="good">${passText(keys)}</span>`,
    fmt(meanM1(keys,"B1"),5),`<b>${fmt(meanM1(keys,"motion_fir"),5)}</b>`,improvement(keys)];
});
el("overall").innerHTML=`
<h2>${tr("Kết quả trên ","Results across ")}${tests.length} ${tr("ca kiểm thử","test flights")}</h2>
<p>${tr("Một cấu hình FIR cho mọi ca. Chỉ xét gyro, M2 ≤ 3 ms khi đo được và M3 ≤ M3 của B1 trên cùng bản ghi.",
 "One fixed FIR configuration for all flights. The gyroscope must meet M2 ≤ 3 ms when measurable and M3 ≤ B1 M3 on the same recording.")} <a href="#metrics">${tr("Cách chấm","Scoring")} ↑</a></p>
<div class="stats">
<div><strong>${passText(tests)}</strong>${tests.length-passes(tests)} FAIL · motion_fir</div>
<div><strong>${improvement(tests)}</strong>${tr("giảm M1 gyro so với Butterworth B1","lower gyro M1 vs Butterworth B1")}</div>
<div><strong>${improvement(cross)}</strong>${tr("giảm M1 trên","lower M1 on")} ${cross.length} ${tr("ca kiểm thử chéo so với B1","cross-tests vs B1")}</div>
</div>
<div class="rule"><b>M2 · ${timed.filter(k=>fir(k)[4]<=3).length}/${timed.length} PASS · ${tests.length-timed.length} N/A</b>
<b>M3 · ${tests.filter(k=>margin(k)>=-1e-9).length}/${tests.length} PASS</b></div>
${table([tr("Tập dữ liệu","Dataset"),"Gyro","M1 B1 (°/s)","M1 FIR (°/s)",tr("Mức giảm","Reduction")],overallRows)}
<p class="note">${tr("Mỗi ca có trọng số bằng nhau. Tính mức giảm từ hai trung bình chưa làm tròn. Gói adv.zip thay cho gói 1B cũ.",
 "Each flight has equal weight. Reductions use unrounded means. The expanded adv.zip replaces the original 1B archive.")}</p>
<p>${tr("Không tính vào tổng kiểm thử","Excluded from the test total")} · <b>Calibration</b> (${bySplit("tune").length} ${tr("ca chọn tham số từ","flights used to select from")} ${study.trials} ${tr("cấu hình","configurations")}) · <b>COMMON</b> (${passText(common)}, ${tr("tập duy nhất dùng xếp hạng","the only ranking set")}).</p>
<details><summary>${tr("Phương pháp đối chứng và nguồn số liệu","Benchmarks and data sources")}</summary>
<p>${tr("Nhóm ưu tiên số ca đạt, sau đó chọn M1 gyro trung bình nhỏ nhất và khóa tham số. 1A có bốn ca hiệu chỉnh và bốn ca kiểm thử cho mỗi kịch bản. 1C dùng Hover và Line để hiệu chỉnh, Circle và Demo để kiểm thử. Nhóm từng xem hai ca này khi kiểm tra bộ sinh dữ liệu.",
 "We maximized passes, then minimized mean gyro M1 and locked the parameters. Each 1A scenario has four calibration and four test flights. 1C used Hover and Line for calibration, Circle and Demo for testing. These two flights were previously inspected during generator checks.")}</p>
<p>${tr("RLS + LP100 dùng RPM gốc, được chấm lại trên cùng","RLS + LP100 uses nominal RPM and was re-scored on the same")} ${tests.length} ${tr("ca. M1 gyro trung bình","flights. Mean gyro M1")} = ${fmt(meanM1(tests,"rls100"),5)} °/s. ${tr("Mức giảm trong bảng luôn so với B1.","All reductions in the table use B1.")}</p>
<p>${tr("Nguồn","Sources")} · <a href="https://github.com/QuaQuytNgot/DSP_261/blob/main/artifacts/cross_test/cross_test_1C_29.csv">cross_test_1C_29.csv</a> · tune.csv · common.csv · <a href="https://github.com/QuaQuytNgot/DSP_261/blob/main/src/evaluator/web_results.py">web_results.py</a></p></details>`;

// Frequency strips share a linear scale within each diagram. Hatched regions overlap M1.
function spectrum(max,bands){
  return `<div class="spectrum">${bands.map(([name,low,high,color])=>`
    <div>${name} <small>${low}–${high} Hz</small></div>
    <div class="track"><i style="left:${100*low/max}%;width:${100*(high-low)/max}%;background:${color}"></i>
    ${low>0&&low<80?`<i class="overlap" style="left:${100*low/max}%;width:${100*(80-low)/max}%"></i>`:""}</div>`).join("")}
    <small>0 Hz</small><small>${max} Hz</small></div>
    <small>${tr("Vạch chéo đánh dấu phần nhiễu trong dải M1.","Hatching marks noise inside the M1 band.")}</small>`;
}
function bar(title,value,max,color,places=5,sign=""){
  return `<div class="barLine"><div>${title}</div><div class="track"><i style="width:${100*value/max}%;background:${color}"></i></div><b>${sign}${fmt(value,places)}</b></div>`;
}
function heading(team,title){
  const keys=bySplit(team);
  return `<div class="eyebrow">${team} · ${team==="1C"?"SELF-TEST":"CROSS-TEST"}</div><h3>${title}</h3>
    <div class="rule"><b class="good">${passText(keys)}</b><b>M1 ↓ ${improvement(keys)} · vs B1</b></div>`;
}
const bias="1A/resonance_drift/e4_side_osc";
const noisy=Object.keys(study.minus).sort((a,b)=>fir(b)[3]-fir(a)[3]);
const maxNoise=Math.max(...noisy.map(k=>fir(k)[3]));
const tracks=["circle","demo"].map(name=>{
  const key="1C/ringdown/"+name;
  const stages=[fir("COMMON/"+name)[3],study.frame[name],fir(key)[3]];
  return {key,label:name==="circle"?"Circle":"Demo",stages,growth:fmt(100*(stages[2]/stages[1]-1),2)+"%"};
});
const stageNames=["COMMON","Frame","Ringdown"];
const upperM3=Math.min(1000,.45*scores[circle].fs);
const motionBand=["M1",0,80,colors[3]];
el("analysis").innerHTML=`
<article id="team1A" class="panel">
${heading("1A",tr("Cộng hưởng thay đổi và độ lệch tĩnh","Drifting resonance and DC bias"))}
<div class="cols"><div>
<p>${tr("1A thay đổi tần số cộng hưởng hoặc làm trễ, mất mẫu tốc độ động cơ. FIR ước lượng chuyển động từ IMU trên từng trục nên không cần RPM để điều chỉnh trọng số.",
"1A varies the resonance frequency or delays and drops motor telemetry. FIR derives the mixing weights from motion on each IMU axis without using RPM.")}</p>
<p>${tr("Tổng hệ số mỗi nhánh FIR bằng 1 nên H(0) = 1. Độ lệch hằng đi qua bộ lọc. M1 đã trừ trung bình nên cần xem thêm M0.",
"Each FIR branch has unit coefficient sum, so H(0) = 1. A constant offset passes through. M1 removes the mean, so inspect M0 separately.")}</p>
</div><div>
${inspect(bias)}<p>M0 · X (°/s)</p>
${bar("B0",gyro(bias).B0[0],.5,colors[0],3,"+")}${bar("FIR",fir(bias)[0],.5,colors[3],3,"+")}
<p class="note">${tr("Cả hai độ lệch đều dương.","Both offsets are positive.")}</p></div></div>
<div class="formula">${inspect(safety)} · ${tr("Biên M3 nhỏ nhất","Smallest M3 margin")} = ${fmt(margin(safety),2)} dB (B1 − FIR)</div>
</article>
<article id="team1B" class="panel">
${heading("1B",tr("Nhiễu chồng lấn phổ chuyển động","Noise inside the motion band"))}
<div class="cols"><div><h4>${tr("Dải tần của hai ca có M1 cao nhất","Frequency bands on the two highest-M1 flights")}</h4>
${spectrum(450,[motionBand,[tr("Nhiễu băng rộng","Broadband"),20,450,colors[0]],[tr("Xung","Impulses"),60,250,colors[4]]])}
<p>${tr("Nhiễu 20–80 Hz và phần xung 60–80 Hz có thể đi vào sai số chuyển động. Thí nghiệm trừ nhiễu đo tác động tổng hợp, chưa tách từng nguồn.",
"Broadband noise at 20–80 Hz and impulses at 60–80 Hz can contribute to motion error. The experiment measures their combined effect with other added noise. Individual sources remain unresolved.")}</p>
</div><div><h4>${tr("Chẩn đoán ngoại tuyến · M1 gyro (°/s)","Offline diagnostic · gyro M1 (°/s)")}</h4>
${noisy.map(k=>`<div class="pair">${inspect(k,k.split("/")[1])} <b class="good">↓ ${drop(fir(k)[3],study.minus[k],1)}</b>
${bar(tr("Gốc","Original"),fir(k)[3],maxNoise,colors[3])}
${bar(tr("Trừ nhiễu","Removed"),study.minus[k],maxNoise,colors[2])}</div>`).join("")}
<p class="note">${tr("Chỉ để chẩn đoán. Nhóm trừ nhiễu đã biết trong mô phỏng rồi chạy lại cùng FIR. Khi vận hành không có thông tin này. Điểm PASS dùng tín hiệu gốc.",
"Diagnostic only. We subtracted known simulated injections and reran FIR. These components are unavailable in flight. Only original inputs count toward PASS.")}</p></div></div>
<div class="formula">${inspect(slowest)} · M2 = ${fmt(fir(slowest)[4])} ms · ${status(fir(slowest))}<br>
${tr("Gần giới hạn 3 ms nhất, còn dư","Closest to the 3 ms limit, with")} ${fmt(3-fir(slowest)[4])} ms${tr(". Chưa xác định nguyên nhân cụ thể của độ trễ."," to spare. The specific cause of this delay is unknown.")}</div>
</article>
<article id="team1C" class="panel">
${heading("1C",tr("Từ rung khung đến dao động tắt dần","From frame vibration to ringdown"))}
<div class="flow"><div><b>COMMON</b><br>${tr("Giữ nguyên quỹ đạo và chuyển động thật","Same trajectory and true motion")}</div>
<div><b>→ Frame</b><br>${tr("Thêm rung khung theo tải","Add load-dependent vibration")} · 110–130 Hz</div>
<div><b>→ Ringdown</b><br>${tr("Thêm dao động tắt dần","Add decaying oscillations")} · 68–86 Hz</div></div>
${table(["Ringdown","M1 (°/s)","M2 (ms)","M3 (dB)","M3 B1 (dB)","Gyro"],tracks.map(({key,label})=>[
 inspect(key,label),fmt(fir(key)[3],5),fmt(fir(key)[4]),fmt(fir(key)[5],2),fmt(gyro(key).B1[5],2),status(fir(key))]))}
<div class="cols"><div><h4>${tr("Vị trí các dải rung","Vibration bands")}</h4>
${spectrum(upperM3,[motionBand,["Ringdown",68,86,colors[4]],["Frame",110,130,colors[0]],["M3",100,upperM3,colors[2]]])}
</div><div><h4>${tr("Thay đổi M1 theo từng bước","Ablation study")} · °/s</h4>
${tracks.map(({label,stages,growth})=>`<div class="pair"><strong>${label} · +${growth} vs Frame</strong>${stages.map((v,i)=>bar(stageNames[i],v,Math.max(...stages),[colors[1],colors[0],colors[3]][i])).join("")}</div>`).join("")}
<small>${tr("Mỗi quỹ đạo có thang đo riêng bắt đầu từ 0.","Each flight uses its own scale starting at zero.")}</small></div></div>
${table(["M1 (°/s)",...stageNames,"Δ vs Frame"],tracks.map(({label,stages,growth})=>[label,...stages.map(v=>fmt(v,5)),"+"+growth]))}
<p>${tr("Frame gần như không làm đổi M1. Khi thêm Ringdown, dải 68–80 Hz chồng lên vùng M1 và sai số tăng nhẹ. Trên Demo, phần lớn sai số đã có từ COMMON. Không thể quy toàn bộ cho Ringdown.",
"Frame barely changes M1. Adding ringdown introduces overlap at 68–80 Hz and M1 rises slightly. Most of the Demo error was already present on COMMON. Ringdown cannot explain it all.")}</p>
</article>
<h3 id="limits">${tr("Hạn chế và giải pháp đề xuất","Limitations and proposed improvements")}</h3>
<div class="flow"><div><b>1A · DC</b><p>${tr("Chỉ khi xác nhận UAV đứng yên, ước lượng và trừ bias từng trục. Kiểm tra lại M0 sau hiệu chuẩn.",
"Estimate and subtract each axis offset only during verified standstill. Recheck M0 after calibration.")}</p></div>
<div><b>1B · ${tr("Xung","Impulses")}</b><p>${tr("Bật riêng từng nguồn nhiễu. Thử phát hiện và giới hạn xung bất thường trên tập hiệu chỉnh mới, rồi kiểm tra lại M1, M2 và M3.",
"Isolate each noise source. Test impulse detection and limiting on new calibration data, then recheck M1, M2 and M3.")}</p></div>
<div><b>1C · Blending</b><p>${tr("Đo M1 theo đoạn, nhất là lúc chuyển giữa Slow, Middle và Fast. Chỉ khảo sát ngưỡng và trọng số khi cần. Chưa có bằng chứng việc trộn gây sai số.",
"Measure M1 by segment, especially at Slow, Middle and Fast transitions. Investigate thresholds and weights if warranted. Blending has not been established as the cause.")}</p></div></div>
<h3 id="conclusion">${tr("Kết luận","Conclusion")}</h3>
<div class="formula">motion_fir · ${passText(tests)} · ${tests.length-passes(tests)} FAIL<br>${tr("Đạt tiêu chí độ trễ và giảm rung vẫn có thể đi kèm độ lệch tĩnh và sai số chuyển động. Các đề xuất trên chưa được triển khai hoặc kiểm chứng. Tất cả kết quả đến từ mô phỏng, chưa xác nhận trên UAV thật.",
"Meeting the delay and vibration limits still leaves bias and motion error. The proposed changes have not been implemented or validated. All results are simulated and await real UAV tests.")}</div>`;

el("analysis").onclick=e=>{
  const key=e.target.dataset.flight;
  if(!key)return;
  el("split").value="test";
  el("method").value="motion_fir";
  el("measure").value="gyro";
  results();
  el("case").value=key;
  trade();
  el("case").scrollIntoView({block:"start"});
};
