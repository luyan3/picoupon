(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const rows = [...document.querySelectorAll('.row')];
  const panels = [...document.querySelectorAll('[data-detail]')];
  const captions = [...document.querySelectorAll('[data-zh]')];
  const narrow = matchMedia('(max-width:660px)');
  const drawing = byId('drawing');
  const requested = new URLSearchParams(location.search).get('lang');
  let chinese = requested ? requested === 'zh' : navigator.language.startsWith('zh');
  const local = (en, zh) => chinese ? zh : en;
  let index = rows.findIndex(row => row.getAttribute('aria-pressed') === 'true');
  let mode = narrow.matches ? 'cell' : 'fit';
  let dimensions = true;
  const views = {
    fit: ['0 0 1000 565', 'both'],
    cell: ['0 0 540 565', 'single'],
    zoom: ['523 0 470 565', 'gap']
  };

  function project() {
    const straight = panels[index].dataset.radius === '—';
    const selected = straight ? 'fit' : mode;
    const [box, style] = views[selected];
    const stacked = narrow.matches && !straight && selected === 'fit';
    drawing.setAttribute('viewBox', stacked ? '0 0 540 1115' : box);
    drawing.setAttribute('class', (stacked ? 'stacked' : style) +
      (dimensions ? '' : ' hide-dims'));
    for (const id in views) {
      const button = byId(id);
      button.setAttribute('aria-pressed', String(id === selected));
      button.disabled = straight && id !== 'fit';
    }
    byId('fit').querySelector('span').textContent = straight ?
      local('Bus', '直波导') : local('Both', '全图');
    byId('dimensions').disabled = straight;
    byId('dimensions').setAttribute('aria-pressed', String(straight || dimensions));
  }

  function select(next, focus = false) {
    index = (next + rows.length) % rows.length;
    const picked = rows[index];
    for (const [i, row] of rows.entries()) {
      row.setAttribute('aria-pressed', String(i === index));
      row.tabIndex = i === index ? 0 : -1;
      panels[i].setAttribute('display', i === index ? 'inline' : 'none');
    }
    byId('active').textContent = picked.dataset.lane;
    const data = panels[index].dataset;
    for (const key of ['radius', 'gap', 'west', 'east', 'center'])
      byId(key).textContent = data[key];
    if (focus) picked.focus({preventScroll:true});
    const map = picked.parentElement;
    const bounds = map.getBoundingClientRect(), r = picked.getBoundingClientRect();
    if (r.top < bounds.top || r.bottom > bounds.bottom)
      map.scrollTop += (r.top + r.bottom - bounds.top - bounds.bottom) / 2;
    project();
  }

  function translate() {
    document.documentElement.lang = chinese ? 'zh-CN' : 'en';
    document.title = local('picoupon | Microring layout', 'picoupon | 微环测试片版图');
    captions.forEach(node => {
      node.dataset.en ??= node.textContent;
      node.textContent = local(node.dataset.en, node.dataset.zh);
    });
    byId('lang').textContent = local('中文', 'English');
    byId('lang').lang = local('zh-CN', 'en');
    byId('prev').setAttribute('aria-label', local('Previous cell', '上一个器件'));
    byId('next').setAttribute('aria-label', local('Next cell', '下一个器件'));
    document.querySelector('nav').setAttribute('aria-label',local('Downloads','下载文件'));
    for (const row of rows) {
      row.setAttribute('aria-label', row.dataset.lane + local(', port y ', '，端口 y 坐标 ') +
        row.lastElementChild.textContent + ' µm');
    }
    select(index);
  }

  rows.forEach((row, i) => {
    row.onclick = event => {
      select(i);
      // Keep the selected drawing in sight when the map sits below it.
      if (event.detail && matchMedia('(max-width:900px)').matches) {
        document.querySelector('figure').scrollIntoView({block:'start'});
      }
    };
  });
  byId('prev').onclick = () => select(index - 1);
  byId('next').onclick = () => select(index + 1);
  byId('lang').onclick = () => {chinese = !chinese; translate();};
  for (const key in views) byId(key).onclick = () => {mode = key; project();};
  byId('dimensions').onclick = () => {dimensions = !dimensions; project();};
  narrow.addEventListener('change', () => {mode = narrow.matches ? 'cell' : 'fit'; project();});
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
    const inMap = event.target.classList.contains('row');
    const key = event.key;
    if (key === 'ArrowDown' || key === 'ArrowUp') {
      event.preventDefault();
      select(index + (key === 'ArrowDown' ? 1 : -1), inMap);
    } else if (inMap && (key === 'Home' || key === 'End')) {
      event.preventDefault();
      select(key === 'Home' ? 0 : rows.length - 1, true);
    }
  });
  translate();
})();
