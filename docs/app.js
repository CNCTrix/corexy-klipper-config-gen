import { loadPyodide } from 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.mjs';

const $ = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]));

let data = {};
let rawData = {};
let code = {};
let knowledge = [];
let fieldGuide = '';
let pyodide = null;
let step = 0;

const helpMap = {
  printer: 'printer_family', revision: 'revision', bed: 'bed_size', custom_bed: 'bed_size',
  build_x: 'build_area', build_y: 'build_area', build_z: 'build_area',
  board: 'mainboard', variant: 'board_variant', firmware: 'firmware',
  toolhead: 'toolhead_board', toolhead_variant: 'toolhead_variant', connection: 'connection',
  design: 'toolhead_design', extruder: 'extruder', hotend: 'hotend', motor: 'motor',
  fans: 'fans', rgb: 'rgb', probe: 'probe', probe_pin: 'probe_pins',
  probe_control_pin: 'probe_pins', probe_x_offset: 'probe_pins', probe_y_offset: 'probe_pins',
  xy_homing: 'xy_homing', xy_diag_x: 'xy_homing', xy_diag_y: 'xy_homing',
  z_homing: 'z_homing', starters: 'starters', output_name: 'output_name',
};

function helpLink(id) {
  const entry = knowledge.find((item) => item.id === helpMap[id]);
  if (!entry) return '';
  return ` <a class="help" href="${entry.link}" target="_blank" rel="noopener" title="Open explanation in a new tab">?</a>`;
}

const state = {
  printer: '', revision: '', bed: '300',
  build_x: '', build_y: '', build_z: '',
  board: '', variant: '', firmware: '',
  toolhead: 'none', toolhead_variant: '', connection: 'auto',
  design: 'none', extruder: 'default', hotend: 'default',
  motor: 'default', fans: 'default', rgb: 'default',
  probe: 'inductive', probe_pin: '', probe_control_pin: '',
  probe_x_offset: '', probe_y_offset: '',
  xy_homing: 'endstop', z_homing: 'probe',
  xy_diag_x: '', xy_diag_y: '',
  starters: 'yes', output_name: 'configuration', advanced: false,
};

function activeSteps() {
  return state.advanced ? steps : [steps[0], steps[1], steps[4], steps[5]];
}

const steps = [
  { title: 'Machine and size', render: renderMachine },
  { title: 'Mainboard', render: renderBoard },
  { title: 'Toolhead electronics', render: renderToolheadBoard },
  { title: 'Toolhead hardware', render: renderDesign },
  { title: 'Probe and homing', render: renderProbe },
  { title: 'Review and download', render: renderReview },
];

async function fetchText(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Could not load ${path} (${response.status})`);
  return response.text();
}

async function boot() {
  try {
    const names = {
      printers: './data/printers.json',
      boards: './data/boards.json',
      toolheads: './data/toolheads.json',
      designs: './data/toolhead_designs.json',
      components: './data/toolhead_components.json',
      probes: './data/probes.json',
    };
    const entries = await Promise.all(Object.entries(names).map(async ([key, path]) => [
      key, JSON.parse(await fetchText(path)),
    ]));
    rawData = Object.fromEntries(entries);
    data = {
      printers: rawData.printers.printers,
      boards: rawData.boards.boards,
      toolheads: rawData.toolheads.toolheads,
      designs: rawData.designs.designs,
      components: rawData.components,
      probes: rawData.probes.probes,
    };
    knowledge = await (await fetch('./chat-knowledge.json')).json();
    fieldGuide = await fetchText('./FIELD_GUIDE.md');

    const sources = [
      './generate.py',
      './corexycfg/__init__.py',
      './corexycfg/model.py',
      './corexycfg/render.py',
      './corexycfg/validate.py',
    ];
    const loaded = await Promise.all(sources.map(fetchText));
    code = Object.fromEntries(sources.map((path, i) => [path.split('/').pop(), loaded[i]]));

    state.printer = data.printers[0].id;
    state.revision = data.printers[0].revisions[0].id;
    state.board = data.boards[0].id;
    state.probe = data.probes[0].id;

    $('loading').hidden = true;
    $('assistant').hidden = false;
    $('wizard').hidden = false;
    initChat();
    renderStep();
  } catch (error) {
    $('loading').hidden = true;
    showError(error);
  }
}

function field(id, label, control, hint) {
  return `<div><label for="${id}">${escapeHtml(label)}${helpLink(id)}</label>${control}` +
    (hint ? `<p class="hint">${escapeHtml(hint)}</p>` : '') + '</div>';
}

function select(id, label, options, value, hint) {
  const html = options.map(([v, text]) =>
    `<option value="${escapeHtml(v)}"${v === value ? ' selected' : ''}>${escapeHtml(text)}</option>`
  ).join('');
  return field(id, label, `<select id="${id}">${html}</select>`, hint);
}

function text(id, label, value, hint, type = 'text') {
  return field(id, label,
    `<input id="${id}" type="${type}" value="${escapeHtml(value)}">`, hint);
}

function bind(id, key, after) {
  const element = $(id);
  if (!element) return;
  element.addEventListener('change', () => {
    state[key] = element.value;
    if (after) after();
    renderStep();
  });
}

function revisionsFor(printerId) {
  const printer = data.printers.find((p) => p.id === printerId) || data.printers[0];
  return printer.revisions.map((r) => [r.id, r.label]);
}

function renderMachine() {
  const bedOptions = [['250', '250 mm'], ['300', '300 mm'], ['350', '350 mm']];
  const customBed = ['250', '300', '350'].includes(state.bed) ? '' : state.bed;
  const familyOptions = data.printers.map((p) => [p.id,
    p.id === 'flying_gantry'
      ? 'Flying gantry — bed stays still'
      : 'Moving bed — bed moves up and down']);
  const advanced = `
    ${select('revision', 'Frame revision', revisionsFor(state.printer), state.revision)}
    ${text('custom_bed', 'Custom bed size (mm)', customBed, 'Blank = use the selected preset.')}
    ${text('build_x', 'Build area X (mm)', state.build_x, 'Blank = bed size.')}
    ${text('build_y', 'Build area Y (mm)', state.build_y, 'Blank = bed size.')}
    ${text('build_z', 'Build area Z (mm)', state.build_z, 'Blank = family default.')}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>1. Your printer</h2>
      ${select('printer', 'Which kind of printer?', familyOptions, state.printer)}
      ${select('bed', 'Bed size', bedOptions.concat(customBed ? [[customBed, `${customBed} mm (custom)`]] : []), state.bed)}
      ${state.advanced ? advanced : '<p class="hint">Need a custom size, revision or travel limits? Turn on Advanced mode above.</p>'}
    </div>`;
  bind('printer', 'printer', () => { state.revision = revisionsFor(state.printer)[0][0]; });
  bind('bed', 'bed');
  bind('revision', 'revision');
  bind('custom_bed', 'bed', () => { if ($('custom_bed').value) state.bed = $('custom_bed').value; });
  ['build_x', 'build_y', 'build_z'].forEach((key) => bind(key, key));
}

function renderBoard() {
  const board = data.boards.find((b) => b.id === state.board) || data.boards[0];
  const variants = board.variants.map((v) => [v.id, v.label]);
  const firmware = board.firmware_options.map((f) => [f.id, f.label]);
  const advanced = `
    ${select('variant', 'Board version', [['', 'Default (first)']].concat(variants), state.variant)}
    ${select('firmware', 'Firmware option', [['', 'Variant default']].concat(firmware), state.firmware)}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>2. Mainboard</h2>
      ${select('board', 'Which mainboard is in your printer?', data.boards.map((b) => [b.id, b.name]), state.board)}
      ${state.advanced ? advanced : '<p class="hint">Using the standard firmware for this board. Turn on Advanced mode for board versions and firmware choices.</p>'}
    </div>`;
  bind('board', 'board', () => { state.variant = ''; state.firmware = ''; });
  bind('variant', 'variant');
  bind('firmware', 'firmware');
}

function renderToolheadBoard() {
  const board = data.toolheads.find((t) => t.id === state.toolhead);
  const variants = board ? (board.variants || []).map((v) => [v.id, v.label]) : [];
  const connections = board ? board.connections : [];
  const advanced = `
    ${variants.length ? select('toolhead_variant', 'Driver version', [['', 'Default']].concat(variants), state.toolhead_variant) : ''}
    ${connections.length ? select('connection', 'Connection', [['auto', 'Auto']].concat(connections.map((c) => [c, c.toUpperCase()])), state.connection) : ''}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>3. Print head electronics</h2>
      ${select('toolhead', 'Does the print head have its own electronics board?',
        [['none', 'No — wired directly to the mainboard']].concat(data.toolheads.map((t) => [t.id, `${t.manufacturer} ${t.name}`])),
        state.toolhead)}
      ${state.advanced ? advanced : '<p class="hint">Most printers use direct wiring. Choose a board only if you have one.</p>'}
    </div>`;
  bind('toolhead', 'toolhead', () => { state.toolhead_variant = ''; state.connection = 'auto'; });
  bind('toolhead_variant', 'toolhead_variant');
  bind('connection', 'connection');
}

function renderDesign() {
  if (!state.advanced) {
    $('step').innerHTML = `<div class="card"><h2>4. Toolhead parts</h2>
      <p>Using standard toolhead settings. Turn on Advanced mode to choose the toolhead design,
      extruder, hotend, motor, fans and LEDs.</p></div>`;
    return;
  }
  const options = (key) => (data.components[key] || []).map((c) => [c.id, c.name]);
  $('step').innerHTML = `
    <div class="card">
      <h2>4. Toolhead parts</h2>
      ${select('design', 'Toolhead design',
        [['none', 'Not specified']].concat(data.designs.map((d) => [d.id, `${d.name} — ${d.designer}`])),
        state.design)}
      ${select('extruder', 'Extruder', [['default', 'Default for design']].concat(options('extruders')), state.extruder)}
      ${select('hotend', 'Hotend', [['default', 'Default for design']].concat(options('hotends')), state.hotend)}
      ${select('motor', 'Extruder motor', [['default', 'Default (1.8°)']].concat(options('motors')), state.motor)}
      ${select('fans', 'Part cooling', [['default', 'Default for design']].concat(options('fans')), state.fans)}
      ${select('rgb', 'LEDs', [['default', 'Default for design']].concat(options('rgb')), state.rgb)}
    </div>`;
  ['design', 'extruder', 'hotend', 'motor', 'fans', 'rgb'].forEach((key) => bind(key, key));
}

function renderProbe() {
  const friendly = {
    inductive: 'Inductive / proximity switch (most common)',
    klicky: 'Klicky mechanical probe',
    tap: 'TAP nozzle-contact probe',
    bltouch: 'BLTouch / CR Touch',
    beacon: 'Beacon eddy-current probe',
    cartographer: 'Cartographer eddy-current probe',
    sensorless: 'No probe — use motor stall homing',
  };
  const advanced = `
    ${text('probe_pin', 'Override probe pin', state.probe_pin)}
    ${text('probe_control_pin', 'Override BLTouch control pin', state.probe_control_pin)}
    ${text('probe_x_offset', 'Probe X offset (mm)', state.probe_x_offset)}
    ${text('probe_y_offset', 'Probe Y offset (mm)', state.probe_y_offset)}
    ${select('xy_homing', 'X/Y homing', [['endstop', 'Physical endstops'], ['sensorless', 'Stall homing']], state.xy_homing)}
    ${text('xy_diag_x', 'X DIAG pin', state.xy_diag_x)}
    ${text('xy_diag_y', 'Y DIAG pin', state.xy_diag_y)}
    ${select('z_homing', 'Z homing', [['probe', 'Use the selected probe'], ['endstop', 'Physical Z endstop']], state.z_homing)}
    ${select('starters', 'Starter macros', [['yes', 'Include'], ['no', 'Omit']], state.starters)}
    ${text('output_name', 'Bundle name', state.output_name)}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>5. Probe</h2>
      ${select('probe', 'Which probe do you have?',
        data.probes.map((p) => [p.id, friendly[p.id] || p.name]), state.probe)}
      ${state.advanced ? advanced : '<p class="hint">Standard homing is used. Turn on Advanced mode for pins, offsets and homing methods.</p>'}
    </div>`;
  ['probe', 'probe_pin', 'probe_control_pin', 'probe_x_offset', 'probe_y_offset',
    'xy_homing', 'xy_diag_x', 'xy_diag_y', 'z_homing', 'starters', 'output_name']
    .forEach((key) => bind(key, key));
}

function renderReview() {
  const rows = Object.entries({
    'Printer': state.printer,
    'Revision': state.revision,
    'Bed': state.bed,
    'Build area': [state.build_x, state.build_y, state.build_z].filter(Boolean).join(' x ') || 'presets',
    'Mainboard': [state.board, state.variant, state.firmware].filter(Boolean).join(' / '),
    'Toolhead board': state.toolhead,
    'Connection': state.toolhead === 'none' ? 'n/a' : state.connection,
    'Toolhead design': state.design,
    'Probe': state.probe,
    'XY homing': state.xy_homing,
    'Z homing': state.z_homing,
  }).map(([key, value]) => `<div><strong>${escapeHtml(key)}:</strong> ${escapeHtml(value || '—')}</div>`).join('');
  $('step').innerHTML = `<div class="card"><h2>Review and download</h2><div class="review">${rows}</div>
    <p class="hint">Generation runs locally in this browser. You still need a computer to install
    the files, flash firmware and calibrate the printer.</p></div>`;
}

function renderStep() {
  const list = activeSteps();
  const current = list[step];
  current.render();
  $('progress').textContent = `${step + 1} / ${list.length} — ${current.title}`;
  $('back').disabled = step === 0;
  const last = step === list.length - 1;
  $('next').hidden = last;
  $('generate').hidden = !last;
}

function buildArgs() {
  const safeName = state.output_name.replace(/[^A-Za-z0-9_-]/g, '_') || 'configuration';
  const args = [
    '--printer', state.printer,
    '--revision', state.revision,
    '--bed', state.bed,
    '--board', state.board,
    '--out', `out/${safeName}`,
  ];
  const add = (flag, value) => { if (value !== '' && value !== null && value !== undefined) args.push(flag, String(value)); };
  add('--build-x', state.build_x);
  add('--build-y', state.build_y);
  add('--build-z', state.build_z);
  add('--variant', state.variant);
  add('--firmware', state.firmware);
  if (state.toolhead !== 'none') {
    args.push('--toolhead', state.toolhead);
    add('--toolhead-variant', state.toolhead_variant);
    if (state.connection !== 'auto') args.push('--connection', state.connection);
  }
  if (state.design !== 'none') args.push('--toolhead-design', state.design);
  ['extruder', 'hotend', 'motor', 'fans', 'rgb'].forEach((key) => {
    if (state[key] !== 'default') args.push(`--${key}`, state[key]);
  });
  args.push('--probe', state.probe);
  add('--probe-pin', state.probe_pin);
  add('--probe-control-pin', state.probe_control_pin);
  add('--probe-x-offset', state.probe_x_offset);
  add('--probe-y-offset', state.probe_y_offset);
  args.push('--xy-homing', state.xy_homing, '--z-homing', state.z_homing);
  add('--xy-diag-x', state.xy_diag_x);
  add('--xy-diag-y', state.xy_diag_y);
  if (state.starters === 'no') args.push('--no-starters');
  return { args, safeName };
}

async function generate() {
  const { args, safeName } = buildArgs();
  const button = $('generate');
  button.disabled = true;
  button.textContent = 'Generating… (first load may take a minute)';
  try {
    if (!pyodide) {
      pyodide = await loadPyodide({
        indexURL: 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/',
        stdout: (line) => console.log(line),
        stderr: (line) => console.error(line),
      });
      const encode = (text) => new TextEncoder().encode(text);
      pyodide.FS.mkdirTree('/generator/corexycfg');
      pyodide.FS.mkdirTree('/generator/data');
      pyodide.FS.mkdirTree('/work');
      pyodide.FS.writeFile('/generator/generate.py', encode(code['generate.py']));
      for (const name of ['__init__.py', 'model.py', 'render.py', 'validate.py']) {
        pyodide.FS.writeFile(`/generator/corexycfg/${name}`, encode(code[name]));
      }
      const dataFiles = {
        printers: 'printers', boards: 'boards', toolheads: 'toolheads',
        designs: 'toolhead_designs', components: 'toolhead_components', probes: 'probes',
      };
      for (const [name, value] of Object.entries(rawData)) {
        pyodide.FS.writeFile(
          `/generator/data/${dataFiles[name]}.json`, encode(JSON.stringify(value))
        );
      }
      pyodide.runPython(`
import sys, os
sys.path.insert(0, "/generator")
os.chdir("/work")
      `);
    }

    pyodide.globals.set('argv', args);
    await pyodide.runPythonAsync(`
import generate
rc = generate.main(list(argv))
    `);

    const folder = `/work/out/${safeName}`;
    const files = ['printer.cfg', 'FIRMWARE.md', 'VERIFY.md', 'manifest.json'];
    const manifest = JSON.parse(new TextDecoder().decode(
      pyodide.FS.readFile(`${folder}/manifest.json`)
    ));
    const summary = manifest.validation || {};
    $('result-summary').textContent =
      `${summary.errors?.length || 0} errors, ${summary.warnings?.length || 0} warnings. ` +
      'Fill the listed user-input values before powering the printer.';

    $('downloads').innerHTML = files.map((name) => {
      const bytes = pyodide.FS.readFile(`${folder}/${name}`);
      const blob = new Blob([bytes], { type: name.endsWith('.json') ? 'application/json' : 'text/plain' });
      const url = URL.createObjectURL(blob);
      return `<a href="${url}" download="${name}">Download ${name}</a>`;
    }).join('');

    $('wizard').hidden = true;
    $('result').hidden = false;
  } catch (error) {
    showError(error);
  } finally {
    button.disabled = false;
    button.textContent = 'Generate bundle';
  }
}

function showError(error) {
  $('error').hidden = false;
  $('error').textContent = `Something went wrong:\n${error.message || error}`;
}

function chatAnswer(question) {
  const tokens = question.toLowerCase().split(/[^a-z0-9_.]+/).filter((t) => t.length > 2);
  let best = null;
  let bestScore = 0;
  for (const entry of knowledge) {
    let score = 0;
    for (const token of tokens) {
      if (entry.keywords.some((key) => key.toLowerCase().includes(token) || token.includes(key.toLowerCase()))) {
        score += 2;
      } else if (entry.title.toLowerCase().includes(token)) {
        score += 1;
      }
    }
    if (score > bestScore) { bestScore = score; best = entry; }
  }
  if (!best || bestScore === 0) {
    return {
      text: 'I could not find a matching topic. Try one of the buttons above, or ask about printer family, bed size, mainboard, probe, sensorless homing, or what needs a PC.',
      link: null,
    };
  }
  return { text: best.answer, link: best.link };
}

function addMessage(text, who, link) {
  const log = $('chat-log');
  const div = document.createElement('div');
  div.className = `msg ${who}`;
  div.textContent = text;
  if (link) {
    const a = document.createElement('a');
    a.href = link;
    a.target = '_blank';
    a.rel = 'noopener';
    a.textContent = ' Open the field guide in a new tab';
    div.appendChild(a);
  }
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

function sendChat() {
  const input = $('chat-input');
  const question = input.value.trim();
  if (!question) return;
  addMessage(question, 'user');
  const answer = chatAnswer(question);
  addMessage(answer.text, 'bot', answer.link);
  input.value = '';
}

async function askAI() {
  const input = $('chat-input');
  const question = input.value.trim();
  if (!question) return;
  addMessage(question, 'user');
  const key = sessionStorage.getItem('openai_key') || '';
  if (!key) {
    addMessage('Add an OpenAI API key in the field below to enable real AI answers. Without it, use the Ask button for built-in explanations.', 'bot');
    return;
  }
  try {
    const response = await fetch('https://api.openai.com/v1/chat/completions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${key}` },
      body: JSON.stringify({
        model: 'gpt-4o-mini',
        messages: [
          { role: 'system', content: 'Answer questions about this Klipper configuration generator using only this field guide. Be concise.\n\n' + fieldGuide.slice(0, 12000) },
          { role: 'user', content: question },
        ],
      }),
    });
    if (!response.ok) throw new Error(`OpenAI returned ${response.status}`);
    const result = await response.json();
    addMessage(result.choices[0].message.content, 'bot');
  } catch (error) {
    addMessage(`AI request failed: ${error.message}`, 'bot');
  }
}

function initChat() {
  $('chat-topics').innerHTML = knowledge.slice(0, 8).map((entry) =>
    `<button type="button" data-topic="${escapeHtml(entry.title)}">${escapeHtml(entry.title)}</button>`
  ).join('');
  $('chat-topics').querySelectorAll('button').forEach((button) => {
    button.addEventListener('click', () => {
      $('chat-input').value = button.dataset.topic;
      sendChat();
    });
  });
  $('chat-send').addEventListener('click', sendChat);
  $('chat-ai').addEventListener('click', askAI);
  const keyInput = $('chat-key');
  keyInput.value = sessionStorage.getItem('openai_key') || '';
  keyInput.addEventListener('change', () => {
    sessionStorage.setItem('openai_key', keyInput.value.trim());
  });
  $('chat-input').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') sendChat();
  });
}

$('advanced-mode').addEventListener('change', (event) => {
  state.advanced = event.target.checked;
  step = 0;
  renderStep();
});
$('back').addEventListener('click', () => {
  if (step > 0) { step -= 1; renderStep(); }
});
$('next').addEventListener('click', () => {
  if (step < activeSteps().length - 1) { step += 1; renderStep(); }
});
$('generate').addEventListener('click', generate);

boot();
