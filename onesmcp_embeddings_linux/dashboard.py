# -*- coding: utf-8 -*-
"""Встроенная страница дашборда без внешних зависимостей."""

DASHBOARD_HTML = r"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>onesmcp-embeddings — дашборд</title>
<style>
  :root { color-scheme: dark; font-family: ui-sans-serif, system-ui, sans-serif; }
  body { margin: 0; background: #0d1117; color: #e6edf3; }
  header { padding: 18px 24px; border-bottom: 1px solid #30363d; display: flex;
           align-items: center; justify-content: space-between; gap: 16px; }
  h1 { font-size: 20px; margin: 0; }
  .pill { padding: 5px 12px; border-radius: 999px; font-size: 13px; background: #1f6feb; }
  .pill.warn { background: #9e6a03; }
  .pill.bad { background: #b62324; }
  main { padding: 20px 24px 40px; max-width: 1200px; margin: auto; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
  .card { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 14px; }
  .card .label { color: #8b949e; font-size: 12px; text-transform: uppercase; letter-spacing: .06em; }
  .card .value { font-size: 22px; font-weight: 600; margin-top: 6px; word-break: break-word; }
  .panel { margin-top: 18px; background: #161b22; border: 1px solid #30363d;
           border-radius: 10px; padding: 16px; }
  .toolbar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
  button { background: #21262d; color: #e6edf3; border: 1px solid #30363d;
           border-radius: 6px; padding: 6px 12px; cursor: pointer; }
  button.active { background: #1f6feb; border-color: #1f6feb; }
  .legend { display: flex; gap: 16px; font-size: 13px; color: #8b949e; }
  .swatch { display: inline-block; width: 12px; height: 3px; vertical-align: middle; margin-right: 6px; }
  #chart { width: 100%; height: 300px; display: block; }
  #tooltip { position: absolute; pointer-events: none; background: #010409; border: 1px solid #30363d;
             border-radius: 6px; padding: 8px 10px; font-size: 12px; display: none; z-index: 2; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #30363d; }
  th { color: #8b949e; font-weight: 500; }
  .muted { color: #8b949e; font-size: 12px; }
  .dlrow { margin-top: 10px; }
  .dlhead { display: flex; justify-content: space-between; gap: 12px; font-size: 13px; }
  .bar { height: 8px; background: #21262d; border-radius: 999px; overflow: hidden; margin-top: 5px; }
  .bar > i { display: block; height: 100%; width: 0; background: #1f6feb; transition: width .4s; }
  .bar.error > i { background: #b62324; }
</style>
</head>
<body>
<header>
  <h1>onesmcp-embeddings <span id="version" class="muted"></span></h1>
  <span id="status" class="pill">подключение…</span>
</header>
<main>
  <section class="panel" id="download-panel" style="display:none">
    <strong id="download-title">Подготовка моделей</strong>
    <div id="downloads"></div>
  </section>
  <section class="cards">
    <div class="card"><div class="label">Модель</div><div class="value" id="model">—</div></div>
    <div class="card"><div class="label">Реранкер</div><div class="value" id="reranker">—</div></div>
    <div class="card"><div class="label">Устройство</div><div class="value" id="device">—</div></div>
    <div class="card"><div class="label">Занят</div><div class="value" id="busy">—</div></div>
    <div class="card"><div class="label">Запросов за период</div><div class="value" id="requests">—</div></div>
    <div class="card"><div class="label">Ошибок</div><div class="value" id="errors">—</div></div>
    <div class="card"><div class="label">Средний отклик</div><div class="value" id="avg">—</div></div>
    <div class="card"><div class="label">p95 отклика</div><div class="value" id="p95">—</div></div>
    <div class="card"><div class="label">Видеопамять</div><div class="value" id="gpu">—</div></div>
  </section>
  <div id="error" class="muted" style="margin-top:10px"></div>

  <section class="panel">
    <strong>Параметры модели</strong>
    <table><thead><tr><th>Параметр</th><th>Значение</th></tr></thead>
      <tbody id="params"><tr><td colspan="2" class="muted">нет данных</td></tr></tbody></table>
  </section>

  <section class="panel">
    <div class="toolbar">
      <strong>Загруженность</strong>
      <button data-window="60">1 мин</button>
      <button data-window="300" class="active">5 мин</button>
      <button data-window="900">15 мин</button>
      <button id="pause">пауза</button>
      <span class="legend">
        <span><i class="swatch" style="background:#58a6ff"></i>запросы</span>
        <span><i class="swatch" style="background:#d29922"></i>отклик, мс</span>
      </span>
    </div>
    <div style="position:relative"><canvas id="chart"></canvas><div id="tooltip"></div></div>
  </section>

  <section class="panel">
    <strong>Запросы по маршрутам</strong>
    <table><thead><tr><th>Маршрут</th><th>Количество</th></tr></thead>
      <tbody id="routes"><tr><td colspan="2" class="muted">нет данных</td></tr></tbody></table>
  </section>
  <p class="muted">Данные обновляются каждые 2 секунды. Историю можно остановить кнопкой «пауза».</p>
</main>
<script>
(() => {
  const $ = id => document.getElementById(id);
  const canvas = $('chart');
  const tip = $('tooltip');
  const buttons = [...document.querySelectorAll('button[data-window]')];
  let windowSec = 300, paused = false, history = [], lastPoint = null;

  const fmt = value => value == null ? '—' : String(value);
  const mib = bytes => bytes == null ? '—' : (bytes / 1048576).toFixed(0) + ' MiB';
  // Порядок и подписи строк «Параметры модели»: ключи приходят из /stats.
  const paramRows = [
    ['model', 'Модель'],
    ['device', 'Устройство'],
    ['context_length', 'Контекст, токенов'],
    ['embedding_dimensions', 'Размерность вектора'],
    ['fp16', 'FP16'],
    ['reranker', 'Реранкер'],
    ['rerank_mode', 'Режим реранкера'],
    ['rerank_max_length', 'Длина пары реранкера'],
    ['rerank_batch', 'Батч реранкера'],
  ];

  function renderParams(params) {
    const body = $('params');
    body.innerHTML = '';
    if (!params || !Object.keys(params).length) {
      body.innerHTML = '<tr><td colspan="2" class="muted">нет данных</td></tr>';
      return;
    }
    for (const [key, label] of paramRows) {
      if (!(key in params)) continue;
      const value = params[key];
      const row = document.createElement('tr');
      const name = document.createElement('td');
      name.textContent = label;
      const val = document.createElement('td');
      val.textContent = typeof value === 'boolean' ? (value ? 'да' : 'нет') : fmt(value);
      row.append(name, val);
      body.appendChild(row);
    }
  }

  function downloadLabel(item) {
    const percent = Math.round(item.percent || 0);
    if (item.status === 'error') return 'ошибка: ' + (item.error || 'неизвестно');
    if (item.status === 'ready') return item.cached ? 'уже в кэше' : 'скачано';
    if (item.status === 'local') return 'локальный кэш';
    if (item.status === 'downloading') {
      return percent + '%' + (item.total ? ' · ' + mib(item.downloaded) + ' / ' + mib(item.total) : '');
    }
    return 'проверка кэша…';
  }

  function renderDownloads(items) {
    const panel = $('download-panel');
    const container = $('downloads');
    panel.style.display = items.length ? 'block' : 'none';
    const active = items.some(item => ['pending', 'checking', 'downloading'].includes(item.status));
    $('download-title').textContent = active ? 'Загрузка моделей…' : 'Модели';
    container.innerHTML = '';
    for (const item of items) {
      const row = document.createElement('div');
      row.className = 'dlrow';
      const head = document.createElement('div');
      head.className = 'dlhead';
      const name = document.createElement('span');
      name.textContent = item.repo;
      const label = document.createElement('span');
      label.textContent = downloadLabel(item);
      head.append(name, label);
      const bar = document.createElement('div');
      bar.className = 'bar' + (item.status === 'error' ? ' error' : '');
      const fill = document.createElement('i');
      fill.style.width = Math.max(0, Math.min(100, item.percent || 0)) + '%';
      bar.appendChild(fill);
      row.append(head, bar);
      container.appendChild(row);
    }
  }

  async function refresh() {
    try {
      const response = await fetch('/metrics?window=' + windowSec, {cache: 'no-store'});
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const data = await response.json();
      const stats = data.stats || {};
      const metrics = data.telemetry || {};
      const gpu = stats.gpu_memory || {};
      const downloads = stats.download || [];
      const loading = downloads.find(item =>
        item.status === 'downloading' || item.status === 'checking' || item.status === 'pending');

      $('version').textContent = stats.version ? 'v' + stats.version : '';

      const status = $('status');
      status.textContent = stats.model_error ? 'ошибка модели'
        : loading ? (loading.status === 'downloading'
            ? 'загрузка моделей ' + Math.round(loading.percent || 0) + '%'
            : 'проверка моделей')
        : stats.busy_with ? 'занят: ' + stats.busy_with
        : stats.model_loaded ? 'готов' : 'прогрев';
      status.className = 'pill' + (stats.model_error ? ' bad'
        : (loading || stats.busy_with ? ' warn' : ''));
      renderDownloads(downloads);
      renderParams(stats.model_parameters);
      $('model').textContent = stats.model_loaded ? 'загружена' : 'нет';
      $('reranker').textContent = stats.reranker_loaded ? 'загружен' : 'нет';
      $('device').textContent = fmt(stats.device);
      $('busy').textContent = fmt(stats.busy_with);
      $('requests').textContent = fmt(metrics.requests);
      $('errors').textContent = fmt(metrics.errors);
      $('avg').textContent = fmt(metrics.avg_ms) + ' мс';
      $('p95').textContent = fmt(metrics.p95_ms) + ' мс';
      $('gpu').textContent = gpu.allocated == null ? 'нет GPU'
        : mib(gpu.allocated) + ' / ' + mib(gpu.total);
      $('error').textContent = stats.model_error || '';

      const routes = $('routes');
      routes.innerHTML = '';
      const entries = Object.entries(metrics.by_route || {});
      if (!entries.length) {
        routes.innerHTML = '<tr><td colspan="2" class="muted">нет данных</td></tr>';
      } else {
        for (const [route, count] of entries) {
          const row = document.createElement('tr');
          const name = document.createElement('td');
          name.textContent = route;
          const value = document.createElement('td');
          value.textContent = String(count);
          row.append(name, value);
          routes.appendChild(row);
        }
      }
      history = metrics.history || [];
      draw();
    } catch (error) {
      $('status').textContent = 'нет связи';
      $('status').className = 'pill bad';
      $('error').textContent = String(error);
    }
  }

  function draw() {
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    canvas.width = width * dpr; canvas.height = height * dpr;
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const left = 42, right = 12, top = 12, bottom = 26;
    const plotWidth = width - left - right, plotHeight = height - top - bottom;
    ctx.strokeStyle = '#30363d'; ctx.fillStyle = '#8b949e'; ctx.font = '11px sans-serif';
    for (let i = 0; i <= 4; i++) {
      const y = top + plotHeight * i / 4;
      ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(left + plotWidth, y); ctx.stroke();
    }
    if (history.length < 2) {
      ctx.fillText('данных пока мало', left + 8, top + 24);
      return;
    }
    const maxRequests = Math.max(1, ...history.map(p => p.requests));
    for (let i = 0; i <= 4; i++) {
      const y = top + plotHeight * i / 4;
      ctx.fillText(String(Math.round(maxRequests * (4 - i) / 4)), 8, y + 4);
    }
    const maxLatency = Math.max(1, ...history.map(p => p.avg_ms));
    const x = i => left + plotWidth * i / (history.length - 1);
    const yReq = v => top + plotHeight * (1 - v / maxRequests);
    const yLat = v => top + plotHeight * (1 - v / maxLatency);

    ctx.beginPath();
    history.forEach((p, i) => i ? ctx.lineTo(x(i), yReq(p.requests)) : ctx.moveTo(x(i), yReq(p.requests)));
    ctx.lineTo(x(history.length - 1), top + plotHeight); ctx.lineTo(x(0), top + plotHeight);
    ctx.closePath(); ctx.fillStyle = 'rgba(88,166,255,.18)'; ctx.fill();
    const line = (value, color) => {
      ctx.beginPath();
      history.forEach((p, i) => i ? ctx.lineTo(x(i), value(p)) : ctx.moveTo(x(i), value(p)));
      ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.stroke();
    };
    line(p => yReq(p.requests), '#58a6ff');
    line(p => yLat(p.avg_ms), '#d29922');
    ctx.fillStyle = '#8b949e';
    ctx.fillText(new Date(history[0].ts * 1000).toLocaleTimeString(), left, height - 6);
    const lastLabel = new Date(history[history.length - 1].ts * 1000).toLocaleTimeString();
    ctx.fillText(lastLabel, left + plotWidth - ctx.measureText(lastLabel).width, height - 6);
  }

  canvas.addEventListener('mousemove', event => {
    if (!history.length) return;
    const rect = canvas.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const index = Math.max(0, Math.min(history.length - 1,
      Math.round((px - 42) / (rect.width - 54) * (history.length - 1))));
    const point = history[index];
    lastPoint = point;
    tip.style.display = 'block';
    tip.style.left = (event.clientX - rect.left + 12) + 'px';
    tip.style.top = (event.clientY - rect.top + 12) + 'px';
    tip.textContent = new Date(point.ts * 1000).toLocaleTimeString()
      + ' · запросов: ' + point.requests + ' · отклик: ' + point.avg_ms + ' мс';
  });
  canvas.addEventListener('mouseleave', () => { tip.style.display = 'none'; });

  buttons.forEach(button => button.addEventListener('click', () => {
    buttons.forEach(b => b.classList.remove('active'));
    button.classList.add('active');
    windowSec = Number(button.dataset.window);
    refresh();
  }));
  $('pause').addEventListener('click', () => {
    paused = !paused;
    $('pause').textContent = paused ? 'продолжить' : 'пауза';
  });
  window.addEventListener('resize', draw);
  refresh();
  setInterval(() => { if (!paused) refresh(); }, 2000);
})();
</script>
</body>
</html>
"""
