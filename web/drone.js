// Replay 1C's simulated pose. The rotor phase is illustrative, not motor RPM.
function renderDrone(sample){
  const {g,w,h}=context("drone");
  const t=(sample-500)/20, i=Math.floor(t);
  const [a,b,c,d,x,y,z,speed]=poses[i].map((v,k)=>v+(t-i)*(poses[Math.min(i+1,poses.length-1)][k]-v));
  const roll=Math.atan2(2*(a*b+c*d),1-2*(b*b+c*c))*180/Math.PI;
  el("roll").textContent=fmt(Math.abs(roll)<.05?0:roll,1)+"°";
  // Narrative cues in the mixed-flight recording, independent of filter gains.
  const phase=sample<1390?0:sample<2630?1:2;
  el("phase").textContent=document.querySelectorAll("[data-sample]")[phase].textContent;
  el("speed").textContent=fmt(speed,2)+" m/s";
  // Body to world, scalar-first quaternion. Project onto a fixed elevated camera.
  const scale=Math.min(w/305,1.13), travel=w-182*scale;
  const cx=w/2+travel*(.47+.65*x-1.5*y);
  const cy=h*.48+travel*(.3*x+.12*y-z+1);
  function project([u,v,r]){
    const X=(1-2*(c*c+d*d))*u+2*(b*c-a*d)*v+2*(b*d+a*c)*r;
    const Y=2*(b*c+a*d)*u+(1-2*(b*b+d*d))*v+2*(c*d-a*b)*r;
    const Z=2*(b*d-a*c)*u+2*(c*d+a*b)*v+(1-2*(b*b+c*c))*r;
    const depth=.4*X-.9165*Y;
    return [cx+scale*(.9165*X+.4*Y),cy+scale*(.41*depth-.912*Z),.912*depth+.41*Z];
  }
  const faces=[];
  function face(points,fill,stroke=fill,width=.55){
    const pts=points.map(project);
    faces.push({pts,fill,stroke,width,depth:pts.reduce((s,p)=>s+p[2],0)/pts.length});
  }
  function solid(ring,base,top,colors){
    const low=ring.map(p=>[...p,base]),high=ring.map(p=>[...p,top]);
    high.forEach((p,k)=>{
      const j=(k+1)%high.length;
      face([p,high[j],low[j],low[k]],colors[1+k%(colors.length-1)]);
    });
    face(high,colors[0]);
  }
  function circle(u,v,r,n=24){
    return Array.from({length:n},(_,k)=>[u+r*Math.cos(k*2*Math.PI/n),v+r*Math.sin(k*2*Math.PI/n)]);
  }
  g.fillStyle="#15365d1a";g.beginPath();g.ellipse(cx,h-16,55*scale,7,0,0,Math.PI*2);g.fill();
  g.setLineDash([3,4]);line(g,cx,cy,cx,h-16,"#7795ba");g.setLineDash([]);
  const dark=["#425a78","#0b1d38","#243e60"];
  for(const u of [-43,43])for(const v of [-38,38]){
    const p=Math.sign(u),q=Math.sign(v);
    solid([[6*p,10*q],[12*p,4*q],[u+4*p,v-4*q],[u-4*p,v+4*q]],-4,2,dark);
    solid(circle(u,v,8,12),-5,8,dark);
    solid(circle(u,v,8,12),0,3,u>0?["#06a28b","#16eec5"]:["#ff6a38","#ff6733"]);
    face(circle(u,v,28).map(pt=>[...pt,10]),"#406ccb24","#759cda",.8);
    const angle=sample*.017*p*q;
    for(const sign of [-1,1]){
      face([[0,-2],[21,-3],[28,0],[24,2],[0,2]].map(([l,r])=>
        [u+sign*(l*Math.cos(angle)-r*Math.sin(angle)),v+sign*(l*Math.sin(angle)+r*Math.cos(angle)),11]),"#1c3b64");
    }
    solid(circle(u,v,4,8),11,14,["#f1f7ff","#4e6b97"]);
  }
  const shell=[[-26,-8],[-15,-15],[18,-13],[27,-7],[27,7],[18,13],[-15,15],[-26,8]];
  solid(shell,-9,1,dark);
  solid(shell,1,10,["#f8fcff","#94afce","#688ab0"]);
  face([[-25,-7,11],[4,-6,11],[14,0,11],[4,6,11],[-25,7,11]],"#2456e5");
  solid(circle(25,-4,7,10),-14,-4,dark);
  faces.sort((l,r)=>l.depth-r.depth);
  for(const {pts,fill,stroke,width} of faces){
    g.beginPath();for(const [px,py] of pts)g.lineTo(px,py);
    g.closePath();g.fillStyle=fill;g.fill();g.strokeStyle=stroke;g.lineWidth=width;g.stroke();
  }
}
