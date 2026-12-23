const el=id=>document.getElementById(id);
let state, captured=false, busy=false, polling=false, lastLog="", lastError=0;
function select(a,b,second){
  el(a).setAttribute("aria-pressed",String(!second));
  el(b).setAttribute("aria-pressed",String(second));
}
function plot(rows){
  const canvas=el("scope"),w=canvas.clientWidth,h=canvas.clientHeight,dpr=window.devicePixelRatio||1;
  if(!w||!h||!rows.length)return;
  canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  const g=canvas.getContext("2d");g.scale(dpr,dpr);g.font="12px system-ui";
  const left=48,right=w-14,end=rows.at(-1)[0],start=end-6000;
  const x=t=>left+(right-left)*(t-start)/6000;
  g.textAlign="center";
  for(let n=0;n<=6;n++){
    const px=x(start+n*1000);
    g.fillStyle="#e5edf0";g.fillRect(px,20,1,h-45);
    g.fillStyle="#526878";g.fillText((n-6)+"s",px,h-6);
  }
  const size=(h-75)/2;
  for(const [idx,color,title,limit,get] of [
    [0,"#087868","Shaft speed · rpm",1600,r=>r[1]],
    [1,"#2c5fa8","Max phase current · A",44,r=>Math.max(...r.slice(2,5))/1000]]){
    const top=idx*(size+24)+23,bottom=top+size;
    g.textAlign="left";g.fillStyle=color;g.fillText(title,0,top-7);
    g.textAlign="right";g.fillStyle="#526878";g.fillText(limit,left-7,top+10);g.fillText("0",left-7,bottom+3);
    g.fillStyle="#cddde3";g.fillRect(left,bottom,right-left,1);
    g.beginPath();
    rows.forEach(r=>g.lineTo(x(r[0]),bottom-size*get(r)/limit));
    g.strokeStyle=color;g.lineWidth=2.4;g.stroke();
    g.fillStyle=color;g.beginPath();g.arc(right,bottom-size*get(rows.at(-1))/limit,3,0,2*Math.PI);g.fill();
  }
  rows.forEach((r,j)=>{if(r[6]&&j&&!rows[j-1][6]){g.fillStyle="#bf4316";g.fillRect(x(r[0])-1,18,2,h-43)}});
}
function logTable(events){
  const signature=JSON.stringify(events[0]);
  if(signature===lastLog)return;
  lastLog=signature;el("body").replaceChildren();
  for(const e of events){
    const row=document.createElement("tr");
    if(e[2].startsWith("Trip:"))row.className="hot";
    for(const value of [(e[1]/1000).toFixed(2)+" s",e[2],e[3],(Math.max(...e.slice(8,11))/1000).toFixed(2)+" A",e[14].toFixed(2)+" °C",e[15]==null?"":e[15]+" ms"]){
      const c=document.createElement("td");c.textContent=value;row.appendChild(c);
    }
    el("body").appendChild(row);
  }
}
function render(){
  if(!state)return;
  const s=state,r=s.r,trip=!!r[1],on=!!r[19],injected=!!r[20];
  document.body.classList.toggle("tripped",trip);
  el("link").textContent=s.error?"Stopped":"● Live · "+s.speed+"×";
  el("clock").textContent=(s.ms/1000).toFixed(2)+" s";
  el("rate").value=s.speed;
  el("mode").textContent=s.mode;
  el("input").textContent=s.scenario;
  el("cause").textContent=s.first;
  el("advice").textContent=trip?(injected?"Remove the input, then reset the latch.":(r[1]&4)&&r[10]>7000?"Wait until the winding cools to 70 °C.":"Reset to return to Off. Start separately."):
      on?"Inject a disturbance to test the controller.":injected?"Start with this input applied.":"Start the motor or select an input before starting.";
  el("start").disabled=on||trip||busy;
  el("stop").disabled=!on||busy;
  el("apply").disabled=trip||busy||injected;
  el("clear").disabled=!injected||busy;
  el("reset").disabled=!trip||injected||busy;
  el("capture").disabled=!s.trip.length;
  const view=captured&&s.trip.length?s.trip:s.rows;
  select("now","capture",captured);
  if(view.length){
    const m=view.at(-1);
    el("rpm").textContent=m[1];el("amps").textContent=(Math.max(...m.slice(2,5))/1000).toFixed(2);
    el("temp").textContent=(m[5]/100).toFixed(2)+" °C";el("mask").textContent=m[6];
    plot(view);
    el("info").textContent=(captured?"Frozen at trip · ":"Live · ")+(m[0]/1000).toFixed(2)+" s · "+(captured?"Controls and phase readings remain live.":"Latched faults: "+s.faults);
  }
  el("volts").textContent="Live AB / BC / CA   "+r.slice(7,10).map(v=>v/10).join(" / ")+" V";
  el("currents").textContent="Live A / B / C   "+r.slice(4,7).map(v=>(v/1000).toFixed(2)).join(" / ")+" A";
  logTable(s.events);
  el("transactions").textContent="Unit 1 · "+s.count+" exchanges · CRC checked · Local transport";
  el("hex").replaceChildren();
  for(const [name,pair] of [["Last write · FC06",s.write],["Latest poll · FC03",s.read]]){
    if(!pair)continue;
    for(let i=0;i<2;i++){
      const c=document.createElement("code");c.textContent=pair[i].toUpperCase();el("hex").append(name+(i?" response":" request"),c);
    }
  }
  if(s.error||Date.now()-lastError>4000)el("error").textContent=s.error;
}
async function update(){
  if(polling)return;polling=true;
  try{
    const res=await fetch("/state");if(!res.ok)throw Error();
    state=await res.json();render();
  }catch{el("link").textContent="Disconnected";el("error").textContent="Check the live.py terminal."}
  finally{polling=false}
}
async function control(key,value){
  if(busy)return;
  busy=true;
  try{
    const response=await fetch("/control",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key,value})});
    if(!response.ok)throw Error((await response.json()).error);
    if(key==="drive"&&value===1)captured=false;
  }catch(e){lastError=Date.now();el("error").textContent=e.message}
  finally{busy=false;update()}
}
for(const [id,key,value] of [["start","drive",1],["stop","drive",0],["reset","drive",2],["clear","inject",0]]){
  el(id).onclick=()=>control(key,value);
}
el("apply").onclick=()=>control("inject",Number(el("which").value));
el("rate").onchange=()=>control("speed",Number(el("rate").value));
for(const id of ["events","frames"])el(id).onclick=()=>{
  const frames=id==="frames";select("events","frames",frames);el("log").hidden=frames;el("traffic").hidden=!frames;
};
for(const id of ["now","capture"])el(id).onclick=()=>{captured=id==="capture";render()};
update();setInterval(update,200);
