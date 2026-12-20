// Draws what Python sends and passes back what the user does. Text from bank files only
// ever goes in as textContent, so it can't become part of the page

const $ = id => document.getElementById(id);
const FEW = 6, PAGE = 150;
let data = { loaded: false };
let view = 'combined';  // or 'accounts'
let picked = null;  // the band that was clicked, {way, category, account}
let asking = null;  // the transaction being moved, {index, category}
let allQuestions = false, shownRows = PAGE;

function make(tag, text, attributes = {}) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  for (const name in attributes) element.setAttribute(name, attributes[name]);
  return element;
}

function say(text, problem = false) {
  if (!data.loaded) { $('start-problem').textContent = text; return; }
  $('message').textContent = text;
  $('message').classList.toggle('problem', problem);
  if (problem) $('message').scrollIntoView({ block: 'nearest' });
}

// Returns whether it worked
function show(result) {
  if (result.error) { say(result.error, true); return false; }
  data = result;
  asking = null;
  draw();
  say('');
  return true;
}

// --- files ---

const read = file => new Promise((done, failed) => {
  const reader = new FileReader();
  reader.onload = () => done({ name: file.name, data: reader.result.split(',')[1] || '' });
  reader.onerror = () => failed(reader.error);
  reader.readAsDataURL(file);
});

async function addFiles(list) {
  if (!list.length) return;
  let files;
  try {
    files = await Promise.all([...list].map(read));
  } catch {
    say("Couldn't read that. Drop CSV files, not folders.", true);
    return;
  }
  const result = await pywebview.api.add_files(files);
  if (!result.error) { picked = null; shownRows = PAGE; allQuestions = false; }
  show(result);
}

for (const name of ['dragenter', 'dragover']) {
  addEventListener(name, event => { event.preventDefault(); document.body.classList.add('dropping'); });
}
addEventListener('dragleave', event => { if (!event.relatedTarget) document.body.classList.remove('dropping'); });
addEventListener('drop', event => {
  event.preventDefault();
  document.body.classList.remove('dropping');
  addFiles(event.dataTransfer.files);
});
$('browse').onclick = $('add').onclick = () => $('picker').click();
$('picker').onchange = async () => { await addFiles($('picker').files); $('picker').value = ''; };
$('again').onclick = async () => {
  picked = null;
  view = 'combined';
  $('search').value = '';
  show(await pywebview.api.start_again());
};

async function save(button, action) {
  button.disabled = true;
  try {
    const result = await action();
    if (result.error) say(result.error, true);
    else if (result.saved) say(`Saved ${result.saved}`);
  } finally {
    button.disabled = false;
  }
}
$('save-excel').onclick = () => save($('save-excel'), () => pywebview.api.save_excel());
$('save-image').onclick = () => save($('save-image'), async () => {
  const flows = shownFlows();
  return flows.some(f => flowSize(f.flow)) ? pywebview.api.save_image(await flowsAsPng(flows)) : { error: "There's no diagram to save." };
});

// --- page ---

function draw() {
  $('start').hidden = data.loaded;
  $('money').hidden = !data.loaded;
  if (!data.loaded) return;
  const several = data.accounts.length > 1;
  if (!several) view = 'combined';
  $('period').textContent = `${data.period}, ${several ? `${data.accounts.length} accounts` : data.accounts[0].name}`;

  const notices = [...data.notices];
  if (data.periods.length) {
    notices.unshift('These accounts cover different dates, so their closing balances are from different days. '
      + `${data.periods.join('; ')}.`);
  }
  $('notices').replaceChildren(...notices.map(notice => make('li', notice)));
  $('tabs').hidden = !several;
  for (const tab of $('tabs').children) {
    tab.setAttribute('aria-pressed', tab.dataset.view === view);
    tab.onclick = () => { view = tab.dataset.view; picked = asking = null; draw(); };
  }
  drawFlows();
  drawQuestions();

  drawBalance();
  drawRows();

  const count = data.remembered;
  $('remembered').textContent = count
    ? `${count} saved ${count === 1 ? 'answer' : 'answers'}, kept only on this computer.` : 'No saved answers yet.';
  $('forget').hidden = !count;
  $('forget-yes').hidden = $('forget-no').hidden = true;
}

function shownFlows() {
  if (view === 'accounts') return data.accounts.map(flow => ({ flow, title: flow.name }));
  return [{ flow: data.combined, title: data.accounts.length === 1 ? data.accounts[0].name : data.combined.name }];
}

function drawBalance() {
  const several = data.accounts.length > 1, showIn = $('show-in').checked, showOut = $('show-out').checked;
  const key = (colour, text) => {
    const part = make('span', text);
    part.prepend(make('i', '', { style: `background:${colour}` }));
    return part;
  };
  const onDay = i => {
    const [, date, balances] = data.balances[i], [moneyIn, moneyOut] = data.daily[i];
    // Doubles as the colour key
    $('balance-now').replaceChildren(make('span', date),
      ...data.accounts.map((account, a) => key(ACCOUNT_COLOURS[a % ACCOUNT_COLOURS.length],
        `${several ? account.name : 'Balance'} ${balances[a] === null ? 'not covered' : money(balances[a])}`)),
      ...(showIn ? [key(IN_COLOUR, `In ${money(moneyIn)}`)] : []),
      ...(showOut ? [key(OUT_COLOUR, `Out ${money(moneyOut)}`)] : []));
  };
  drawBalances($('balance'), data.balances, data.accounts.length, data.daily, showIn, showOut, $('flows').clientWidth, onDay);
  onDay(data.balances.length - 1);
}

function balanceNote(flow) {
  if (flow.from_balance) return `${money(flow.from_balance)} more went out than came in. That part was paid from money already in your `
    + `${view === 'combined' && data.accounts.length > 1 ? 'accounts' : 'account'}, shown as "From balance".`;
  if (flow.left_over) return `${money(flow.left_over)} of the money that came in wasn't spent, shown as "Left over".`;
  return '';
}

function drawFlows() {
  const flows = shownFlows(), scale = flowScale(flows.map(f => f.flow)), width = $('flows').clientWidth;
  $('flows').replaceChildren(...flows.map(({ flow, title }, i) => {
    const box = make('div', undefined, { class: 'flow' });
    if (view === 'accounts') box.append(make('h2', flow.name));
    const totals = make('dl');
    for (const [label, value] of [['Opening balance', flow.opening], ['Money in', flow.in], ['Money out', flow.out],
      ['Net', flow.net], ['Closing balance', flow.closing]]) {
      const pair = make('div');
      pair.append(make('dt', label), make('dd', money(value)));
      totals.append(pair);
    }
    box.append(totals);
    const notes = [balanceNote(flow)];
    if (view === 'combined' && data.moved) notes.push(`${money(data.moved)} moved between these accounts isn't counted.`);
    if (notes.some(Boolean)) box.append(make('p', notes.filter(Boolean).join(' ')));
    if (!flowSize(flow)) {
      box.append(make('p', 'No money moved in this period.'));
      return box;
    }
    const svg = svgEl('svg', { role: 'img', 'aria-label': `Where the money came from and went, ${title}` });
    const account = view === 'combined' ? null : i;
    drawFlow(svg, flow, scale, width, (way, category) => {
      const same = picked && picked.way === way && picked.category === category && picked.account === account;
      picked = same ? null : { way, category, account };
      asking = null;
      shownRows = PAGE;
      markPicked();
      drawRows();
      // Next to the diagram already, unless the window is narrow
      if (picked) $('list').scrollIntoView({ block: 'nearest' });
      $('list').scrollTop = 0;
    });
    box.append(svg);
    return box;
  }));
  markPicked();
}

function markPicked() {
  document.querySelectorAll('.flow').forEach((box, i) => {
    const here = picked && (picked.account === null || picked.account === i);
    box.classList.toggle('picking', !!picked);
    for (const band of box.querySelectorAll('.band')) {
      band.classList.toggle('picked', !!here && band.dataset.key === `${picked.way} ${picked.category}`);
    }
  });
}

function categorySelect(way, current, label, onChoose) {
  const select = make('select', undefined, { 'aria-label': label });
  const sorted = data.choices[way].includes(current);
  if (!sorted) select.append(make('option', current ?? 'Choose…', { value: '' }));
  for (const category of data.choices[way]) select.append(make('option', category, { value: category }));
  select.value = sorted ? current : '';
  select.onchange = () => select.value && onChoose(select.value);
  return select;
}

function drawQuestions() {
  const all = data.questions;
  $('questions-section').hidden = !all.length;
  $('questions-title').textContent = `${all.length} ${all.length === 1 ? 'payee needs' : 'payees need'} a category`;
  $('questions').replaceChildren(...all.slice(0, allQuestions ? all.length : FEW).map(q => {
    const row = make('li'), about = make('div', q.payee);
    const memo = q.memo && q.memo !== 'EFTPOS' ? `, "${q.memo}"` : '';
    about.append(make('small',
      `${money(q.cents)} ${q.way}, ${q.count} ${q.count === 1 ? 'transaction' : 'transactions'}${memo}`));
    row.append(about, categorySelect(q.way, undefined, `Category for ${q.payee}`, category => moveTo(q.index, category, true)));
    return row;
  }));
  $('more-questions').hidden = all.length <= FEW;
  $('more-questions').textContent = allQuestions ? 'Show fewer' : `Show all ${all.length}`;
  $('more-questions').onclick = () => { allQuestions = !allQuestions; drawQuestions(); };
}

async function moveTo(index, category, wholePayee) {
  const name = data.transactions[index].name;
  if (show(await pywebview.api.move(index, category, wholePayee))) {
    say(wholePayee ? `${name} is now in ${category}.` : `Moved one transaction to ${category}.`);
  }
}

function isShown(t, search) {
  if (picked) {
    if (t.way !== picked.way || t.category !== picked.category) return false;
    if (picked.account === null ? t.own : t.account_index !== picked.account) return false;
  }
  return !search || [t.payee, t.memo, t.category, t.date, t.name, t.account, money(t.cents)]
    .some(value => value.toLowerCase().includes(search));
}

function drawRows() {
  const search = $('search').value.trim().toLowerCase();
  const rows = data.transactions.filter(t => isShown(t, search))
    .sort((a, b) => b.day.localeCompare(a.day) || b.index - a.index);
  const where = picked && picked.account !== null ? `, ${data.accounts[picked.account].name}` : '';
  const total = rows.reduce((sum, t) => sum + t.cents, 0), count = `${rows.length} ${rows.length === 1 ? 'transaction' : 'transactions'}`;
  $('list-title').textContent = picked ? picked.category + where : 'All transactions';
  $('list-about').textContent = picked
    ? `${count}, ${money(Math.abs(total))} ${picked.way}` : `${count}. Click a band in the diagram to see what's in it.`;
  $('show-all').hidden = !picked;
  const several = data.accounts.length > 1;
  $('rows').replaceChildren(...rows.slice(0, shownRows).flatMap(t => {
    const row = make('li'), about = make('div', t.payee, { class: 'about' }), side = make('div', money(t.cents), { class: 'side' });
    if (t.memo && t.memo !== 'EFTPOS') about.append(make('small', t.memo));
    about.append(make('small', several ? `${t.date}, ${t.account}` : t.date));
    if (t.own) about.append(make('small', 'Between your accounts, so not counted in All accounts'));
    const select = categorySelect(t.way, t.category, `Category for ${t.payee}, ${t.date}`, chosen => {
      asking = { index: t.index, category: chosen };
      drawRows();
      document.querySelector('.asking button').focus();
    });
    side.append(select);
    row.append(about, side);
    if (!asking || asking.index !== t.index) return [row];
    select.value = asking.category;
    return [row, askWhich(t, asking.category)];
  }));
  $('more-rows').hidden = rows.length <= shownRows;
}

// Just this one (a gift, say) or everything from the payee?
function askWhich(t, category) {
  const row = make('li', undefined, { class: 'asking' });
  const count = data.transactions.filter(other => other.name === t.name && other.way === t.way).length;
  const one = make('button', 'Just this one'), every = make('button', `Everything from ${t.name} (${count})`);
  const cancel = make('button', 'Cancel');
  one.onclick = () => moveTo(t.index, category, false);
  every.onclick = () => moveTo(t.index, category, true);
  cancel.onclick = () => { asking = null; drawRows(); };
  row.append(make('p', `Move to ${category}:`), ...(t.single ? [one] : []), every, cancel);
  return row;
}

$('show-in').onchange = $('show-out').onchange = drawBalance;
// The diagrams are drawn to fit, so draw them again when there's more or less room
let drawnWidth = 0;
new ResizeObserver(() => {
  const width = $('flows').clientWidth;
  if (!data.loaded || !width || width === drawnWidth) return;
  drawnWidth = width;
  drawFlows();
  drawBalance();
}).observe($('flows'));
$('search').oninput = () => { shownRows = PAGE; asking = null; drawRows(); };
$('show-all').onclick = () => { picked = null; markPicked(); drawRows(); };
$('more-rows').onclick = () => { shownRows += PAGE; drawRows(); };
$('forget').onclick = () => { $('forget').hidden = true; $('forget-yes').hidden = $('forget-no').hidden = false; };
$('forget-no').onclick = () => { $('forget').hidden = false; $('forget-yes').hidden = $('forget-no').hidden = true; };
$('forget-yes').onclick = async () => {
  if (show(await pywebview.api.forget_answers())) say('Saved answers forgotten.');
};

addEventListener('pywebviewready', async () => show(await pywebview.api.start()));
