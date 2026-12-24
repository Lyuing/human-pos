// ECharts GL 2.0.9. The six spokes share one orthographic score plane.
const reportCharts = new Map();
const glAvailable = !!document.createElement('canvas').getContext('webgl');
const palette = ['#069b96','#5064db'];
function mountChart(el, option) {
  const chart = echarts.init(el);
  chart.setOption({animation:false,...option});
  const observer = new ResizeObserver(()=>chart.resize());
  observer.observe(el);
  reportCharts.set(el,()=>{observer.disconnect(); chart.dispose()});
}
function clearReportCharts(){
  reportCharts.forEach(dispose=>dispose());
  reportCharts.clear();
}
function scene(alpha,beta,size,height){
  const axis={type:'value',min:-100,max:100,show:false};
  return {
    xAxis3D:axis,yAxis3D:{...axis},zAxis3D:{...axis,min:0,max:100},
    grid3D:{show:false,boxWidth:200,boxDepth:200,boxHeight:height,
      viewControl:{projection:'orthographic',orthographicSize:size,alpha,beta,
        rotateSensitivity:0,zoomSensitivity:0,panSensitivity:0},
      light:{main:{intensity:1.2,alpha:42,beta:35},ambient:{intensity:.58}}}
  };
}
function renderRadar(el,dims,active=-1){
  const complete=dims.every(d=>Number.isFinite(d.value));
  if(!glAvailable){
    const indicators = [0,5,4,3,2,1].map(i=>dims[i]);
    mountChart(el,{radar:{radius:'55%',axisNameGap:8,indicator:indicators.map(d=>({name:d.label,max:100})),
      axisName:{show:el.id==='radar',color:'#66859b',fontSize:11}},series:[{type:'radar',color:palette,
      areaStyle:{opacity:.4},data:complete?[indicators.map(d=>d.value)]:[]}]});
    return;
  }
  const point=(i,r,z=50)=>[Math.sin(i*Math.PI/3)*r,Math.cos(i*Math.PI/3)*r,z];
  const series=[];
  function line(data,color,width=1){
    series.push({type:'line3D',data,lineStyle:{color,width},silent:true});
  }
  for(const r of [20,40,60,80,100]){
    line(Array.from({length:7},(_,i)=>point(i,r)),r===100?'#5286a0':'#2b536f',1.3);
  }
  dims.forEach((d,i)=>line([[0,0,50],point(i,100)],'#375e79'));
  const vertices=dims.map((d,i)=>d.value==null?null:point(i,d.value,52));
  const surfaceIndex=series.length;
  if(complete){
    // Interpolate adjacent spokes to create a single continuous six-sided surface.
    const edge=(u,k)=> {
      const i=Math.floor(u)%6;
      return vertices[i][k]+(vertices[(i+1)%6][k]-vertices[i][k])*(u%1);
    };
    series.push({type:'surface',parametric:true,wireframe:{show:false},silent:true,
      shading:'lambert',itemStyle:{opacity:.68},
      parametricEquation:{u:{min:0,max:6,step:.125},v:{min:0,max:1,step:.05},
        x:(u,v)=>edge(u,0)*v,y:(u,v)=>edge(u,1)*v,z:(u,v)=>52+28*(1-v)}});
    line([...vertices,vertices[0]],'#76fff1',3);
  }
  series.push({type:'scatter3D',symbolSize:10,itemStyle:{borderWidth:2,borderColor:'#fff',opacity:1},
    data:vertices.flatMap((v,i)=>v?[{name:dims[i].label,value:v,itemStyle:{color:i===active?'#ff9942':'#09bcbb'}}]:[])});
  if(el.id==='radar'){
    series.push({type:'scatter3D',symbolSize:1,label:{show:true,formatter:'{b}',distance:0,
      position:'top',textStyle:{color:'#345367',fontSize:12}},
      data:dims.map((d,i)=>({name:d.label,value:point(i,135,45)}))});
  }
  mountChart(el,{...scene(64,0,el.id==='radar'?350:285,70),series,
    visualMap:complete?{show:false,seriesIndex:surfaceIndex,dimension:1,min:-100,max:100,
      inRange:{color:['#6962ff','#0877de','#13e4c3']}}:undefined});
}
function comparisons(sections) {
  function pair(slot,title,keys,labels,unit) {
    const items = sections.find(s=>s.key===slot)?.items || [];
    const values = keys.map(key=>items.find(m=>m.key===key)?.value);
    if (!values.every(Number.isFinite)) return '';
    const delta=slot==='bend_front' ? items.find(m=>m.key==='difference')?.value :
      Math.abs(values[0]-values[1]);
    const top=Math.max(...values,.001);
    const power=10**Math.floor(Math.log10(top));
    const limit=Math.ceil(top/power)*power;
    const rounded=Number.isFinite(delta) && Math.abs(Math.abs(values[0]-values[1])-delta)>.005;
    return `<section class="compare"><div><strong>${title}</strong>
      ${Number.isFinite(delta)?`<div class="delta">相差 <b>${num(delta)}</b>${unit}</div>`:''}
      ${values.map((v,i)=>`<div class="reading"><i style="background:${palette[i]}"></i>${labels[i]} <b>${num(v)}${unit}</b></div>`).join('')}
      ${rounded?'<small>差值取自未舍入数据</small>':''}
      </div><div class="compare-plot" aria-hidden="true">
        <div class="bars" data-labels="${labels}" data-max="${limit}" data-values="${values}"></div>
      </div></section>`;
  }
  const cards = pair('bend_front','侧弯幅度',['left','right'],['左侧','右侧'],'°')
    + pair('sit_stand','起坐用时',['rise_time','fall_time'],['起身','坐下'],' 秒');
  return cards ? `<div class="comparisons">${cards}</div>` : '';
}
function drawReport(box,dims){
  const gauge=box.querySelector('.gauge');
  if (gauge) {
    mountChart(gauge,{series:[{type:'gauge',radius:'87%',startAngle:220,endAngle:-40,
      axisLine:{roundCap:true,lineStyle:{width:12,color:[[1,'#ffffff20']]}},
      progress:{show:true,width:12,roundCap:true,itemStyle:{
        color:new echarts.graphic.LinearGradient(0,1,1,0,[
          {offset:0,color:'#7279ff'},{offset:.5,color:'#39a6ff'},{offset:1,color:'#38efd0'}]),
        shadowColor:'#08b9dd50',shadowBlur:14}},
      splitNumber:10,splitLine:{length:8,distance:6,lineStyle:{color:'#83afc9',width:1.5}},
      axisTick:{distance:6,length:4,lineStyle:{color:'#7192a7'}},
      axisLabel:{show:false},pointer:{show:false},detail:{show:false},
      data:gauge.dataset.score === '' ? [] : [{value:Number(gauge.dataset.score)}]}]});
    renderRadar(box.querySelector('.radar-chart'),dims);
  }
  box.querySelectorAll('.bars').forEach(el=>{
    const values=el.dataset.values.split(',').map(Number);
    const labels=el.dataset.labels.split(',');
    const max=Number(el.dataset.max);
    const data=values.map((v,i)=>({value:glAvailable?[i,0,v]:v,itemStyle:{color:palette[i]}}));
    const option=scene(18,15,245,142);
    const color=getComputedStyle(el).getPropertyValue('--mute').trim();
    Object.assign(option.grid3D,{
      show:true,boxWidth:158,boxDepth:76,axisPointer:{show:false},
      axisLine:{lineStyle:{color:'#7c97a9'}},axisTick:{show:false},
      splitLine:{lineStyle:{color:'#bbceda',opacity:.65}},
      axisLabel:{textStyle:{fontSize:11,color},margin:11}
    });
    option.xAxis3D={type:'category',name:'',data:labels};
    option.yAxis3D={type:'category',name:'',data:[''],axisLabel:{show:false}};
    option.zAxis3D={type:'value',name:'',min:0,max,interval:max/2};
    mountChart(el,glAvailable?{...option,series:[{type:'bar3D',data,barSize:[38,38],
      bevelSize:0,shading:'lambert'}]}:{
      grid:{top:16,bottom:24,left:32,right:10},xAxis:{type:'category',data:labels},
      yAxis:{max,min:0,interval:max/4},series:[{type:'bar',barWidth:'45%',data}]});
  });
}
