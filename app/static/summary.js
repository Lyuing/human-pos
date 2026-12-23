// Missing measurements are gaps, never zeroes.
function poseSummary(report) {
  const {dims, score, observations} = report;
  const point = (i, r) => [200 + r*Math.sin(i*Math.PI/3), 152 - r*Math.cos(i*Math.PI/3)];
  const polygon = values => values.map((v,i) => point(i,v).join(',')).join(' ');
  let drawing = '';
  for (const r of [100,80,60,40,20]) {
    drawing += `<polygon points="${polygon(dims.map(()=>r))}" fill="none" stroke="var(--line)"/>`;
  }
  if (score.value != null) {
    drawing += `<polygon points="${polygon(dims.map(d=>d.value))}" fill="var(--teal)" fill-opacity=".17" stroke="var(--teal)" stroke-width="2"/>`;
  }
  dims.forEach(({label,value},i)=>{
    const [a,b] = point(i,i%3 ? 164 : 126);
    drawing += `<path d="M200 152L${point(i,100)}" stroke="var(--line)"/>
    <text x="${a}" y="${b-4}" text-anchor="middle" fill="currentColor" font-size="14">${esc(label)}
      <tspan x="${a}" dy="18" font-weight="bold">${value ?? '—'}</tspan></text>`;
    if(value != null){
      const [x,y] = point(i,value);
      drawing += `<circle cx="${x}" cy="${y}" r="5" fill="var(--teal)" stroke="var(--panel)"/>`;
    }
  });
  const done = dims.filter(d=>d.value != null).length;
  return `<div class="overview">
    <div class="total"><strong>${esc(score.label)}</strong>
      <div>${score.value == null ? '暂未出分' : '<b>'+score.value+'</b> / 100'}</div>
      已测 ${done} / 6 个维度
      <p>${esc(observations.join('') || '可分次上传。六个维度齐全后显示综合分。')}</p>
    </div>
    <svg viewBox="0 0 400 304" role="img" aria-label="六维动作试算雷达图">${drawing}</svg>
    <div class="dimensions">${dims.map(d=>`<details>
      <summary>${esc(d.label)} <b>${d.value ?? '待测'}</b></summary>
      <p>权重 ${d.weight}%　${esc(d.hint)}</p></details>`).join('')}
    </div></div>
    <div class="note">${esc(score.notice)} 点击维度查看试算规则。</div>`;
}
