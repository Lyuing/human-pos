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
        <b>${score.value??'—'}</b><span>${done===6?'满分 100':'暂未出分'}</span></div>
      <span class="coverage">已测 ${done} / 6 个维度</span>
    </div>
    <div class="radar-wrap"><div class="radar-chart" role="img" aria-label="六维动作试算雷达图"></div>
      ${dims.map(d=>`<span>${esc(d.label)}<b>${d.value??'—'}</b></span>`).join('')}
    </div>
  </div>
  <div class="report-meta"><span>${esc(score.notice)}</span>
    <button class="ghost" aria-expanded="false" aria-controls="rules" id="toggle-rules">评分依据</button></div>
  <div id="rules" hidden>
    ${dims.map(d=>`<p><strong>${esc(d.label)} · ${d.weight}%</strong>　${esc(d.hint)}</p>`).join('')}
    <p>${esc(observations.join('')||'六个维度齐全后显示综合分。')}</p>
  </div>
  ${details}`;
}
