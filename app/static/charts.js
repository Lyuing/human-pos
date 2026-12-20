'use strict';

function chartOptions(times, panel) {
  const {unit, lines, bands = [], steps = [], baseline, scatter} = panel;
  return {
    animation: false,
    color: ['#0f7c78', '#e8830c'],
    title: {text: panel.title, left: 0, top: 0, textStyle: {fontSize: 13, color: '#23434a'}},
    legend: {left: 0, top: 23},
    grid: {left: 62, right: 18, top: 58, bottom: 62},
    tooltip: {
      trigger: 'axis', confine: true, renderMode: 'richText',
      formatter: items => items.length ? [
        items[0].value[0].toFixed(3) + ' 秒',
        ...items.map(p => p.seriesName + '  ' + (p.value[1] == null ? '—' : p.value[1].toFixed(2) + unit))
      ].join('\n') : ''
    },
    xAxis: {type: 'value', min: times[0], max: times.at(-1), splitNumber: 4,
      axisLabel: {formatter: '{value}s', hideOverlap: true}, splitLine: {show: false}},
    yAxis: {type: 'value', scale: true, splitNumber: 4, axisLabel: {formatter: '{value}' + unit}},
    dataZoom: [{type: 'slider', height: 19, bottom: 7, filterMode: 'none', minValueSpan: 0.1}],
    series: lines.map(({name, values}) => ({
      name, type: scatter ? 'scatter' : 'line', symbolSize: 4, showSymbol: false,
      data: times.map((t, j) => [t, values[j]]),
      markLine: baseline == null ? undefined : {silent: true, symbol: 'none', label: {show: false},
        lineStyle: {color: '#83949a'}, data: [{yAxis: baseline}]},
      markPoint: !steps.length ? undefined : {symbol: 'circle', symbolSize: 9,
        itemStyle: {color: '#dc3749'}, label: {show: false},
        data: steps.filter(j => values[j] != null).map(j => ({name: '步点', coord: [times[j], values[j]]}))},
      markArea: !bands.length ? undefined : {silent: true, label: {position: 'insideTop'},
        data: bands.map(([a, b, label]) => [
          {name: label, xAxis: a, itemStyle: {color: label === '坐下' ? '#2f6fed22' : '#e8830c22'}},
          {xAxis: b}
        ])}
    }))
  };
}

function mountCharts(host, video, {times, panels}) {
  host.innerHTML = '<div class="note">点击曲线区域定位视频，红线表示播放位置。拖动底部滑块可同步缩放。</div>';
  const plots = panels.map(panel => {
    const el = document.createElement('div');
    el.className = 'plot';
    host.append(el);
    const chart = echarts.init(el);
    chart.setOption(chartOptions(times, panel));
    const cursor = document.createElement('span');
    cursor.className = 'playhead';
    el.append(cursor);
    function sync() {
      const x = chart.convertToPixel({xAxisIndex: 0}, video.currentTime);
      cursor.hidden = !Number.isFinite(x) || x < 62 || x > chart.getWidth() - 18;
      cursor.style.left = x + 'px';
    }
    chart.getZr().on('click', ({offsetX, offsetY}) => {
      if (!chart.containPixel({gridIndex: 0}, [offsetX, offsetY])) return;
      const time = chart.convertFromPixel({xAxisIndex: 0}, offsetX);
      const index = Math.round((time - times[0]) / (times[1] - times[0]));
      video.currentTime = times[Math.max(0, Math.min(index, times.length - 1))] ?? times[0];
      sync();
    });
    const observer = new ResizeObserver(() => {
      if (el.clientWidth) { chart.resize(); sync(); }
    });
    observer.observe(el);
    chart.on('datazoom', sync);
    video.addEventListener('timeupdate', sync);
    video.addEventListener('seeked', sync);
    sync();
    return {chart, dispose() {
      observer.disconnect();
      video.removeEventListener('timeupdate', sync);
      video.removeEventListener('seeked', sync);
      chart.dispose();
    }};
  });
  const group = echarts.connect(plots.map(p => p.chart));
  function button(label, action) {
    const b = document.createElement('button');
    b.className = 'ghost';
    b.textContent = label;
    b.onclick = action;
    host.append(b);
  }
  function download(url, filename) {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
  }
  button('重置缩放', () => plots[0].chart.dispatchAction({type:'dataZoom', start:0, end:100}));
  button('导出图片', () => download(plots[0].chart.getConnectedDataURL({
    pixelRatio: 2, backgroundColor: '#fff', connectedBackgroundColor: '#fff'
  }), '姿态曲线.png'));
  button('导出数据', () => {
    const lines = panels.flatMap(p => p.lines.map(l => ({...l, unit:p.unit})));
    const rows = [['时间(s)', ...lines.map(l => l.name + '(' + l.unit + ')')],
      ...times.map((t, i) => [t, ...lines.map(l => l.values[i])])];
    const url = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.join(',')).join('\r\n')], {type:'text/csv'}));
    download(url, '逐帧数据.csv');
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  return () => { echarts.disconnect(group); plots.forEach(p => p.dispose()); };
}

function bindCharts(box) {
  const controller = new AbortController();
  const {signal} = controller;
  const cleanups = [];
  box.querySelectorAll('.series').forEach(host => {
    const details = host.closest('details');
    let loaded = false;
    async function load() {
      if (!details.open || loaded) return;
      loaded = true;
      host.textContent = '正在加载曲线…';
      try {
        const response = await fetch(host.dataset.url, {signal});
        if (!response.ok) throw new Error(response.status);
        const data = await response.json();
        if (!signal.aborted) cleanups.push(mountCharts(host, details.querySelector('video'), data));
      } catch (error) {
        if (signal.aborted) return;
        loaded = false;
        host.textContent = '曲线加载失败，请收起后重新展开。';
        console.error(error);
      }
    }
    details.addEventListener('toggle', load, {signal});
    load();
  });
  return () => { controller.abort(); cleanups.forEach(fn => fn()); };
}
