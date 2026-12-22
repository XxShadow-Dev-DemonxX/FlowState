// Draws what Python sends and passes back what the user does. Text from bank files only
// ever goes in as textContent, so it can't become part of the page

const $ = id => document.getElementById(id);
const FEW = 6, PAGE = 150, NEW = 'new', FEW_PAYEES = 5;
let data = { loaded: false };
let view = 'combined';  // or 'accounts'
let picked = null;  // the band that was clicked, {way, category, account}, and payee if one was too
let asking = null;  // the transaction being moved, {index, category}
let allPayees = false, allQuestions = false, shownRows = PAGE;

// Categories have an id that stays the same and a name the user can change.
// Uncategorised, From balance and Left over aren't in the list, and their id is their name
const nameOf = (way, id) => data.categories[way].find(category => category.id === id)?.name ?? id;

// How guesses are marked in the list. Searching for these words finds them
const GUESSES = { guess: 'Guessed', ai: 'AI guess' };
const GUESS_ABOUT = {
  guess: 'Guessed from how it was paid: money from or to a person, by name or account number. Keep it if that\'s right.',
  ai: 'Suggested by the AI. Keep it if it\'s right, or pick another category.',
};

const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;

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
  $('undo').hidden = !data.undo;
  $('undo').title = data.undo && `Undo ${data.undo}`;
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
  aiResult = null;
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
  return flows.some(f => flowSize(f.flow)) ? pywebview.api.save_image(await flowsAsPng(flows, nameOf)) : { error: "There's no diagram to save." };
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
  // Folded at first, and opened again only when there's a new warning
  const seen = $('notices').textContent;
  $('notices').replaceChildren(...notices.map(notice => make('li', notice)));
  if ($('notices').textContent !== seen) $('warnings').open = false;
  $('warnings').hidden = !notices.length;
  $('warnings-title').textContent = notices.length === 1 ? 'Check this:' : `${notices.length} things to check:`;
  $('warnings-first').textContent = notices[0] || '';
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
  if (flow.from_balance) return `${money(flow.from_balance)} more went out than came in. That part was paid from money that `
    + `already existed in your ${view === 'combined' && data.accounts.length > 1 ? 'account balances' : 'account balance'}, `
    + 'shown as "From balance".';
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
    drawFlow(svg, flow, scale, width, nameOf, (way, category) => {
      const same = picked && picked.way === way && picked.category === category && picked.account === account;
      picked = same ? null : { way, category, account };
      allPayees = false;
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
  const sorted = data.categories[way].some(category => category.id === current);
  if (!sorted) select.append(make('option', current ?? 'Choose…', { value: '' }));
  for (const { id, name } of data.categories[way]) select.append(make('option', name, { value: id }));
  select.append(make('option', 'New category…', { value: NEW }));
  select.value = sorted ? current : '';
  select.onchange = () => {
    if (select.value === NEW) {
      select.value = sorted ? current : '';
      askNew(way, onChoose);
    } else if (select.value) onChoose(select.value);
  };
  return select;
}

function drawQuestions() {
  const all = data.questions;
  // Stays up after the AI has sorted everything, so its result can be seen next to the button
  $('questions-section').hidden = !all.length && !aiResult;
  $('questions-title').textContent = all.length
    ? `${all.length} ${all.length === 1 ? 'payee needs' : 'payees need'} a category` : 'Every payee has a category';
  $('questions-about').hidden = !all.length;
  $('questions').replaceChildren(...all.slice(0, allQuestions ? all.length : FEW).map(q => {
    const row = make('li'), about = make('div', q.payee);
    const memo = q.memo && q.memo !== 'EFTPOS' ? `, "${q.memo}"` : '';
    about.append(make('small',
      `${money(q.cents)} ${q.way}, ${q.count} ${q.count === 1 ? 'transaction' : 'transactions'}${memo}`));
    row.append(about, categorySelect(q.way, undefined, `Category for ${q.payee}`, category => moveTo(q.index, category, true)));
    return row;
  }));
  const running = data.ai.running;
  $('ai-row').hidden = !data.ai.on && !running && !aiResult;
  $('suggest').hidden = running || !all.length;
  $('ai-stop').hidden = !running;
  $('ai-show').hidden = running || !aiResult?.guessed || !data.transactions.some(t => t.source === 'ai');
  $('ai-undo').hidden = running || data.undo !== "the AI's suggestions";
  $('ai-progress').classList.toggle('problem', !running && !!aiResult?.problem);
  if (running) watchAI();
  else $('ai-progress').textContent = aiResult ? aiResult.text : `Uses ${data.ai.model} in Ollama, on this computer.`;
  $('more-questions').hidden = all.length <= FEW;
  $('more-questions').textContent = allQuestions ? 'Show fewer' : `Show all ${all.length}`;
  $('more-questions').onclick = () => { allQuestions = !allQuestions; drawQuestions(); };
}

async function moveTo(index, category, wholePayee) {
  const { name, way } = data.transactions[index];
  if (show(await pywebview.api.move(index, category, wholePayee))) {
    say(wholePayee ? `${name} is now in ${nameOf(way, category)}.` : `Moved one transaction to ${nameOf(way, category)}.`);
  }
}

function isShown(t, search) {
  if (picked) {
    if (t.way !== picked.way || t.category !== picked.category) return false;
    if (picked.account === null ? t.own : t.account_index !== picked.account) return false;
    if (picked.payee && t.name !== picked.payee) return false;
  }
  return !search || [t.payee, t.memo, nameOf(t.way, t.category), t.date, t.name, t.account, money(t.cents),
    GUESSES[t.source] || '']
    .some(value => value.toLowerCase().includes(search));
}

// Who the money in the clicked category went to or came from. Clicking one shows only its transactions
function drawPayees() {
  const flow = picked && (picked.account === null ? data.combined : data.accounts[picked.account]);
  const payees = flow?.payees[picked.way][picked.category] ?? [];
  if (picked && !payees.some(([name]) => name === picked.payee)) delete picked.payee;  // it was moved somewhere else
  $('payees-box').hidden = payees.length < 2;
  const whole = payees.reduce((sum, [, cents]) => sum + cents, 0);
  const shown = payees.filter(([name], i) => allPayees || i < FEW_PAYEES || name === picked.payee);
  $('payees').replaceChildren(...shown.map(([name, cents, count, memo]) => {
    const row = make('li'), button = make('button', undefined, { 'aria-pressed': name === picked.payee });
    const bar = make('i', '', { style: `width:${cents / whole * 100}%;background:${colourOf(picked.category)}` });
    const about = make('span', name);
    const details = [memo && `"${memo}"`, count > 1 && plural(count, 'transaction')].filter(Boolean);
    if (details.length) about.append(make('small', details.join(', ')));
    button.append(about, make('span', `${money(cents)} (${percent(cents, whole)})`), bar);
    button.onclick = () => {
      if (picked.payee === name) delete picked.payee;
      else picked.payee = name;
      asking = null;
      shownRows = PAGE;
      drawRows();
    };
    row.append(button);
    return row;
  }));
  $('more-payees').hidden = payees.length <= FEW_PAYEES;
  $('more-payees').textContent = allPayees ? 'Show fewer' : `Show all ${payees.length} payees`;
}

function drawRows() {
  drawPayees();
  const search = $('search').value.trim().toLowerCase();
  const rows = data.transactions.filter(t => isShown(t, search))
    .sort((a, b) => b.day.localeCompare(a.day) || b.index - a.index);
  const where = picked && picked.account !== null ? `, ${data.accounts[picked.account].name}` : '';
  const total = rows.reduce((sum, t) => sum + t.cents, 0), count = plural(rows.length, 'transaction');
  $('list-title').textContent = picked ? nameOf(picked.way, picked.category) + where : 'All transactions';
  $('list-about').textContent = picked
    ? `${count}, ${money(Math.abs(total))} ${picked.way}${picked.payee ? `, only ${picked.payee}` : ''}` : `${count}. Click a band in the diagram to see what's in it.`;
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
    // Guesses can be kept as they are, which saves them like any other answer
    if (GUESSES[t.source]) {
      const keep = make('button', 'Keep', { class: 'keep', 'aria-label': `Keep ${nameOf(t.way, t.category)} for ${t.name}` });
      keep.onclick = async () => {
        if (show(await pywebview.api.keep_guess(t.index))) say(`Kept ${nameOf(t.way, t.category)} for ${t.name}.`);
      };
      const about = t.found ? `Found online: ${t.found}. ${GUESS_ABOUT.ai} Shop details © OpenStreetMap contributors.`
        : GUESS_ABOUT[t.source];
      side.append(make('small', GUESSES[t.source], { class: `guessed ${t.source}`, title: about }), keep);
    }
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
  row.append(make('p', `Move to ${nameOf(t.way, category)}:`), ...(t.single ? [one] : []), every, cancel);
  return row;
}

// --- categories ---

const SIDES = { in: 'Money in', out: 'Money out' };

// Adds a category and returns its id, or shows why it couldn't
async function addCategory(way, name, problem) {
  const before = data.categories[way].map(category => category.id);
  const result = await pywebview.api.add_category(way, name);
  if (result.error) { problem.textContent = result.error; return null; }
  show(result);
  return data.categories[way].find(category => !before.includes(category.id)).id;
}

// A small box for a new name, from one of the category lists
function askNew(way, onAdded) {
  $('new-title').textContent = `New category for ${SIDES[way].toLowerCase()}`;
  $('new-name').value = $('new-problem').textContent = '';
  $('new-form').onsubmit = async event => {
    event.preventDefault();
    const id = await addCategory(way, $('new-name').value, $('new-problem'));
    if (!id) return;
    $('new-category').close();
    onAdded(id);
  };
  $('new-category').showModal();
}

let changing = null;  // the category being renamed or deleted, {way, id, deleting}

function drawCategories() {
  $('categories-lists').replaceChildren(...Object.keys(SIDES).map(way => {
    const side = make('div'), list = make('ul'), form = make('form'), input = make('input', undefined,
      { placeholder: 'New category', 'aria-label': `New category for ${SIDES[way].toLowerCase()}`, maxlength: 24 });
    list.append(...data.categories[way].map(category => categoryRow(way, category)));
    form.append(input, make('button', 'Add'));
    form.onsubmit = async event => {
      event.preventDefault();
      if (!await addCategory(way, input.value, $('categories-problem'))) return;
      redrawCategories(null);
      $('categories-lists').querySelectorAll('form.adding input')[way === 'in' ? 0 : 1].focus();
    };
    form.className = 'adding';
    side.append(make('h3', SIDES[way]), list, form);
    return side;
  }));
}

function redrawCategories(next) {
  changing = next;
  $('categories-problem').textContent = '';
  drawCategories();
}

async function changeCategory(call) {
  const result = await call;
  if (result.error) { $('categories-problem').textContent = result.error; return; }
  show(result);
  redrawCategories(null);
}

function categoryRow(way, { id, name, count }) {
  const row = make('li'), swatch = make('i', '', { style: `background:${colourOf(id)}` });
  const button = (text, onclick) => Object.assign(make('button', text, { type: 'button' }), { onclick });
  const here = changing && changing.way === way && changing.id === id;
  if (here && changing.deleting) {
    row.append(swatch, make('span', `Delete ${name}?${count ? ` ${plural(count, 'transaction')} will be sorted again.` : ''}`),
      button('Delete', () => {
        if (picked && picked.way === way && picked.category === id) picked = null;
        changeCategory(pywebview.api.delete_category(way, id));
      }), button('Keep', () => redrawCategories(null)));
  } else if (here) {
    const form = make('form'), input = make('input', undefined, { 'aria-label': `New name for ${name}`, maxlength: 24 });
    input.value = name;
    form.append(swatch, input, make('button', 'Save'), button('Cancel', () => redrawCategories(null)));
    form.onsubmit = event => { event.preventDefault(); changeCategory(pywebview.api.rename_category(way, id, input.value)); };
    row.append(form);
    setTimeout(() => input.select());
  } else {
    const about = make('span', name);
    if (count) about.append(make('small', plural(count, 'transaction')));
    row.append(swatch, about, button('Rename', () => redrawCategories({ way, id })));
    if (id.startsWith('added-')) row.append(button('Delete', () => redrawCategories({ way, id, deleting: true })));
  }
  return row;
}

$('edit-categories').onclick = () => { redrawCategories(null); drawAISettings(); $('categories').showModal(); };
$('categories-done').onclick = () => $('categories').close();
$('new-cancel').onclick = () => $('new-category').close();

// AI suggestions. Python asks Ollama on another thread, and the page checks how it's going every so often
let watching = false;
let aiResult = null;  // what the AI last did, {text, guessed, problem}, shown next to its button

async function watchAI() {
  if (watching) return;
  watching = true;
  try {
    for (;;) {
      const progress = await pywebview.api.ai_progress();
      if (progress.error) {
        aiResult = { text: progress.error, problem: true };
        say(progress.error, true);
        break;
      }
      if (progress.ai_message) {
        if (show(progress)) {
          const guessed = data.transactions.some(t => t.source === 'ai');
          aiResult = { text: progress.ai_message + (guessed ? ' They\'re marked "AI guess" in the list.' : '')
            + (progress.looked_up ? ' Shop details © OpenStreetMap contributors.' : ''), guessed };
          say(progress.ai_message);
        }
        break;
      }
      if (!progress.running) break;
      // It hears back after each group of payees, so there's nothing to count until the first one
      $('ai-progress').textContent = progress.stopping ? 'Stopping…'
        : progress.stage === 'lookup' ? `Looking up shops online… ${progress.done} of ${progress.total}`
        : progress.done ? `Asking the AI… ${progress.done} of ${plural(progress.total, 'payee')}`
          : `Asking the AI about ${plural(progress.total, 'payee')}…`;
      await new Promise(resolve => setTimeout(resolve, 700));
    }
  } finally {
    watching = false;
  }
  if (!data.loaded) return;
  // Redraw, as the button and Stop depend on whether it's still running
  data.ai.running = false;
  drawQuestions();
}

$('suggest').onclick = async () => {
  aiResult = null;
  $('ai-progress').classList.remove('problem');
  $('ai-progress').textContent = 'Starting…';
  show(await pywebview.api.suggest());
};
// Lists the AI's guesses on the right (or below, in a small window) so they can be checked
$('ai-show').onclick = () => {
  picked = null;
  markPicked();
  $('search').value = 'AI guess';
  $('search').oninput();
  $('list').scrollIntoView({ block: 'start', behavior: 'smooth' });
};
$('ai-undo').onclick = undo;
$('ai-stop').onclick = async () => {
  await pywebview.api.stop_suggesting();
  $('ai-progress').textContent = 'Stopping…';
};

async function drawAISettings() {
  $('ai-state').textContent = 'Looking for Ollama…';
  $('ai-choices').hidden = true;
  const setup = await pywebview.api.ai_setup();
  if (setup.error) { $('ai-state').textContent = setup.error; return; }
  if (!setup.running) {
    $('ai-state').textContent = "Ollama isn't running on this computer. To use this, install Ollama from ollama.com, "
      + 'download a model (for example, type "ollama pull llama3.2:3b" in a terminal), then open Categories again.';
    return;
  }
  if (!setup.models.length) {
    $('ai-state').textContent = 'Ollama is running but has no models yet. Download one (for example, type '
      + '"ollama pull llama3.2:3b" in a terminal), then open Categories again.';
    return;
  }
  $('ai-choices').hidden = false;
  $('ai-on').checked = setup.on;
  $('ai-model').replaceChildren(...setup.models.map(name => make('option', name, { value: name })));
  $('ai-model').value = setup.models.includes(setup.model) ? setup.model : setup.models[0];
  $('ai-model').disabled = $('lookup-on').disabled = !setup.on;
  $('lookup-on').checked = setup.lookup_on;
  drawLookups(setup.lookups_saved);
  $('ai-state').textContent = setup.on ? 'Use "Suggest with AI" above the payees that need a category.' : '';
}

function drawLookups(saved) {
  $('lookup-credit').hidden = !$('lookup-on').checked && !saved;
  $('lookup-saved').hidden = !saved;
  $('lookup-count').textContent = `${plural(saved, 'shop')} looked up and saved on this computer.`;
}

// Turning the lookup on needs the user's say-so first, as it sends shop names over the internet
$('lookup-on').onchange = async () => {
  if ($('lookup-on').checked) {
    $('lookup-on').checked = false;
    $('lookup-consent').showModal();
    return;
  }
  await setLookup(false);
};
$('consent-yes').onclick = async () => {
  $('lookup-consent').close();
  await setLookup(true);
};
$('consent-no').onclick = () => $('lookup-consent').close();

async function setLookup(on) {
  const result = await pywebview.api.set_lookup(on);
  if (result.error) { $('ai-state').textContent = result.error; return; }
  show(result);
  $('lookup-on').checked = on;
  drawLookups((await pywebview.api.ai_setup()).lookups_saved ?? 0);
}

$('forget-lookups').onclick = async () => {
  const result = await pywebview.api.forget_lookups();
  if (result.error) { $('ai-state').textContent = result.error; return; }
  drawLookups(0);
  $('ai-state').textContent = 'Forgot the saved lookups.';
};

$('ai-on').onchange = $('ai-model').onchange = async () => {
  const result = await pywebview.api.set_ai($('ai-on').checked, $('ai-model').value);
  if (result.error) { $('ai-state').textContent = result.error; return; }
  show(result);
  $('ai-model').disabled = $('lookup-on').disabled = !$('ai-on').checked;
  $('ai-state').textContent = $('ai-on').checked ? 'Use "Suggest with AI" above the payees that need a category.' : '';
};

async function undo() {
  if (!data.undo) return;
  const done = data.undo;
  if (show(await pywebview.api.undo())) say(`Undid ${done}.`);
}
$('undo').onclick = undo;
// Ctrl+Z, except while typing, where it undoes the typing
addEventListener('keydown', event => {
  const typing = event.target instanceof Element && event.target.closest('input, textarea, select');
  if (event.ctrlKey && event.key.toLowerCase() === 'z' && !typing && !$('categories').open) {
    event.preventDefault();
    undo();
  }
});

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
$('more-payees').onclick = () => { allPayees = !allPayees; drawRows(); };
$('more-rows').onclick = () => { shownRows += PAGE; drawRows(); };
$('forget').onclick = () => { $('forget').hidden = true; $('forget-yes').hidden = $('forget-no').hidden = false; };
$('forget-no').onclick = () => { $('forget').hidden = false; $('forget-yes').hidden = $('forget-no').hidden = true; };
$('forget-yes').onclick = async () => {
  if (show(await pywebview.api.forget_answers())) say('Saved answers forgotten.');
};

addEventListener('pywebviewready', async () => show(await pywebview.api.start()));
