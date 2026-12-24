// The markers link to movement measurements, not individual vertebral estimates.
const spineGroups = [
  ['肩带与举臂',5.65,'level arm_elev_max trunk_lean_start trunk_lean_end'],
  ['站立姿态',4.32,'forward lateral'],
  ['左右侧弯',3,'left right difference'],
  ['弯腰与回正',1.67,'flex return_error'],
  ['起坐与行走',.34,'rise_time fall_time trunk_mean_angle cadence']
];
let torsoMesh;
function mountSpine(root,sections){
  const items=new Map(sections.flatMap(s=>s.items.map(m=>[m.key,m])));
  const available=keys=>keys.split(' ').some(key=>items.get(key)?.value!=null);
  root.innerHTML=`<div class="anatomy">
    <canvas aria-hidden="true"></canvas>
    <button class="back-view">恢复背视</button>
    <div class="pins">${spineGroups.map(([name,,keys],i)=>
      `<button aria-label="${name}" class="pin ${available(keys)?'':'pending'}" data-id="${i}"></button>`).join('')}</div>
    <output class="pin-readout" hidden></output>
    <span>左右拖动旋转 · 悬停或点按光点</span>
  </div>
  <div class="spine-info"><h2>脊柱与动作指标</h2>
    <p>人体为解剖示意，光点关联整体动作指标，不代表单节椎骨测量。</p>
    ${spineGroups.map(([name,,keys],i)=>`<button class="spine-row" data-id="${i}" aria-controls="metrics-${i}">
       <small>0${i+1}</small>${name}<span>${available(keys)?'':'待测'}</span></button>
       <div id="metrics-${i}" hidden>${keys.split(' ').map(key=>{
         const m=items.get(key);
         return m?`<div>${esc(m.label)}<b>${m.value==null?esc(STATE_TXT[m.state]||'待测'):esc(num(m.value))+' '+esc(m.unit)}</b></div>`:'';
       }).join('')}</div>`).join('')}
  </div>`;
  const pins=[...root.querySelectorAll('.pin')];
  const rows=[...root.querySelectorAll('.spine-row')];
  function select(id){
    rows.forEach((row,i)=>{
      row.setAttribute('aria-expanded',i===id);
      row.nextElementSibling.hidden=i!==id;
      pins[i].setAttribute('aria-pressed',i===id);
    });
  }
  select(Math.max(0,spineGroups.findIndex(([, ,keys])=>available(keys))));
  for(const button of [...pins,...rows]){
    const activate=()=>select(Number(button.dataset.id));
    button.onclick=button.onfocus=activate;
    if(button.classList.contains('pin')){
      const readout=root.querySelector('.pin-readout');
      button.onpointerenter=button.onfocus=button.onclick=()=>{
        activate();
        const row=rows[Number(button.dataset.id)];
        readout.textContent=[...row.nextElementSibling.children].slice(0,2).map(el=>el.firstChild.textContent+' '+el.lastChild.textContent).join(' · ');
        readout.hidden=false;
      };
      button.onblur=()=>{readout.hidden=true};
      button.onpointerleave=e=>{
        if(e.pointerType!=='touch' && document.activeElement!==button)readout.hidden=true;
      };
    }
  }
  const canvas=root.querySelector('canvas');
  const ctx=canvas.getContext('2d');
  let angle=0,drag=null,mesh,frame;
  const request=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(draw)};
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    drag={x:e.clientX,angle};
  };
  canvas.onpointermove=e=>{
    if(!drag)return;
    angle=Math.max(-1.5,Math.min(1.5,drag.angle+(e.clientX-drag.x)*.009));
    request();
  };
  canvas.onlostpointercapture=()=>drag=null;
  root.querySelector('.back-view').onclick=()=>{angle=0;request()};
  const observer=new ResizeObserver(request);
  observer.observe(canvas);
  reportCharts.set(root,()=>{observer.disconnect();cancelAnimationFrame(frame)});
  torsoMesh??=fetch('/torso.json').then(r=>r.json());
  torsoMesh.then(data=>{if(root.isConnected){mesh=data;request()}}).catch(()=>{
    torsoMesh=null;
    root.querySelector('.anatomy').hidden=true;
    root.classList.add('no-mesh');
  });

  function draw(){
    if(!mesh)return;
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);
    canvas.width=w*dpr;canvas.height=h*dpr;
    ctx.scale(dpr,dpr);
    const scale=Math.min(w/10.35,h/9.9),c=Math.cos(angle),s=Math.sin(angle);
    const project=(x,y,z)=>[w/2+scale*(x*c-z*s),h*.48+(3.83-y)*scale,-z*c-x*s];
    const points=mesh.vertices.map(v=>project(...v));
    const faces=mesh.faces.map(f=>f.map(i=>points[i]));
    faces.sort((a,b)=>a[0][2]-b[0][2]);
    ctx.lineWidth=.6;
    for(const face of faces){
      const [a,b,d]=face;
      const area=(b[0]-a[0])*(d[1]-a[1])-(d[0]-a[0])*(b[1]-a[1]);
      ctx.beginPath();
      for(const [x,y] of face)ctx.lineTo(x,y);
      ctx.closePath();
      ctx.fillStyle='rgba(9,49,77,.58)';
      ctx.fill();
      ctx.strokeStyle=area>0?'#52d8f481':'#53c6f64a';
      ctx.stroke();
    }
    // Posterior spine profile sampled along the template's back.
    const profile=[-.95,-.96,-.84,-.63,-.4,-.26,-.22,-.35,-.43,-.51,-.53,-.52,-.33,-.14];
    function spine(y,x=0,offset=0){
      const t=2*y,i=Math.floor(t);
      return project(x,y,profile[i]+(profile[i+1]-profile[i])*(t-i)+offset);
    }
    ctx.shadowColor='#31e5ff';ctx.shadowBlur=6;
    for(let i=0;i<24;i++){
      const y=6.32-i*.21-Math.max(0,i-6)*.055;
      const r=.19+i*.006;
      const [x0,y0]=spine(y,-r),[x1]=spine(y,r);
      const gradient=ctx.createLinearGradient(x0,y0,x1,y0);
      gradient.addColorStop(0,'#48bcd5');gradient.addColorStop(.46,'#ffffff');gradient.addColorStop(1,'#6bcee6');
      ctx.fillStyle=gradient;
      ctx.beginPath();
      for(const [x,dy,z] of [[-1,.24,0],[-.52,.2,0],[-.36,.46,0],[.36,.46,0],[.52,.2,0],[1,.24,0],[.92,-.1,0],[.42,-.18,0],[.24,-.36,0],[0,-.49,-.18],[-.24,-.36,0],[-.42,-.18,0],[-.92,-.1,0]]){
        const [px,py]=spine(y+dy*.21,x*r,z);
        ctx.lineTo(px,py);
      }
      ctx.closePath();ctx.fill();
    }
    pins.forEach((pin,i)=>{
      const [x,y]=spine(spineGroups[i][1],0,-.08);
      pin.style.left=x+'px';pin.style.top=y+'px';
    });
  }
}
