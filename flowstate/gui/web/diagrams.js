// The flow diagrams and the balance chart

const INK = '#222725', SOFT = '#5f6763', LINE = '#d9dcd8', HUB = '#59615d';
const COLOURS = {
  'Groceries': '#6f9152', 'Eating out': '#c9783f', 'Transport': '#4f7f9c', 'Subscriptions': '#8a6a9e',
  'Bills': '#a8894a', 'Rent': '#9a5b4d', 'Shopping': '#b8607f', 'Entertainment': '#c2a23c', 'Health': '#4d9a86',
  'Gifts': '#c25f5a', 'Payments to people': '#7d7f45', 'Payments from people': '#5f9a6e', 'Wages': '#3f7d5b',
  'Allowance': '#78a35a', 'Refunds': '#4f9aa8', 'Transfers': '#6674b0', 'From balance': '#2f8c93',
  'Left over': '#2f8c93', 'Other': '#7b736b', 'Uncategorised': '#969c98',
};
const ACCOUNT_COLOURS = ['#3f7d5b', '#c9783f', '#6674b0', '#b8607f', '#4f7f9c', '#a8894a', '#8a6a9e', '#4d9a86'];
const FONT = 'Segoe UI, sans-serif';
const WIDTH = 1120, LEFT = 250, RIGHT = 850, NODE = 16, GAP = 24, TOP = 30;

const money = cents =>
  (cents < 0 ? '-' : '') + '$' + (Math.abs(cents) / 100).toLocaleString('en-NZ', { minimumFractionDigits: 2 });

function svgEl(tag, attributes, text) {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const name in attributes) element.setAttribute(name, attributes[name]);
  if (text !== undefined) element.textContent = text;
  return element;
}

const flowSize = flow => Math.max(flow.in, flow.out);

// scale is pixels per cent, so diagrams given the same scale can be compared
function drawFlow(svg, flow, scale, onPick) {
  svg.replaceChildren();
  const income = [...flow.income], spending = [...flow.spending];
  if (flow.from_balance) income.push(['From balance', flow.from_balance]);
  if (flow.left_over) spending.push(['Left over', flow.left_over]);

  const nodes = [{ id: 'hub' }], links = [];
  for (const [category, value] of income) {
    nodes.push({ id: 'in ' + category, category });
    links.push({ source: 'in ' + category, target: 'hub', value, category, way: 'in' });
  }
  for (const [category, value] of spending) {
    nodes.push({ id: 'out ' + category, category });
    links.push({ source: 'hub', target: 'out ' + category, value, category, way: 'out' });
  }

  const most = Math.max(income.length, spending.length);
  const bottom = TOP + flowSize(flow) * scale + (most - 1) * GAP;
  svg.setAttribute('viewBox', `0 0 ${WIDTH} ${Math.ceil(bottom + 14)}`);
  const graph = d3.sankey().nodeId(n => n.id).nodeWidth(NODE).nodePadding(GAP).nodeSort(null).linkSort(null)
    .extent([[LEFT, TOP], [RIGHT, bottom]])({ nodes, links });
  const path = d3.sankeyLinkHorizontal();

  for (const link of graph.links) {
    const band = svgEl('path', {
      class: 'band', d: path(link), fill: 'none', stroke: COLOURS[link.category],
      'stroke-width': Math.max(1.5, link.width), opacity: .42,
    });
    band.append(svgEl('title', {}, `${link.category}: ${money(link.value)}`));
    if (link.category === 'From balance' || link.category === 'Left over') {
      band.style.cursor = 'default';
    } else {
      band.dataset.key = link.way + ' ' + link.category;
      band.addEventListener('click', () => onPick(link.way, link.category));
    }
    svg.append(band);
  }
  for (const node of graph.nodes) {
    const hub = node.id === 'hub', left = node.id.startsWith('in ');
    svg.append(svgEl('rect', {
      x: node.x0, y: node.y0, width: NODE, height: Math.max(1.5, node.y1 - node.y0),
      fill: hub ? HUB : COLOURS[node.category],
    }));
    const place = hub
      ? { x: (node.x0 + node.x1) / 2, y: node.y0 - 10, 'text-anchor': 'middle' }
      : { x: left ? node.x0 - 10 : node.x1 + 10, y: (node.y0 + node.y1) / 2 + 5, 'text-anchor': left ? 'end' : 'start' };
    const label = svgEl('text', { ...place, 'font-size': 14, 'font-family': FONT });
    const name = hub ? (flow.from_balance ? 'Money out' : 'Money in') : node.category;
    label.append(svgEl('tspan', { fill: INK }, name), svgEl('tspan', { fill: SOFT, dx: 7 }, money(node.value)));
    svg.append(label);
  }
}

function drawBalances(svg, days, names, onDay) {
  svg.replaceChildren();
  const height = 240, left = 76, right = WIDTH - 12, top = 12, bottom = height - 30;
  svg.setAttribute('viewBox', `0 0 ${WIDTH} ${height}`);
  const values = days.flatMap(day => day[2]).filter(v => v !== null);
  let low = Math.min(0, ...values), high = Math.max(0, ...values);
  if (low === high) high = low + 100;
  const size = 10 ** Math.floor(Math.log10((high - low) / 4));
  const step = [1, 2, 5, 10].map(n => n * size).find(s => (high - low) / s <= 5);
  low = Math.floor(low / step) * step;
  high = Math.ceil(high / step) * step;
  const x = i => days.length > 1 ? left + (right - left) * i / (days.length - 1) : (left + right) / 2;
  const y = v => bottom - (bottom - top) * (v - low) / (high - low);
  const text = (place, value) => svgEl('text', { 'font-size': 12, 'font-family': FONT, fill: SOFT, ...place }, value);

  for (let v = low; v <= high + step / 2; v += step) {
    svg.append(
      svgEl('line', { x1: left, x2: right, y1: y(v), y2: y(v), stroke: v === 0 ? '#969c98' : LINE }),
      text({ x: left - 8, y: y(v) + 4, 'text-anchor': 'end' }, money(v).replace(/\.00$/, '')));
  }
  const every = Math.max(1, Math.ceil(days.length / 8));
  days.forEach((day, i) => {
    if (i % every === 0 && x(i) < right - 30) svg.append(text({ x: x(i), y: height - 8 }, day[1].slice(0, 6)));
  });
  names.forEach((name, n) => {
    let line = '', drawing = false;
    days.forEach((day, i) => {
      if (day[2][n] === null) { drawing = false; return; }
      line += `${drawing ? 'L' : 'M'}${x(i).toFixed(1)} ${y(day[2][n]).toFixed(1)}`;
      drawing = true;
    });
    svg.append(svgEl('path', {
      d: line, fill: 'none', stroke: ACCOUNT_COLOURS[n % ACCOUNT_COLOURS.length], 'stroke-width': 2, 'stroke-linecap': 'round',
    }));
  });

  const marker = svgEl('line', { y1: top, y2: bottom, stroke: SOFT, visibility: 'hidden' });
  svg.append(marker);
  svg.onmousemove = event => {
    const box = svg.getBoundingClientRect(), at = (event.clientX - box.left) / box.width * WIDTH;
    const i = Math.min(days.length - 1, Math.max(0, Math.round((at - left) / (right - left) * (days.length - 1))));
    marker.setAttribute('x1', x(i));
    marker.setAttribute('x2', x(i));
    marker.setAttribute('visibility', 'visible');
    onDay(i);
  };
  svg.onmouseleave = () => { marker.setAttribute('visibility', 'hidden'); onDay(days.length - 1); };
}

// All the diagrams on screen as one PNG, in base64
async function flowsAsPng(flows) {
  const parts = flows.map(({ svg, title }) => ({ svg, title, height: Number(svg.getAttribute('viewBox').split(' ')[3]) }));
  const height = parts.reduce((sum, part) => sum + part.height + 50, 10);
  const whole = svgEl('svg', { xmlns: 'http://www.w3.org/2000/svg', width: WIDTH, height });
  whole.append(svgEl('rect', { width: '100%', height: '100%', fill: '#ffffff' }));
  let at = 10;
  for (const part of parts) {
    whole.append(svgEl('text', { x: 24, y: at + 22, 'font-size': 17, 'font-family': FONT, 'font-weight': 600, fill: INK }, part.title));
    const group = svgEl('g', { transform: `translate(0 ${at + 40})` });
    for (const child of part.svg.children) group.append(child.cloneNode(true));
    whole.append(group);
    at += part.height + 50;
  }
  const image = new Image();
  image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(whole));
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH * 2;
  canvas.height = height * 2;
  canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/png').split(',')[1];
}
