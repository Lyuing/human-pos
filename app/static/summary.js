function poseSummary({dims,score,observations,sections}) {
  const details = `<section class="spine" aria-label="脊柱与动作指标"></section>
  ${comparisons(sections)}`;
  if (!score.enabled) {
    const note = observations.length ? `<div class="note">${esc(observations.join(""))}</div>` : "";
    return note + details;
  }
  const done = dims.filter(d=>d.value != null).length;
  return `<div class="overview">
    <div class="total">
      <div class="gauge" data-score="${score.value??''}" aria-hidden="true"></div>
      <div class="score"><strong>${esc(score.label)}</strong>
        <b>${score.value??'—'}</b><span>${score.grade ? esc(score.grade)+' · 满分 100':(Object.keys(score.issues || {}).length ? '请查看上方提示' : '待补齐数据')}</span></div>
      <span class="coverage">已测 ${done} / 6 个维度</span>
    </div>
    <div class="radar-wrap"><div class="radar-chart" role="img" aria-label="六维动作试算雷达图"></div>
      ${dims.map(d=>`<span>${esc(d.label)}<b>${d.value??'—'}</b><small>${esc(d.grade??'待测')}</small></span>`).join('')}
    </div>
  </div>
  <div class="report-meta"><span>${esc(score.notice)}</span>
    <button class="ghost" aria-expanded="false" aria-controls="rules" id="toggle-rules">评分依据</button></div>
  <section class="interpretation" aria-label="本次动作解读">
    <h3>${score.grade ? '综合评价 · '+esc(score.grade) : '已评估 '+done+' 项，六项齐全后显示综合分'}</h3>
    ${score.feedback.map(([title,text])=>`<p><strong>${esc(title)}</strong><span>${esc(text)}</span></p>`).join('')}
    ${observations.length ? `<div class="note">${esc(observations.join(''))}</div>` : ''}
  </section>
  <div id="rules" hidden>
    <p>${esc(score.bands)}</p>
    ${dims.map(d=>`<p><strong>${esc(d.label)} · ${d.weight}%</strong>　${esc(d.hint)}</p>`).join('')}
  </div>
  ${details}`;
}
