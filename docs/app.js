import { loadPyodide } from 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.mjs';

const $ = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]));

let data = {};
let rawData = {};
let code = {};
let knowledge = [];
let pyodide = null;
let pyStderr = [];
let step = 0;

const DEFAULT_MOTION_MOTOR = 'nema17_1_5';

const helpMap = {
  printer: 'printer_family', bed: 'bed_size', custom_bed_size: 'bed_size',
  build_x: 'build_area', build_y: 'build_area', build_z: 'build_area',
  board: 'mainboard', variant: 'board_variant', firmware: 'firmware',
  toolhead: 'toolhead_board', toolhead_variant: 'toolhead_variant', connection: 'connection',
  can_adapter: 'can_adapter',
  design: 'toolhead_design', extruder: 'extruder', hotend: 'hotend', motor: 'motor',
  motor_x: 'motion_motors', motor_y: 'motion_motors', motor_z: 'motion_motors',
  rated_x: 'motion_motors', rated_y: 'motion_motors', rated_z: 'motion_motors',
  fans: 'fans', hotend_fan: 'hotend_fan', rgb: 'rgb', probe: 'probe', probe_pin: 'probe_pins',
  probe_control_pin: 'probe_pins', probe_x_offset: 'probe_pins', probe_y_offset: 'probe_pins',
  xy_homing: 'xy_homing', xy_diag_x: 'xy_homing', xy_diag_y: 'xy_homing',
  z_homing: 'z_homing',
  z_endstop_position: 'z_endstop_position', z_endstop_x: 'z_endstop_position',
  z_endstop_y: 'z_endstop_position',
  bed_power: 'bed_power', bed_watts: 'bed_watts', hotend_watts: 'hotend_watts',
  psu_voltage: 'psu_voltage', mains: 'mains', enclosed: 'enclosed',
  chamber_temp: 'enclosed',
  bed_thermistor: 'bed_thermistor', xy_pulley: 'xy_pulley', filament: 'filament',
  z_rotation_distance: 'z_rotation_distance', z_gear_ratio: 'z_gear_ratio',
  frame_outer_x: 'frame_fit', frame_outer_y: 'frame_fit',
  frame_outer_z: 'frame_fit',
  frame_inner_x: 'frame_fit', frame_inner_y: 'frame_fit',
  frame_inner_z: 'frame_fit',
  frame_rail_x: 'frame_fit', frame_rail_y: 'frame_fit',
  frame_gantry_x: 'frame_fit', frame_gantry_y: 'frame_fit',
  frame_toolhead_width: 'frame_fit', frame_toolhead_depth: 'frame_fit',
  frame_toolhead_clearances: 'frame_fit', frame_chamber_items: 'frame_fit',
  frame_joint: 'frame_fit', frame_corner_cube: 'frame_fit',
  frame_profile: 'frame_fit', frame_source: 'frame_fit',
  frame_extrusion_width: 'frame_fit', frame_margin: 'frame_fit',
  max_velocity: 'max_velocity', max_accel: 'max_accel',
  max_z_velocity: 'max_z_velocity', max_z_accel: 'max_z_accel',
  square_corner_velocity: 'square_corner_velocity',
  starters: 'starters', bed_soak: 'bed_soak', output_name: 'output_name',
};

const numericFields = {
  custom_bed_size: { label: 'Bed size', positive: true, required: true },
  build_x: { label: 'Build width X', positive: true },
  build_y: { label: 'Build depth Y', positive: true },
  build_z: { label: 'Build height Z', positive: true },
  frame_outer_x: { label: 'Frame outer X', positive: true },
  frame_outer_y: { label: 'Frame outer Y', positive: true },
  frame_outer_z: { label: 'Frame outer Z', positive: true },
  frame_inner_x: { label: 'Frame inner X', positive: true },
  frame_inner_y: { label: 'Frame inner Y', positive: true },
  frame_inner_z: { label: 'Frame inner Z', positive: true },
  frame_rail_x: { label: 'Rail travel X', positive: true },
  frame_rail_y: { label: 'Rail travel Y', positive: true },
  frame_gantry_x: { label: 'X gantry length', positive: true },
  frame_gantry_y: { label: 'Y gantry length', positive: true },
  frame_toolhead_width: { label: 'Toolhead width', positive: true },
  frame_toolhead_depth: { label: 'Toolhead depth', positive: true },
  frame_extrusion_width: { label: 'Extrusion width', positive: true },
  frame_corner_cube: { label: 'Corner cube size', positive: true },
  frame_margin: { label: 'Frame margin', nonnegative: true },
  probe_x_offset: { label: 'Probe X offset' },
  probe_y_offset: { label: 'Probe Y offset' },
  z_endstop_x: { label: 'Z switch X' },
  z_endstop_y: { label: 'Z switch Y' },
  bed_soak: { label: 'Bed heat soak' },
  bed_watts: { label: 'Bed heater rating', positive: true },
  hotend_watts: { label: 'Hotend heater rating', positive: true },
  rated_x: { label: 'X motor rated current', positive: true },
  rated_y: { label: 'Y motor rated current', positive: true },
  rated_z: { label: 'Z motor rated current', positive: true },
  z_rotation_distance: { label: 'Z rotation distance', positive: true },
  max_velocity: { label: 'Max velocity', positive: true },
  max_accel: { label: 'Max acceleration', positive: true },
  max_z_velocity: { label: 'Max Z velocity', positive: true },
  max_z_accel: { label: 'Max Z acceleration', positive: true },
  square_corner_velocity: { label: 'Square corner velocity', nonnegative: true },
  chamber_temp: { label: 'Chamber temperature', min: -20, max: 100 },
};

const PAIR_RE = /^\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*(?:;\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*)*$/;
const pairFields = {
  gantry_corners: { label: 'Gantry corners', count: () => 2 },
  z_positions: { label: 'Z positions', count: () => Number(printerChoice(state.printer).z) },
  level_points: { label: 'Leveling points', count: () => printerProfile().leveling === 'quad_gantry_level' ? 4 : Number(printerChoice(state.printer).z) },
};
const textFields = {
  z_gear_ratio: {
    label: 'Z gear ratio',
    pattern: /^(?:\d+(?:\.\d+)?:\d+(?:\.\d+)?|none)$/i,
    message: 'Use a ratio like 80:16, or none.',
  },
};

const lineFields = {
  frame_toolhead_clearances: {
    label: 'Toolhead clearances',
    pattern: /^[^,\n]+,\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?(?:\s*,\s*\d+(?:\.\d+)?)?$/,
    message: 'Use one line per toolhead: name,left,right,front,back[,height] in mm.',
  },
  frame_chamber_items: {
    label: 'Chamber equipment',
    pattern: /^[^,\n]+,\s*(?:left|right|front|rear|back|floor|ceiling|top|bottom|external|outside)\s*,\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?(?:\s*,\s*\d+)?$/i,
    message: 'Use one line per item: name,wall,width,depth,height[,quantity] in mm; wall is left, right, front, rear, floor, ceiling or external.',
  },
};

const errorFields = [
  { pattern: /chamber temperature/i, field: 'chamber_temp', step: 0 },
  { pattern: /bed size/i, field: 'custom_bed_size', step: 0 },
  { pattern: /build x/i, field: 'build_x', step: 0 },
  { pattern: /build y/i, field: 'build_y', step: 0 },
  { pattern: /build z/i, field: 'build_z', step: 0 },
  { pattern: /frame outer x/i, field: 'frame_outer_x', step: 0 },
  { pattern: /frame outer y/i, field: 'frame_outer_y', step: 0 },
  { pattern: /frame outer z/i, field: 'frame_outer_z', step: 0 },
  { pattern: /frame inner x/i, field: 'frame_inner_x', step: 0 },
  { pattern: /frame inner y/i, field: 'frame_inner_y', step: 0 },
  { pattern: /frame inner z/i, field: 'frame_inner_z', step: 0 },
  { pattern: /rail travel x/i, field: 'frame_rail_x', step: 0 },
  { pattern: /rail travel y/i, field: 'frame_rail_y', step: 0 },
  { pattern: /x gantry/i, field: 'frame_gantry_x', step: 0 },
  { pattern: /y gantry/i, field: 'frame_gantry_y', step: 0 },
  { pattern: /toolhead width/i, field: 'frame_toolhead_width', step: 0 },
  { pattern: /toolhead depth/i, field: 'frame_toolhead_depth', step: 0 },
  { pattern: /toolhead clearance/i, field: 'frame_toolhead_clearances', step: 0 },
  { pattern: /chamber item/i, field: 'frame_chamber_items', step: 0 },
  { pattern: /frame joint/i, field: 'frame_joint', step: 0 },
  { pattern: /corner cube/i, field: 'frame_corner_cube', step: 0 },
  { pattern: /extrusion width/i, field: 'frame_extrusion_width', step: 0 },
  { pattern: /frame margin/i, field: 'frame_margin', step: 0 },
  { pattern: /probe x offset/i, field: 'probe_x_offset', step: 4 },
  { pattern: /probe y offset/i, field: 'probe_y_offset', step: 4 },
  { pattern: /--z-rotation-distance|z rotation distance/i, field: 'z_rotation_distance', step: 0 },
  { pattern: /--z-gear-ratio|z gear ratio/i, field: 'z_gear_ratio', step: 0 },
  { pattern: /--max-velocity|max velocity/i, field: 'max_velocity', step: 0 },
  { pattern: /--max-accel|max acceleration/i, field: 'max_accel', step: 0 },
  { pattern: /--max-z-velocity|max z velocity/i, field: 'max_z_velocity', step: 0 },
  { pattern: /--max-z-accel|max z acceleration/i, field: 'max_z_accel', step: 0 },
  { pattern: /--square-corner-velocity|square corner velocity/i, field: 'square_corner_velocity', step: 0 },
  { pattern: /--gantry-corners|gantry corners/i, field: 'gantry_corners', step: 0 },
  { pattern: /--z-positions|z positions/i, field: 'z_positions', step: 0 },
  { pattern: /--level-points|level points/i, field: 'level_points', step: 0 },
];

const fieldErrors = {};
let busy = false;

function validateField(id, value) {
  const text = String(value === null || value === undefined ? '' : value).trim();
  if (
    (id === 'z_endstop_x' || id === 'z_endstop_y')
    && state.z_endstop_position === 'custom' && !text
  ) {
    return 'Enter both X and Y for a custom Z switch position.';
  }
  if (id.startsWith('rated_') && state[`motor_${id.slice(6)}`] === 'custom' && !text) {
    return 'Enter the rated current from the motor label.';
  }
  if (!text) return '';
  const pairRule = pairFields[id];
  if (pairRule) {
    if (!PAIR_RE.test(text)) return `${pairRule.label} must be X,Y pairs separated by ;.`;
    const expected = pairRule.count();
    if (Number.isFinite(expected) && expected > 0 && text.split(';').length !== expected) {
      return `${pairRule.label} needs ${expected} X,Y pairs.`;
    }
    return '';
  }
  const textRule = textFields[id];
  if (textRule) return textRule.pattern.test(text) ? '' : textRule.message;
  const lineRule = lineFields[id];
  if (lineRule) {
    const lines = text.split('\n').map((line) => line.trim()).filter(Boolean);
    const bad = lines.findIndex((line) => !lineRule.pattern.test(line));
    return bad === -1 ? '' : `${lineRule.label} line ${bad + 1}: ${lineRule.message}`;
  }
  const rule = numericFields[id];
  if (!rule) return '';
  if (rule.required && !text) return `${rule.label} is required.`;
  const number = Number(text);
  if (!Number.isFinite(number)) return `${rule.label} must be a number.`;
  if (rule.positive && number <= 0) return `${rule.label} must be greater than zero.`;
  if (rule.nonnegative && number < 0) return `${rule.label} cannot be negative.`;
  if (rule.min !== undefined && number < rule.min) {
    return `${rule.label} must be ${rule.min} or higher.`;
  }
  if (rule.max !== undefined && number > rule.max) {
    return `${rule.label} must be ${rule.max} or lower.`;
  }
  return '';
}

function showFieldError(id, message) {
  const box = $(`error-${id}`);
  const input = $(id);
  if (box) { box.textContent = message || ''; box.hidden = !message; }
  if (input) input.classList.toggle('invalid', Boolean(message));
}

function applyFieldError(id) {
  const input = $(id);
  if (!input) return;
  const message = validateField(id, input.value);
  if (message) fieldErrors[id] = message; else delete fieldErrors[id];
  showFieldError(id, message);
  updateControls();
}

function updateControls() {
  const invalid = Object.values(fieldErrors).some(Boolean);
  $('next').disabled = invalid;
  $('generate').disabled = invalid || busy || Boolean(awdRequirement());
}

function focusFieldForError(message) {
  const match = errorFields.find((entry) => entry.pattern.test(message));
  if (!match) return;
  const target = activeSteps().findIndex((item) => steps.indexOf(item) === match.step);
  if (target === -1) return;
  step = target;
  renderStep();
  if (!$(match.field)) return;
  fieldErrors[match.field] = message.split('\n')[0];
  showFieldError(match.field, fieldErrors[match.field]);
  updateControls();
  const input = $(match.field);
  if (input) input.focus();
}

function bindNumeric(id, key) {
  const element = $(id);
  if (!element) return;
  const apply = () => {
    state[key] = element.value;
    applyFieldError(id);
  };
  element.addEventListener('input', apply);
  element.addEventListener('change', apply);
}

function bindText(id, key) {
  const element = $(id);
  if (!element) return;
  const apply = () => {
    state[key] = element.value;
    applyFieldError(id);
  };
  element.addEventListener('input', apply);
  element.addEventListener('change', apply);
}

function helpButton(fieldId) {
  const topic = helpMap[fieldId];
  if (!topic) return '';
  return ` <button type="button" class="help" data-field="${fieldId}" data-topic="${topic}" title="Show a short explanation">?</button>`;
}

function bindHelpButtons() {
  document.querySelectorAll('.help').forEach((button) => {
    button.addEventListener('click', () => {
      const box = $(`help-${button.dataset.field}`);
      if (!box) return;
      if (!box.hidden) { box.hidden = true; return; }
      const entry = knowledge.find((item) => item.id === button.dataset.topic);
      if (!entry) return;
      box.innerHTML = `<strong>${escapeHtml(entry.title)}</strong>` +
        `<p>${escapeHtml(entry.answer)}</p>` +
        `<a href="${entry.link}" target="_blank" rel="noopener">More detail in the field guide</a>`;
      box.hidden = false;
    });
  });
}

function printerChoices() {
  return data.printers.flatMap((printer) =>
    (printer.xy_drives || [{ id: 'ab', label: 'AB motors' }])
      .flatMap((drive) => (printer.z_motor_options || [printer.z_motors]).map((z) => ({
        id: `${printer.id}:${drive.id}:${z}`,
        printer: printer.id,
        drive: drive.id,
        z,
        label: `${printer.short_label || (printer.leveling === 'quad_gantry_level' ? 'Flying gantry' : 'Fixed gantry, moving bed')}`
          + ` — ${drive.label || drive.id.toUpperCase()}`
          + `, ${z} Z motors`,
      }))));
}

function printerChoice(id) {
  const choices = printerChoices();
  return choices.find((choice) => choice.id === id)
    || choices.find((choice) => choice.printer === id)
    || choices[0];
}

function printerProfile() {
  const choice = printerChoice(state.printer);
  return data.printers.find((printer) => printer.id === choice.printer) || {};
}

const state = {
  printer: '', bed: '300', z_motors: '3',
  build_x: '', build_y: '', build_z: '',
  frame_outer_x: '', frame_outer_y: '', frame_inner_x: '', frame_inner_y: '',
  frame_outer_z: '', frame_inner_z: '',
  frame_rail_x: '', frame_rail_y: '', frame_gantry_x: '', frame_gantry_y: '',
  frame_toolhead_width: '', frame_toolhead_depth: '',
  frame_toolhead_clearances: '', frame_chamber_items: '',
  frame_joint: 'x_continuous', frame_corner_cube: '',
  frame_profile: '', frame_derive: false,
  frame_extrusion_width: '', frame_margin: '',
  z_rotation_distance: '', z_gear_ratio: '',
  max_velocity: '', max_accel: '', max_z_velocity: '', max_z_accel: '',
  square_corner_velocity: '',
  gantry_corners: '', z_positions: '', level_points: '',
  board: '', variant: '', firmware: '',
  toolhead: 'none', toolhead_variant: '', connection: 'auto', can_adapter: '',
  design: 'none', extruder: 'default', hotend: 'default',
  motor: 'default', fans: 'default', hotend_fan: 'default', rgb: 'default',
  motor_x: DEFAULT_MOTION_MOTOR, motor_y: DEFAULT_MOTION_MOTOR, motor_z: DEFAULT_MOTION_MOTOR,
  rated_x: '', rated_y: '', rated_z: '',
  probe: 'inductive', probe_pin: '', probe_control_pin: '',
  probe_x_offset: '', probe_y_offset: '',
  xy_homing: 'endstop', z_homing: 'probe',
  xy_diag_x: '', xy_diag_y: '',
  z_endstop_position: 'center', z_endstop_x: '', z_endstop_y: '',
  bed_power: 'dc', bed_watts: '', hotend_watts: '', psu_voltage: '24', mains: 'na_120_60',
  enclosed: 'no', chamber_temp: '60', xy_motor_mount: 'chamber',
  bed_thermistor: '', xy_pulley: '', filament: '1.75',
  starters: 'yes', output_name: 'configuration', bed_soak: '', advanced: false,
};

function defaultMotionMotorId() {
  return (data.motionMotors && data.motionMotors[0])
    ? data.motionMotors[0].id : DEFAULT_MOTION_MOTOR;
}

function currentBoard() {
  return data.boards.find((b) => b.id === state.board) || data.boards[0];
}

// The same labels docs/HARDWARE.md shows: a board runs AWD directly when its
// second X and Y roles have their own step pins, and needs a toolhead board
// when those roles reuse the extruder sockets.
function awdLabel(board) {
  const pins = (board && board.pins) || {};
  if (!pins.x1 || !pins.y1) return 'not supported';
  const step = (pins.e || {}).step_pin;
  return step && [pins.x1, pins.y1].some((role) => role.step_pin === step)
    ? 'toolhead board required'
    : 'direct';
}

function awdNeedsToolhead() {
  return printerChoice(state.printer).drive === 'awd'
    && awdLabel(currentBoard()) === 'toolhead board required';
}

function driveChoices() {
  const supported = awdLabel(currentBoard()) !== 'not supported';
  return printerChoices().filter((choice) => choice.drive !== 'awd' || supported);
}

function reconcileDrive() {
  const choice = printerChoice(state.printer);
  if (choice.drive === 'awd' && awdLabel(currentBoard()) === 'not supported') {
    state.printer = `${choice.printer}:ab:${choice.z}`;
  }
}

function awdRequirement() {
  const choice = printerChoice(state.printer);
  if (choice.drive !== 'awd') return '';
  const board = currentBoard();
  const label = awdLabel(board);
  if (label === 'not supported') {
    return `${board.name} has no second X and Y driver roles, so it cannot run AWD. Choose AB motors or a different mainboard.`;
  }
  if (label === 'toolhead board required' && state.toolhead === 'none') {
    return `AWD on the ${board.name} uses the extruder sockets for the second X and Y motors. Choose a toolhead board in step 3.`;
  }
  return '';
}

const STATE_KEY = 'corexycfg.selection';
const STATE_VERSION = 1;
const stateDefaults = { ...state };

function changedState() {
  const picks = {};
  for (const [key, value] of Object.entries(state)) {
    if (stateDefaults[key] !== value) picks[key] = value;
  }
  return picks;
}

function statePayload() {
  return JSON.stringify({ v: STATE_VERSION, s: changedState() });
}

function readPayload(raw) {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || parsed.v !== STATE_VERSION) return null;
    if (!parsed.s || typeof parsed.s !== 'object') return null;
    return parsed.s;
  } catch (error) {
    return null;
  }
}

function hashPayload() {
  const hash = window.location.hash;
  if (!hash.startsWith('#s=')) return null;
  try {
    return decodeURIComponent(hash.slice(3));
  } catch (error) {
    return null;
  }
}

function applyPayload(picks) {
  let applied = false;
  for (const [key, value] of Object.entries(picks || {})) {
    if (!(key in state) || typeof value !== typeof state[key]) continue;
    state[key] = value;
    applied = true;
  }
  return applied;
}

// A shared link wins over the last local selection, so opening someone else's
// URL shows their configuration rather than yours.
function restoreState() {
  const fromHash = readPayload(hashPayload());
  if (fromHash) return fromHash;
  try {
    return readPayload(localStorage.getItem(STATE_KEY));
  } catch (error) {
    return null;
  }
}

function storeState() {
  const payload = statePayload();
  try {
    localStorage.setItem(STATE_KEY, payload);
  } catch (error) {
    // Private browsing and storage policies can refuse writes; the URL still works.
  }
  const hash = `#s=${encodeURIComponent(payload)}`;
  if (window.location.hash !== hash) {
    window.history.replaceState(null, '', hash);
  }
}

function optionExists(options, id) {
  return options.some((item) => item.id === id);
}

// Stored ids can disappear when the data changes, so every restored value is
// checked against the loaded catalog and replaced with the default if unknown.
function sanitizeState() {
  const pick = (options, id, fallback) => (optionExists(options, id) ? id : fallback);
  state.printer = printerChoice(state.printer).id;
  if (state.bed !== '' && !/^\d+(\.\d+)?$/.test(state.bed)) state.bed = '300';
  state.board = pick(data.boards, state.board, data.boards[0].id);
  const board = data.boards.find((item) => item.id === state.board) || data.boards[0];
  if (!board.variants.some((item) => item.id === state.variant)) state.variant = '';
  if (!board.firmware_options.some((item) => item.id === state.firmware)) state.firmware = '';
  reconcileDrive();
  if (state.toolhead !== 'none' && !optionExists(data.toolheads, state.toolhead)) {
    state.toolhead = 'none';
  }
  const toolhead = data.toolheads.find((item) => item.id === state.toolhead);
  if (!toolhead) {
    state.toolhead_variant = '';
    state.connection = 'auto';
    state.can_adapter = '';
  } else {
    if (!(toolhead.variants || []).some((item) => item.id === state.toolhead_variant)) {
      state.toolhead_variant = '';
    }
    if (!['auto'].concat(toolhead.connections).includes(state.connection)) {
      state.connection = 'auto';
    }
  }
  if (state.can_adapter && !optionExists(data.canAdapters, state.can_adapter)) {
    state.can_adapter = '';
  }
  if (state.design !== 'none' && !optionExists(data.designs, state.design)) state.design = 'none';
  const components = {
    extruder: 'extruders', hotend: 'hotends', motor: 'motors',
    fans: 'fans', hotend_fan: 'hotend_fans', rgb: 'rgb',
  };
  for (const [key, kind] of Object.entries(components)) {
    if (state[key] !== 'default' && !optionExists(data.components[kind], state[key])) {
      state[key] = 'default';
    }
  }
  for (const axis of ['x', 'y', 'z']) {
    const pick = state[`motor_${axis}`];
    if (pick !== 'custom' && !(data.motionMotors || []).some((m) => m.id === pick)) {
      state[`motor_${axis}`] = defaultMotionMotorId();
    }
    if (state[`motor_${axis}`] !== 'custom') state[`rated_${axis}`] = '';
  }
  state.probe = pick(data.probes, state.probe, data.probes[0].id);
  if (!['endstop', 'sensorless'].includes(state.xy_homing)) state.xy_homing = 'endstop';
  if (!['probe', 'endstop'].includes(state.z_homing)) state.z_homing = 'probe';
  if (!['center', 'custom'].includes(state.z_endstop_position)) {
    state.z_endstop_position = state.z_endstop_x && state.z_endstop_y ? 'custom' : 'center';
  }
  // Older links stored only the switch coordinates; keeping both means custom.
  if (state.z_endstop_x && state.z_endstop_y) state.z_endstop_position = 'custom';
  if (state.z_endstop_position === 'center') {
    state.z_endstop_x = '';
    state.z_endstop_y = '';
  }
  if (!['ac', 'dc'].includes(state.bed_power)) state.bed_power = 'dc';
  if (!(data.mains || []).some((m) => m.id === state.mains)) {
    state.mains = ((data.mains || [])[0] || {}).id || 'na_120_60';
  }
  if (!['no', 'yes'].includes(state.enclosed)) state.enclosed = 'no';
  if (!/^-?\d+(\.\d+)?$/.test(state.chamber_temp)) state.chamber_temp = '60';
  if (!['chamber', 'outside'].includes(state.xy_motor_mount)) state.xy_motor_mount = 'chamber';
  if (state.enclosed !== 'yes') state.xy_motor_mount = 'chamber';
  if (!['1.75', '2.85'].includes(state.filament)) state.filament = '1.75';
  if (!['', '16', '20'].includes(state.xy_pulley)) state.xy_pulley = '';
  if (state.bed_thermistor
    && !(data.thermistors || []).some((t) => t.id === state.bed_thermistor)) {
    state.bed_thermistor = '';
  }
  if (!['24', '48'].includes(state.psu_voltage)) state.psu_voltage = '24';
  if (state.psu_voltage === '48'
    && !(hvDriversReady(variantDriver(board, state.variant))
      && variantSupply(board, state.variant).driver_hv)) {
    state.psu_voltage = '24';
  }
  if (!['yes', 'no'].includes(state.starters)) state.starters = 'yes';
  if (!state.output_name) state.output_name = 'configuration';
  if (!['x_continuous', 'y_continuous', 'corner_cube'].includes(state.frame_joint)) {
    state.frame_joint = 'x_continuous';
  }
  if (!['', '2020', '2040_upright', '2040_flat', '3030', '4040'].includes(state.frame_profile)) {
    state.frame_profile = '';
  }
  state.frame_derive = Boolean(state.frame_derive);
  for (const key of ['build_x', 'build_y', 'build_z',
    'frame_outer_x', 'frame_outer_y', 'frame_inner_x', 'frame_inner_y',
    'frame_outer_z', 'frame_inner_z',
    'frame_rail_x', 'frame_rail_y', 'frame_gantry_x', 'frame_gantry_y',
    'frame_toolhead_width', 'frame_toolhead_depth',
    'frame_toolhead_clearances', 'frame_chamber_items',
    'frame_corner_cube',
    'frame_extrusion_width', 'frame_margin', 'probe_pin', 'probe_control_pin',
    'probe_x_offset', 'probe_y_offset', 'xy_diag_x', 'xy_diag_y',
    'z_endstop_x', 'z_endstop_y', 'bed_soak', 'chamber_temp',
    'z_rotation_distance', 'z_gear_ratio', 'max_velocity', 'max_accel',
    'max_z_velocity', 'max_z_accel', 'square_corner_velocity',
    'rated_x', 'rated_y', 'rated_z', 'bed_watts', 'hotend_watts',
    'gantry_corners', 'z_positions', 'level_points']) {
    if (typeof state[key] !== 'string') state[key] = '';
  }
  state.advanced = Boolean(state.advanced);
}

function activeSteps() {
  if (state.advanced) return steps;
  return awdNeedsToolhead()
    ? [steps[0], steps[1], steps[2], steps[4], steps[5]]
    : [steps[0], steps[1], steps[4], steps[5]];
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
      motionMotors: './data/motion_motors.json',
      boards: './data/boards.json',
      toolheads: './data/toolheads.json',
      canAdapters: './data/can_adapters.json',
      designs: './data/toolhead_designs.json',
      components: './data/toolhead_components.json',
      probes: './data/probes.json',
      mains: './data/mains.json',
      thermistors: './data/thermistors.json',
    };
    const entries = await Promise.all(Object.entries(names).map(async ([key, path]) => [
      key, JSON.parse(await fetchText(path)),
    ]));
    rawData = Object.fromEntries(entries);
    data = {
      printers: rawData.printers.printers,
      motionMotors: rawData.motionMotors.motors,
      boards: rawData.boards.boards,
      toolheads: rawData.toolheads.toolheads,
      canAdapters: rawData.canAdapters.adapters,
      designs: rawData.designs.designs,
      components: rawData.components,
      probes: rawData.probes.probes,
      mains: rawData.mains.mains,
      thermistors: rawData.thermistors.thermistors,
    };
    knowledge = await (await fetch('./chat-knowledge.json')).json();

    const sources = [
      './generate.py',
      './corexycfg/__init__.py',
      './corexycfg/model.py',
      './corexycfg/geometry.py',
      './corexycfg/render.py',
      './corexycfg/validate.py',
    ];
    const loaded = await Promise.all(sources.map(fetchText));
    code = Object.fromEntries(sources.map((path, i) => [path.split('/').pop(), loaded[i]]));

    state.printer = data.printers[0].id;
    state.board = data.boards[0].id;
    state.probe = data.probes[0].id;

    applyPayload(restoreState());
    sanitizeState();
    $('advanced-mode').checked = state.advanced;

    $('loading').hidden = true;
    $('wizard').hidden = false;
    renderStep();
  } catch (error) {
    $('loading').hidden = true;
    showError(error);
  }
}

function field(id, label, control, hint) {
  return `<div class="field"><label for="${id}">${escapeHtml(label)}${helpButton(id)}</label>${control}` +
    (hint ? `<p class="hint">${escapeHtml(hint)}</p>` : '') +
    `<p class="field-error" id="error-${id}" hidden></p>` +
    `<div class="help-box" id="help-${id}" hidden></div></div>`;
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

function textarea(id, label, value, hint, rows = 3) {
  return field(id, label,
    `<textarea id="${id}" rows="${rows}">${escapeHtml(value)}</textarea>`, hint);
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

function renderMachine() {
  const isPreset = ['250', '300', '350'].includes(state.bed);
  if (isPreset) delete fieldErrors.custom_bed_size;
  const bedOptions = [['250', '250 mm'], ['300', '300 mm'], ['350', '350 mm'], ['custom', 'Custom size']];
  const board = currentBoard();
  const awdSupport = awdLabel(board);
  const awdHint = awdSupport === 'not supported'
    ? `AWD: not supported on the ${board.name}.`
    : `AWD on the ${board.name}: ${awdSupport}.`
      + (awdSupport === 'toolhead board required'
        ? ' This board uses the extruder sockets, so a toolhead board is required and the toolhead step is shown.'
        : '');
  const familyOptions = driveChoices().map((choice) => [choice.id, choice.label]);
  const profile = printerProfile();
  const profileDefaults = profile.defaults || {};
  const zCount = Number(printerChoice(state.printer).z);
  const probeCount = profile.leveling === 'quad_gantry_level' ? 4 : zCount;
  const bedHeaters = ((profile.sizes || {})[state.bed] || {}).bed_heaters || {};
  const typicalBedWatts = bedHeaters[`${state.bed_power}_watts`];
  const bedOutputAmps = (board.supply || {}).bed_output_amps || 10;
  const bedOutputWatts = Math.round(bedOutputAmps * 24);
  const bedOutputNote = (board.supply || {}).bed_output_amps
    ? `${bedOutputWatts} W (${bedOutputAmps} A at 24 V)`
    : `${bedOutputWatts} W (${bedOutputAmps} A at 24 V planning threshold)`;
  const power = `
    <h3>Bed and hotend power</h3>
    ${select('bed_power', 'Bed heater power', [
      ['dc', 'DC — 24 V, switched by the mainboard'],
      ['ac', 'AC mains — switched by an SSR'],
    ], state.bed_power, state.bed_power === 'ac'
      ? 'An AC bed draws mains wattage and the board only switches the SSR control. WIRING_AND_BOM.md sizes the SSR, fuse and mains wire; mains wiring needs a competent person.'
      : `A DC bed draws its wattage at 24 V; the board's BED output handles up to ${bedOutputNote}. A bed above that needs the external MOSFET listed in WIRING_AND_BOM.md.`)}
    ${select('mains', 'Mains supply', (data.mains || []).map((m) => [m.id, m.label]), state.mains,
      'Sizes the AC bed SSR, fuse and wire, and checks the PSU input. Pick the supply at your wall socket; the bed wattage is its rating at that voltage.')}
    ${text('bed_watts', 'Bed heater rating (W)', state.bed_watts,
      typicalBedWatts
        ? `Blank uses the typical ${typicalBedWatts} W for this bed size; check the heater label.`
        : 'Check the heater label; the power budget needs the real rating.')}
    ${text('hotend_watts', 'Hotend heater rating (W)', state.hotend_watts,
      'Blank assumes 100 W; check the cartridge label.')}
    ${select('bed_thermistor', 'Bed thermistor',
      [['', 'Leave the placeholder to fill in']].concat(
        (data.thermistors || []).map((t) => [t.id, t.label])),
      state.bed_thermistor,
      'The sensor type written to [heater_bed]; pick the sensor fitted to the bed plate, or leave it as the placeholder.')}
    ${select('filament', 'Filament diameter', [
      ['1.75', '1.75 mm'],
      ['2.85', '2.85 mm'],
    ], state.filament, 'Written to [extruder]; 1.75 mm covers almost every desktop printer.')}
    ${select('xy_pulley', 'XY pulley teeth', [
      ['', 'Printer profile (20T)'],
      ['16', '16T — 32 mm per motor turn'],
      ['20', '20T — 40 mm per motor turn'],
    ], state.xy_pulley, 'Only change this if the XY motors drive 16T pulleys; it changes rotation_distance.')}`;
  const motorOptions = (data.motionMotors || []).map((m) => [m.id, m.name])
    .concat([['custom', 'Custom — enter the rated current from the label']]);
  const motors = ['x', 'y', 'z'].map((axis) => select(
    `motor_${axis}`, `${axis.toUpperCase()} motor`, motorOptions, state[`motor_${axis}`],
    axis === 'z'
      ? 'Every Z motor uses the same model and rating.'
      : 'Both X or both Y motors of the selected drive.'
  )).join('') + ['x', 'y', 'z'].map((axis) => (state[`motor_${axis}`] === 'custom'
    ? text(`rated_${axis}`, `${axis.toUpperCase()} motor rated current (A)`,
      state[`rated_${axis}`],
      'Rated current per phase, from the motor label or its datasheet. Custom entries assume a 1.8° motor; pick a listed 0.9° motor for 400 steps.')
    : '')).join('');
  const motorEnvironment = state.enclosed === 'yes' ? state.xy_motor_mount : 'no';
  const chamber = `
    ${select('enclosed', 'Enclosure and X/Y motor location', [
      ['no', 'Open frame'],
      ['chamber', 'Enclosed — X/Y motors inside the chamber'],
      ['outside', 'Enclosed — X/Y motors outside (extended rails)'],
    ], motorEnvironment, 'Inside the chamber, the warning clears when both X/Y motors publish an ambient range covering the chamber temperature, or when chamber-rated Class H motors use the 60 °C allowance. Outside means extended rails or a belt path through the chamber wall; measure the air at each motor with the chamber hot. The supply is still sized at the 80 % load rule.')}
    ${state.enclosed === 'yes' ? text('chamber_temp', 'Chamber temperature (°C)', state.chamber_temp, 'Peak air temperature in the heated volume. The warning uses the published ambient ranges of the X/Y motors, or the 60 °C Class H allowance when an HT motor publishes none, unless the motors are mounted outside; 60 °C suits a heated chamber.') : ''}`;
  const advanced = `
    ${text('build_x', 'Build width X (mm)', state.build_x, 'Leave blank to use the bed size.')}
    ${text('build_y', 'Build depth Y (mm)', state.build_y, 'Leave blank to use the bed size.')}
    ${text('build_z', 'Build height Z (mm)', state.build_z, 'Leave blank for the standard height.')}
    <h3>Frame fit (optional)</h3>
    <p class="hint">Measure the frame and the toolhead if you want a fit check. The generator compares the clear opening, rail travel and gantry cut lengths with the space this bed and toolhead need, writes FRAME_FIT.md, and can write CUT_LIST.md from the outside frame size and joint. Leave all fields blank to skip.</p>
    ${text('frame_outer_x', 'Frame outer X (mm)', state.frame_outer_x, 'Outside faces of the left and right extrusions.')}
    ${text('frame_outer_y', 'Frame outer Y (mm)', state.frame_outer_y, 'Outside faces of the front and rear extrusions.')}
    ${text('frame_outer_z', 'Frame outer Z (mm)', state.frame_outer_z, 'Outside faces of the top and bottom extrusions.')}
    ${text('frame_inner_x', 'Frame inner X (mm)', state.frame_inner_x, 'Clear opening between the left and right extrusions.')}
    ${text('frame_inner_y', 'Frame inner Y (mm)', state.frame_inner_y, 'Clear opening between the front and rear extrusions.')}
    ${text('frame_inner_z', 'Frame inner Z (mm)', state.frame_inner_z, 'Clear internal height between the top and bottom extrusions.')}
    ${text('frame_rail_x', 'X rail travel (mm)', state.frame_rail_x, 'Usable carriage travel on the X rail, not the rail overall length.')}
    ${text('frame_rail_y', 'Y rail travel (mm)', state.frame_rail_y, 'Usable carriage travel on the Y rail, not the rail overall length.')}
    ${text('frame_gantry_x', 'X gantry cut length (mm)', state.frame_gantry_x, 'Measured length of the extrusion that carries the X rail.')}
    ${text('frame_gantry_y', 'Y gantry cut length (mm)', state.frame_gantry_y, 'Measured length of the extrusion that carries the Y rail.')}
    ${textarea('frame_toolhead_clearances', 'Toolhead clearances (one per line)', state.frame_toolhead_clearances, 'name,left,right,front,back[,height] in mm. Measure from the nozzle to each carriage edge with the fans, probe and cable chain fitted. Add one line per toolhead in a toolchanger. Examples: Stealthburner,45,45,55,45,60; Galileo,40,40,50,42,55.')}
    ${text('frame_toolhead_width', 'Single-toolhead width (mm)', state.frame_toolhead_width, 'Shorthand for one centred toolhead: width includes fans, probe and cable chain. Leave blank when using the clearances above.')}
    ${text('frame_toolhead_depth', 'Single-toolhead depth (mm)', state.frame_toolhead_depth, 'Shorthand for one centred toolhead: depth includes fans, probe and cable chain. Leave blank when using the clearances above.')}
    ${textarea('frame_chamber_items', 'Chamber equipment space (one per line)', state.frame_chamber_items, 'name,wall,width,depth,height[,quantity] in mm. Wall is left, right, front, rear, floor, ceiling or external. Examples: PTC heater,rear,120,60,140,1; carbon filter,rear,120,60,120,1; circulation fan,left,25,120,120,1; CPAP blower,external,120,100,80,1. Wall items add their protrusion to the required opening; external items are recorded but not counted.')}
    ${select('frame_joint', 'Frame joint for the cut list', [
      ['x_continuous', 'X rails full width; Y rails and posts between them'],
      ['y_continuous', 'Y rails full depth; X rails and posts between them'],
      ['corner_cube', 'Corner cubes; all members butt into the cubes'],
    ], state.frame_joint, 'The cut list is arithmetic for this joint. Check it against your actual corner brackets or cubes before cutting.')}
    ${text('frame_corner_cube', 'Corner cube size (mm)', state.frame_corner_cube, 'Only used with the corner-cube joint: the cube occupies each outside corner, so it is subtracted from both ends of every member.')}
    ${select('frame_profile', 'Extrusion profile for the cut list', [
      ['', 'Use the extrusion width (square profile)'],
      ['2020', '2020 — 20 x 20 mm'],
      ['2040_upright', '2040 upright — 20 x 40 mm'],
      ['2040_flat', '2040 flat — 40 x 20 mm'],
      ['3030', '3030 — 30 x 30 mm'],
      ['4040', '4040 — 40 x 40 mm'],
    ], state.frame_profile, 'The profile changes the cut lengths and the section shown in CUT_LIST.md. It does not choose a structurally adequate section; that remains a design check.')}
    ${select('frame_source', 'Frame size source', [
      ['measured', 'Use the measured outside frame sizes above'],
      ['derived', 'Derive the minimum outside size from the bed/build, toolhead and chamber clearance'],
    ], state.frame_derive ? 'derived' : 'measured', 'Derived uses the required opening from the fit check, the inner frame height and the profile/wall thickness. It does not add a structural safety factor.')}
    ${text('frame_extrusion_width', 'Extrusion width (mm)', state.frame_extrusion_width, 'Profile width, for example 20 for 2020 or 30 for 3030; used to convert outer and inner sizes.')}
    ${text('frame_margin', 'Edge clearance (mm)', state.frame_margin, 'Space to leave between the bed edge and the frame on each side; blank uses 0.')}
    <h3>X and Y axis</h3>
    <p class="hint">Klipper has one velocity, acceleration and square corner velocity limit shared by X and Y. Blank keeps the profile default shown.</p>
    ${text('max_velocity', 'Max velocity, X/Y (mm/s)', state.max_velocity, 'Blank keeps ' + profileDefaults.max_velocity + '.')}
    ${text('max_accel', 'Max acceleration, X/Y (mm/s^2)', state.max_accel, 'Blank keeps ' + profileDefaults.max_accel + '.')}
    ${text('square_corner_velocity', 'Square corner velocity, X/Y (mm/s)', state.square_corner_velocity, 'Blank keeps ' + profileDefaults.square_corner_velocity + '.')}
    <h3>Z axis</h3>
    ${text('z_rotation_distance', 'Z rotation distance (mm per revolution)', state.z_rotation_distance, 'Blank keeps ' + profileDefaults.z_rotation_distance + ' mm/rev.')}
    ${text('z_gear_ratio', 'Z gear ratio', state.z_gear_ratio, 'Blank keeps ' + (profileDefaults.z_gear_ratio || 'no gear ratio') + '; type none to omit it.')}
    ${text('max_z_velocity', 'Max Z velocity (mm/s)', state.max_z_velocity, 'Blank keeps ' + profileDefaults.max_z_velocity + '.')}
    ${text('max_z_accel', 'Max Z acceleration (mm/s^2)', state.max_z_accel, 'Blank keeps ' + profileDefaults.max_z_accel + '.')}
    <h3>Leveling geometry</h3>
    <p class="hint">Blank derives these from the build area; measure them on your frame.</p>
    ${profile.leveling === 'quad_gantry_level'
      ? text('gantry_corners', 'Gantry corners (x,y;x,y)', state.gantry_corners, 'Enter two X,Y pairs measured on the gantry.')
      : text('z_positions', 'Z motor positions (' + zCount + ' x,y pairs)', state.z_positions, 'Enter ' + zCount + ' X,Y pairs for the Z screws.')}
    ${text('level_points', 'Probe points (' + probeCount + ' x,y pairs)', state.level_points, 'Enter ' + probeCount + ' X,Y pairs for the probe.')}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>1. Your printer</h2>
      ${select('printer', 'Which kind of printer do you have?', familyOptions, state.printer)}
      <p class="hint">Flying gantry: the gantry moves up and down while the bed stays fixed (four Z motors, QGL). Fixed gantry, moving bed: the bed rises and falls (two, three or four Z motors, Z tilt). AWD uses four XY motors on either frame.</p>
      ${select('bed', 'How big is the bed?', bedOptions, isPreset ? state.bed : 'custom')}
      ${isPreset ? '' : text('custom_bed_size', 'Bed size in mm', state.bed || '', 'Enter the length of one side.')}
      <h3>X, Y and Z motors</h3>
      <p class="hint">Pick the motor on each axis, or enter its rated current from the label. The generator warns when the board's run_current is above the motor's rating; it never changes run_current itself. Motors marked (HT) are chamber-rated for enclosed printers; the warning uses their published ambient range, with a 60 °C allowance for Class H motors that publish none.</p>
      ${motors}
      ${chamber}
      <p class="hint" id="awd-support">AWD runs four XY motors through Klipper's generic Cartesian kinematics and needs four XY driver slots. ${escapeHtml(awdHint)}</p>
      ${power}
      ${state.advanced ? advanced : '<p class="hint">Need custom travel limits? Turn on Advanced mode above.</p>'}
    </div>`;
  bind('printer', 'printer');
  bind('bed', 'bed', () => {
    const value = $('bed').value;
    state.bed = value === 'custom' ? '' : value;
  });
  ['build_x', 'build_y', 'build_z',
    'frame_outer_x', 'frame_outer_y', 'frame_inner_x', 'frame_inner_y',
    'frame_outer_z', 'frame_inner_z',
    'frame_rail_x', 'frame_rail_y', 'frame_gantry_x', 'frame_gantry_y',
    'frame_toolhead_width', 'frame_toolhead_depth',
    'frame_corner_cube', 'frame_extrusion_width', 'frame_margin',
    'z_rotation_distance', 'max_velocity',
    'max_accel', 'max_z_velocity', 'max_z_accel', 'square_corner_velocity']
    .forEach((key) => bindNumeric(key, key));
  ['gantry_corners', 'z_positions', 'level_points', 'z_gear_ratio']
    .forEach((key) => { if ($(key)) bindText(key, key); });
  ['frame_toolhead_clearances', 'frame_chamber_items']
    .forEach((key) => { if ($(key)) bindText(key, key); });
  bind('frame_joint', 'frame_joint');
  bind('frame_profile', 'frame_profile');
  bind('frame_source', 'frame_source', () => {
    state.frame_derive = $('frame_source').value === 'derived';
  });
  bind('bed_power', 'bed_power');
  bind('mains', 'mains');
  bind('enclosed', 'enclosed', () => {
    const choice = $('enclosed').value;
    state.enclosed = choice === 'no' ? 'no' : 'yes';
    state.xy_motor_mount = choice === 'outside' ? 'outside' : 'chamber';
  });
  ['bed_thermistor', 'filament', 'xy_pulley'].forEach((key) => bind(key, key));
  if (state.enclosed === 'yes') {
    bindNumeric('chamber_temp', 'chamber_temp');
    applyFieldError('chamber_temp');
  }
  ['bed_watts', 'hotend_watts'].forEach((key) => bindNumeric(key, key));
  ['bed_watts', 'hotend_watts']
    .forEach((key) => { if ($(key)) applyFieldError(key); });
  ['motor_x', 'motor_y', 'motor_z'].forEach((key) => bind(key, key, () => {
    if (state[key] !== 'custom') state[`rated_${key.slice(6)}`] = '';
  }));
  ['rated_x', 'rated_y', 'rated_z'].forEach((key) => bindNumeric(key, key));
  ['rated_x', 'rated_y', 'rated_z']
    .forEach((key) => { if ($(key)) applyFieldError(key); });
  ['gantry_corners', 'z_positions', 'level_points', 'z_gear_ratio']
    .forEach((key) => { if ($(key)) applyFieldError(key); });
  if (!isPreset) {
    bindNumeric('custom_bed_size', 'bed');
    applyFieldError('custom_bed_size');
  }
}

// A 48 V rail is only offered when the board's recorded driver config already
// maps HV-rated parts (TMC5160/TMC2160) to its HV sockets; the generator would
// otherwise emit 24 V TMC2209 sections on a 48 V rail.
const HV_DRIVER_TYPES = ['tmc5160', 'tmc2160'];
function hvDriversReady(driver) {
  driver = driver || {};
  const types = [driver.type, (driver.hv || {}).type].concat(
    Object.values(driver.per_motor || {}).map((entry) => (entry || {}).type),
  );
  return types.some((type) => HV_DRIVER_TYPES.includes(String(type || '').toLowerCase()));
}

// Board versions can override supply and driver facts: the Spider 1.x has no
// 60 V socket, so 48 V must disappear for that version.
function boardVariant(board, variantId) {
  return (board.variants || []).find((v) => v.id === variantId)
    || (board.variants || [])[0] || {};
}
function variantSupply(board, variantId) {
  const variant = boardVariant(board, variantId);
  return { ...(board.supply || {}), ...((variant.override || {}).supply || {}) };
}
function variantDriver(board, variantId) {
  const variant = boardVariant(board, variantId);
  return { ...(board.driver || {}), ...((variant.override || {}).driver || {}) };
}

function renderBoard() {
  const board = data.boards.find((b) => b.id === state.board) || data.boards[0];
  const variants = board.variants.map((v) => [v.id, v.label]);
  const firmware = board.firmware_options.map((f) => [f.id, f.label]);
  const supply = variantSupply(board, state.variant);
  const hvReady = hvDriversReady(variantDriver(board, state.variant));
  const supplyField = supply.driver_hv && hvReady
    ? select('psu_voltage', 'Motor supply voltage', [
      ['24', '24 V — one supply for everything'],
      ['48', `48 V drivers — ${supply.driver_hv}`],
    ], state.psu_voltage, supply.note || '48 V feeds the driver sockets only; the board input, bed, hotend and fans stay at 24 V.')
    : `<p class="hint">${supply.driver_hv
      ? 'This board has a high-voltage driver input, but its HV driver socket map is not recorded yet, so the motors run on 24 V.'
      : 'This board records no high-voltage driver input, so the motors run on 24 V.'}</p>`;
  const advanced = `
    ${select('variant', 'Board version', [['', 'Default (first)']].concat(variants), state.variant)}
    ${select('firmware', 'Firmware option', [['', 'Variant default']].concat(firmware), state.firmware)}
    ${supplyField}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>2. Mainboard</h2>
      ${select('board', 'Which mainboard is in your printer?', data.boards.map((b) => [b.id, b.name]), state.board, `AWD: ${awdLabel(board)}.`)}
      ${state.advanced ? advanced : '<p class="hint">Using the standard firmware for this board. Turn on Advanced mode for board versions and firmware choices.</p>'}
    </div>`;
  bind('board', 'board', () => {
    state.variant = ''; state.firmware = ''; state.can_adapter = '';
    if (!variantSupply(board, '').driver_hv) state.psu_voltage = '24';
    reconcileDrive();
  });
  bind('psu_voltage', 'psu_voltage');
  bind('variant', 'variant', () => {
    if (!variantSupply(board, state.variant).driver_hv) state.psu_voltage = '24';
  });
  bind('firmware', 'firmware');
}

function renderToolheadBoard() {
  const board = data.toolheads.find((t) => t.id === state.toolhead);
  const mainboard = data.boards.find((b) => b.id === state.board) || data.boards[0];
  const variants = board ? (board.variants || []).map((v) => [v.id, v.label]) : [];
  const connections = board ? board.connections : [];
  const canSelected = connections.includes('can')
    && (state.connection === 'auto' || state.connection === 'can');
  const canState = (mainboard.can || {}).native;
  const needsAdapter = canSelected && canState !== true;
  const adapterOptions = [['', 'None selected']].concat(
    data.canAdapters.map((a) => [a.id, `${a.manufacturer} ${a.name}`])
  );
  const advanced = `
    ${variants.length ? select('toolhead_variant', 'Driver version', [['', 'Default']].concat(variants), state.toolhead_variant) : ''}
    ${connections.length ? select('connection', 'Data link', [['auto', 'Auto']].concat(connections.map((c) => [c, c === 'can' ? 'CAN — native CAN or USB-to-CAN adapter' : 'USB + power harness'])), state.connection) + (state.connection === 'usb' ? '<p class="hint">USB carries data and logic power only; the power harness supplies the heater and fans.</p>' : '') : ''}
    ${needsAdapter ? select('can_adapter', 'USB-to-CAN adapter', adapterOptions, state.can_adapter, canState === 'unknown' ? `CAN support on the ${mainboard.name} is undocumented; an adapter is the safe choice.` : `The ${mainboard.name} has no native CAN bus, so the host needs one of these.`) : ''}`;
  const adxl = (board && board.pins && board.pins.adxl) || null;
  const axesMap = (adxl && adxl.axes_map) || 'x,y,z';
  const firmware = (board && board.firmware) || {};
  const firmwareRows = board
    ? `<h3>Firmware to build</h3>
      <div class="review">
        <div><strong>MCU:</strong> ${escapeHtml(firmware.mcu)}</div>
        <div><strong>Bootloader:</strong> ${escapeHtml(firmware.bootloader)}</div>
        <div><strong>Clock:</strong> ${escapeHtml(firmware.clock)}</div>
        ${canSelected ? `<div><strong>CAN pins:</strong> ${escapeHtml(firmware.can_pins || 'none')}</div>` : ''}
      </div>
      <p class="hint">Build Klipper (and Katapult, if the bootloader needs it) with exactly these values. FIRMWARE.md repeats them with the flashing commands.</p>`
    : '';
  const details = board
    ? `${firmwareRows}${adxl
      ? `<h3>Toolhead details</h3>
      <div class="review">
        <div><strong>Accelerometer:</strong> ${escapeHtml(adxl.chip)}</div>
        <div><strong>Axes map:</strong> ${escapeHtml(axesMap)}</div>
      </div>
      <p class="hint">${adxl.axes_map
        ? `This board mounts the sensor rotated, so printer.cfg emits axes_map: ${escapeHtml(axesMap)}. VERIFY.md has the ACCELEROMETER_QUERY check that proves it.`
        : "The sensor is mounted in the default orientation, so printer.cfg keeps Klipper's x,y,z map."}</p>`
      : ''}`
    : '';
  $('step').innerHTML = `
    <div class="card">
      <h2>3. Toolhead wiring</h2>
      ${awdRequirement() ? `<p class="field-error" id="awd-requirement">${escapeHtml(awdRequirement())}</p>` : ''}
      ${select('toolhead', 'How is the toolhead wired?',
        [['none', 'Traditional wiring — cable bundle to the mainboard']].concat(data.toolheads.map((t) => [
          t.id,
          t.name.startsWith(t.manufacturer) ? t.name : `${t.manufacturer} ${t.name}`,
        ])),
        state.toolhead)}
      ${details}
      ${state.advanced ? advanced : `<p class="hint">Traditional wiring runs the extruder, hotend heater, thermistor, fans and probe to the mainboard. Choose a board to use CAN (native, or through a USB-to-CAN adapter) or USB plus its power harness.</p>`}
    </div>`;
  bind('toolhead', 'toolhead', () => {
    state.toolhead_variant = ''; state.connection = 'auto'; state.can_adapter = '';
  });
  bind('toolhead_variant', 'toolhead_variant');
  bind('connection', 'connection', () => { state.can_adapter = ''; });
  bind('can_adapter', 'can_adapter');
}

function renderDesign() {
  if (!state.advanced) {
    $('step').innerHTML = `<div class="card"><h2>4. Toolhead parts</h2>
      <p>Using standard toolhead settings. Turn on Advanced mode to choose the toolhead design,
      extruder, hotend, motor, part-cooling fan, hotend fan and LEDs.</p></div>`;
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
      ${select('hotend_fan', 'Hotend cooling fan', [['default', 'Default for design']].concat(options('hotend_fans')), state.hotend_fan)}
      ${select('rgb', 'LEDs', [['default', 'Default for design']].concat(options('rgb')), state.rgb)}
    </div>`;
  ['design', 'extruder', 'hotend', 'motor', 'fans', 'hotend_fan', 'rgb'].forEach((key) => bind(key, key));
}

function renderProbe() {
  const choices = [
    ['inductive', 'Inductive / proximity probe (most common)'],
    ['bltouch', 'BLTouch or CR Touch'],
    ['beacon', 'Beacon'],
    ['cartographer', 'Cartographer'],
    ['klicky', 'Klicky mechanical probe'],
    ['tap', 'TAP nozzle contact'],
    ['none', 'No probe — Z endstop, X/Y endstops'],
    ['sensorless', 'No probe — Z endstop, X/Y stall homing'],
  ];
  const advanced = `
    <h3>Probe details</h3>
    ${text('probe_x_offset', 'Probe offset from nozzle, X (mm)', state.probe_x_offset)}
    ${text('probe_y_offset', 'Probe offset from nozzle, Y (mm)', state.probe_y_offset)}
    ${text('probe_pin', 'Probe pin (leave blank to use the board default)', state.probe_pin)}
    ${text('probe_control_pin', 'BLTouch control pin (BLTouch only)', state.probe_control_pin)}
    <h3>Homing</h3>
    ${select('xy_homing', 'How should X and Y home?', [['endstop', 'With endstops'], ['sensorless', 'By motor stall']], state.xy_homing)}
    ${text('xy_diag_x', 'X stall pin (only for motor stall)', state.xy_diag_x)}
    ${text('xy_diag_y', 'Y stall pin (only for motor stall)', state.xy_diag_y)}
    ${select('z_homing', 'How should Z home?', [['probe', 'With the probe'], ['endstop', 'With a Z endstop']], state.z_homing)}
    ${select('z_endstop_position', 'Where is the physical Z switch?', [['center', 'Bed centre (default)'], ['custom', 'Custom X/Y position in mm']], state.z_endstop_position, state.z_homing === 'probe' ? 'Only used when Z homes on a physical switch.' : 'The toolhead moves here before Z homes.')}
    ${state.z_endstop_position === 'custom'
      ? text('z_endstop_x', 'Z switch X (mm)', state.z_endstop_x, 'Measured X of the switch on the bed.') +
        text('z_endstop_y', 'Z switch Y (mm)', state.z_endstop_y, 'Measured Y of the switch on the bed.')
      : '<p class="hint">Z homes at the bed centre; choose Custom only if the switch is elsewhere.</p>'}
    <h3>Essential Start Macros</h3>
    ${select('starters', 'Include Essential Start Macros?', [['yes', 'Yes — add essential_macros.cfg'], ['no', 'No']], state.starters)}
    <p class="hint">${state.starters === 'yes'
      ? 'A separate essential_macros.cfg with PRINT_START (heat and bed soak, home, level, mesh), PRINT_END, bed mesh and input-shaper starters. printer.cfg includes it.'
      : 'Only the machine configuration; add your own start and end macros.'}</p>
    ${state.starters === 'yes' ? text('bed_soak', 'Bed heat soak in PRINT_START (seconds)', state.bed_soak, 'Blank keeps the 120 s default; 0 skips the soak.') : ''}
    <h3>Download</h3>
    ${text('output_name', 'Name for the download', state.output_name)}`;
  $('step').innerHTML = `
    <div class="card">
      <h2>5. Probe</h2>
      <p class="hint">This tells the printer how to find the bed height.</p>
      ${select('probe', 'What do you use to find the bed?', choices, state.probe)}
      ${state.advanced ? advanced : '<p class="hint">Standard settings are used. Turn on Advanced mode for offsets, pins and homing choices.</p>'}
    </div>`;
  bind('probe', 'probe', () => {
    if ($('probe').value === 'sensorless') {
      state.xy_homing = 'sensorless';
      state.z_homing = 'endstop';
    } else if ($('probe').value === 'none') {
      state.z_homing = 'endstop';
    } else if (state.xy_homing === 'sensorless') {
      state.xy_homing = 'endstop';
      if (state.z_homing === 'endstop') state.z_homing = 'probe';
    }
  });
  ['probe_pin', 'probe_control_pin', 'xy_homing', 'xy_diag_x', 'xy_diag_y',
    'z_homing', 'starters', 'output_name'].forEach((key) => bind(key, key));
  bind('z_endstop_position', 'z_endstop_position', () => {
    if (state.z_endstop_position !== 'custom') {
      state.z_endstop_x = '';
      state.z_endstop_y = '';
    }
  });
  ['probe_x_offset', 'probe_y_offset', 'z_endstop_x', 'z_endstop_y', 'bed_soak']
    .forEach((key) => bindNumeric(key, key));
  if (state.z_endstop_position === 'custom') {
    ['z_endstop_x', 'z_endstop_y'].forEach((key) => applyFieldError(key));
  }
}

function motionMotorSummary() {
  const changed = ['x', 'y', 'z'].filter((axis) => {
    const pick = state[`motor_${axis}`];
    return pick === 'custom' || pick !== defaultMotionMotorId();
  });
  if (!changed.length) return '';
  return changed.map((axis) => {
    const pick = state[`motor_${axis}`];
    if (pick === 'custom') {
      return `${axis.toUpperCase()} custom ${state[`rated_${axis}`] || '?'} A`;
    }
    const motor = (data.motionMotors || []).find((m) => m.id === pick);
    return `${axis.toUpperCase()} ${motor ? motor.rated_current : pick} A`;
  }).join(', ');
}

function frameSummary() {
  const parts = [];
  const pair = (label, x, y) => {
    if (x || y) parts.push(`${label} ${x || '?'}x${y || '?'} mm`);
  };
  pair('outer', state.frame_outer_x, state.frame_outer_y);
  pair('inner', state.frame_inner_x, state.frame_inner_y);
  pair('rail travel', state.frame_rail_x, state.frame_rail_y);
  pair('gantry', state.frame_gantry_x, state.frame_gantry_y);
  if (state.frame_toolhead_width || state.frame_toolhead_depth) {
    parts.push(`toolhead ${state.frame_toolhead_width || '?'}x${state.frame_toolhead_depth || '?'} mm`);
  }
  const toolheadLines = (state.frame_toolhead_clearances || '').split('\n').filter((line) => line.trim());
  if (toolheadLines.length) {
    parts.push(`${toolheadLines.length} toolhead clearance${toolheadLines.length > 1 ? 's' : ''}`);
  }
  const chamberLines = (state.frame_chamber_items || '').split('\n').filter((line) => line.trim());
  if (chamberLines.length) {
    parts.push(`${chamberLines.length} chamber item${chamberLines.length > 1 ? 's' : ''}`);
  }
  if (state.frame_extrusion_width) parts.push(`extrusion ${state.frame_extrusion_width} mm`);
  if (state.frame_joint) parts.push(`joint ${state.frame_joint.replace('_', ' ')}`);
  if (state.frame_profile) parts.push(`profile ${state.frame_profile.replace('_', ' ')}`);
  if (state.frame_derive) parts.push('derived frame size');
  if (state.frame_margin) parts.push(`margin ${state.frame_margin} mm`);
  return parts.join(' · ');
}

function renderReview() {
  const profile = printerProfile();
  const geometryFields = profile.leveling === 'quad_gantry_level'
    ? [state.gantry_corners, state.level_points]
    : [state.z_positions, state.level_points];
  const rows = Object.entries({
    'Printer': printerChoice(state.printer).label,
    'XY drive': printerChoice(state.printer).drive === 'awd'
      ? `AWD — ${awdLabel(currentBoard())}` : 'AB motors',
    'Bed': state.bed,
    'Build area': [state.build_x, state.build_y, state.build_z].filter(Boolean).join(' x ') || 'presets',
    ...(frameSummary() ? { 'Frame fit': frameSummary() } : {}),
    ...(state.z_rotation_distance || state.z_gear_ratio
      ? { 'Z drive': [state.z_rotation_distance, state.z_gear_ratio].filter(Boolean).join(' / ') } : {}),
    ...(state.max_velocity || state.max_accel || state.max_z_velocity || state.max_z_accel
      || state.square_corner_velocity
      ? { 'Motion limits': [state.max_velocity, state.max_accel, state.max_z_velocity,
        state.max_z_accel, state.square_corner_velocity].filter(Boolean).join(' / ') } : {}),
    ...(geometryFields.some(Boolean)
      ? { 'Leveling geometry': geometryFields
        .filter(Boolean).join(' / ') } : {}),
    ...(motionMotorSummary() ? { 'Motors': motionMotorSummary() } : {}),
    'Bed heater': `${state.bed_power.toUpperCase()}${state.bed_watts ? `, ${state.bed_watts} W` : ''}`
      + (state.hotend_watts ? ` / hotend ${state.hotend_watts} W` : ''),
    'PSU': state.psu_voltage === '48'
      ? '24 V board + 48 V driver rail' : '24 V',
    'Enclosure': state.enclosed === 'yes'
      ? `Enclosed — ${state.chamber_temp} °C`
        + (state.xy_motor_mount === 'outside' ? ' · X/Y motors outside' : '')
      : 'Open frame',
    'Bed thermistor': ((data.thermistors || [])
      .find((t) => t.id === state.bed_thermistor) || {}).label || 'placeholder to set',
    'Filament': `${state.filament} mm`,
    'XY pulleys': state.xy_pulley ? `${state.xy_pulley}T` : '20T (profile)',
    'Mains': ((data.mains || []).find((m) => m.id === state.mains) || {}).label
      || `${state.mains}`,
    'Mainboard': [state.board, state.variant, state.firmware].filter(Boolean).join(' / '),
    'Toolhead wiring': state.toolhead === 'none' ? 'Traditional cable bundle' : state.toolhead,
    'Connection': state.toolhead === 'none' ? 'n/a' : state.connection,
    ...(state.can_adapter ? { 'CAN adapter': state.can_adapter } : {}),
    'Toolhead design': state.design,
    'Hotend fan': state.hotend_fan === 'default' ? 'default' : state.hotend_fan,
    'Probe': state.probe,
    'XY homing': state.xy_homing,
    'Z homing': state.z_homing,
    ...(state.z_homing === 'endstop'
      ? { 'Z switch': state.z_endstop_position === 'custom'
        ? `${state.z_endstop_x},${state.z_endstop_y}` : 'Bed centre (default)' } : {}),
    'Start macros': state.starters === 'yes'
      ? 'Essential (essential_macros.cfg)' : 'None',
    ...(state.starters === 'yes' && state.bed_soak
      ? { 'Bed soak': `${state.bed_soak} s` } : {}),
  }).map(([key, value]) => `<div><strong>${escapeHtml(key)}:</strong> ${escapeHtml(value || '—')}</div>`).join('');
  $('step').innerHTML = `<div class="card"><h2>Review and download</h2>${awdRequirement() ? `<p class="field-error" id="awd-requirement">${escapeHtml(awdRequirement())}</p>` : ''}<div class="review">${rows}</div>
    <p class="hint">Generation runs locally in this browser. You still need a computer to install
    the files, flash firmware and calibrate the printer.</p></div>`;
}

function renderStep() {
  const list = activeSteps();
  const current = list[step];
  current.render();
  bindHelpButtons();
  $('progress').textContent = `${step + 1} / ${list.length} — ${current.title}`;
  $('back').disabled = step === 0;
  const last = step === list.length - 1;
  $('next').hidden = last;
  $('generate').hidden = !last;
  // Fields hidden by the current mode or printer must not keep a stale error
  // that would block Next/Generate.
  for (const id of Object.keys(fieldErrors)) {
    if (!$(id)) delete fieldErrors[id];
  }
  const allFieldRules = { ...numericFields, ...pairFields, ...textFields, ...lineFields };
  for (const id of Object.keys(allFieldRules)) {
    if ($(id)) showFieldError(id, fieldErrors[id] || '');
  }
  updateControls();
  storeState();
}

function buildArgs() {
  const safeName = state.output_name.replace(/[^A-Za-z0-9_-]/g, '_') || 'configuration';
  const choice = printerChoice(state.printer);
  const printerDefaults = data.printers.find((printer) => printer.id === choice.printer) || {};
  const args = [
    '--printer', choice.printer,
    '--bed', state.bed,
    '--board', state.board,
    '--out', `out/${safeName}`,
  ];
  const add = (flag, value) => { if (value !== '' && value !== null && value !== undefined) args.push(flag, String(value)); };
  add('--build-x', state.build_x);
  add('--build-y', state.build_y);
  add('--build-z', state.build_z);
  add('--frame-outer-x', state.frame_outer_x);
  add('--frame-outer-y', state.frame_outer_y);
  add('--frame-outer-z', state.frame_outer_z);
  add('--frame-inner-x', state.frame_inner_x);
  add('--frame-inner-y', state.frame_inner_y);
  add('--frame-inner-z', state.frame_inner_z);
  add('--rail-travel-x', state.frame_rail_x);
  add('--rail-travel-y', state.frame_rail_y);
  add('--gantry-x', state.frame_gantry_x);
  add('--gantry-y', state.frame_gantry_y);
  add('--toolhead-width', state.frame_toolhead_width);
  add('--toolhead-depth', state.frame_toolhead_depth);
  for (const line of (state.frame_toolhead_clearances || '').split('\n')) {
    if (line.trim()) args.push('--toolhead-clearance', line.trim());
  }
  for (const line of (state.frame_chamber_items || '').split('\n')) {
    if (line.trim()) args.push('--chamber-item', line.trim());
  }
  add('--frame-joint', state.frame_joint);
  add('--frame-corner-cube', state.frame_corner_cube);
  add('--frame-profile', state.frame_profile);
  if (state.frame_derive) args.push('--frame-derive');
  add('--extrusion-width', state.frame_extrusion_width);
  add('--frame-margin', state.frame_margin);
  add('--z-rotation-distance', state.z_rotation_distance);
  add('--z-gear-ratio', state.z_gear_ratio);
  add('--max-velocity', state.max_velocity);
  add('--max-accel', state.max_accel);
  add('--max-z-velocity', state.max_z_velocity);
  add('--max-z-accel', state.max_z_accel);
  add('--square-corner-velocity', state.square_corner_velocity);
  if (printerProfile().leveling === 'quad_gantry_level') {
    add('--gantry-corners', state.gantry_corners);
  } else {
    add('--z-positions', state.z_positions);
  }
  add('--level-points', state.level_points);
  if (choice.drive !== 'ab') args.push('--xy-drive', choice.drive);
  if (String(choice.z) !== String(printerDefaults.z_motors)) {
    args.push('--z-motors', String(choice.z));
  }
  add('--variant', state.variant);
  add('--firmware', state.firmware);
  if (state.toolhead !== 'none') {
    args.push('--toolhead', state.toolhead);
    add('--toolhead-variant', state.toolhead_variant);
    if (state.connection !== 'auto') args.push('--connection', state.connection);
    add('--can-adapter', state.can_adapter);
  }
  if (state.design !== 'none') args.push('--toolhead-design', state.design);
  ['extruder', 'hotend', 'motor', 'fans', 'rgb'].forEach((key) => {
    if (state[key] !== 'default') args.push(`--${key}`, state[key]);
  });
  if (state.hotend_fan !== 'default') args.push('--hotend-fan', state.hotend_fan);
  if (state.bed_power !== 'dc') args.push('--bed-power', state.bed_power);
  if (state.psu_voltage !== '24') args.push('--psu-voltage', state.psu_voltage);
  if (state.mains && state.mains !== 'na_120_60') args.push('--mains', state.mains);
  if (state.enclosed === 'yes') {
    args.push('--enclosed');
    add('--chamber-temp', state.chamber_temp);
    if (state.xy_motor_mount === 'outside') args.push('--xy-motor-mount', 'outside');
  }
  add('--bed-thermistor', state.bed_thermistor);
  if (state.filament !== '1.75') args.push('--filament', state.filament);
  if (state.xy_pulley) args.push('--xy-pulley', state.xy_pulley);
  add('--bed-watts', state.bed_watts);
  add('--hotend-watts', state.hotend_watts);
  ['x', 'y', 'z'].forEach((axis) => {
    const pick = state[`motor_${axis}`];
    if (pick === 'custom') add(`--${axis}-rated-current`, state[`rated_${axis}`]);
    else if (pick !== defaultMotionMotorId()) args.push(`--${axis}-motor`, pick);
  });
  args.push('--probe', state.probe);
  add('--probe-pin', state.probe_pin);
  add('--probe-control-pin', state.probe_control_pin);
  add('--probe-x-offset', state.probe_x_offset);
  add('--probe-y-offset', state.probe_y_offset);
  args.push('--xy-homing', state.xy_homing, '--z-homing', state.z_homing);
  add('--xy-diag-x', state.xy_diag_x);
  add('--xy-diag-y', state.xy_diag_y);
  if (state.z_homing === 'endstop' && state.z_endstop_position === 'custom') {
    add('--z-endstop-x', state.z_endstop_x);
    add('--z-endstop-y', state.z_endstop_y);
  }
  if (state.starters === 'yes') add('--bed-soak', state.bed_soak);
  else args.push('--no-starters');
  args.push('--explain');
  args.push('--fail-on-errors');
  return { args, safeName };
}

async function generate() {
  const requirement = awdRequirement();
  if (requirement) { showError(new Error(requirement)); return; }
  const { args, safeName } = buildArgs();
  const button = $('generate');
  busy = true;
  button.textContent = 'Generating… (first load may take a minute)';
  updateControls();
  $('error').hidden = true;
  $('error').textContent = '';
  pyStderr = [];
  try {
    if (!pyodide) {
      pyodide = await loadPyodide({
        indexURL: 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/',
        stdout: (line) => console.log(line),
        stderr: (line) => { pyStderr.push(String(line)); console.error(line); },
      });
      const encode = (text) => new TextEncoder().encode(text);
      pyodide.FS.mkdirTree('/generator/corexycfg');
      pyodide.FS.mkdirTree('/generator/data');
      pyodide.FS.mkdirTree('/work');
      pyodide.FS.writeFile('/generator/generate.py', encode(code['generate.py']));
      for (const name of ['__init__.py', 'model.py', 'geometry.py', 'render.py', 'validate.py']) {
        pyodide.FS.writeFile(`/generator/corexycfg/${name}`, encode(code[name]));
      }
      const dataFiles = {
        printers: 'printers', motionMotors: 'motion_motors', boards: 'boards', toolheads: 'toolheads',
        canAdapters: 'can_adapters',
        designs: 'toolhead_designs', components: 'toolhead_components', probes: 'probes',
        mains: 'mains', thermistors: 'thermistors',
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
    const rc = Number(pyodide.globals.get('rc'));
    if (rc !== 0) {
      const lines = pyStderr.map((line) => String(line).trim()).filter(Boolean);
      let explained = null;
      const reasonLine = [...lines].reverse().find((line) => line.startsWith('reason: '));
      if (reasonLine) {
        try { explained = JSON.parse(reasonLine.slice('reason: '.length)); } catch { explained = null; }
      }
      const errorLine = [...lines].reverse().find((line) => /error:/i.test(line));
      const failure = new Error(
        errorLine || lines.slice(-12).join('\n') || `Generator exited with code ${rc}.`
      );
      failure.explained = explained;
      throw failure;
    }

    const folder = `/work/out/${safeName}`;
    const files = ['printer.cfg', 'essential_macros.cfg', 'FIRMWARE.md', 'VERIFY.md', 'WIRING_AND_BOM.md', 'FRAME_FIT.md', 'CUT_LIST.md', 'manifest.json']
      .filter((name) => pyodide.FS.analyzePath(`${folder}/${name}`).exists);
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
    showError(error, error && error.explained);
  } finally {
    busy = false;
    button.textContent = 'Generate bundle';
    updateControls();
  }
}

// --explain returns a reason code, so the form can say what does not fit and
// open the step that owns the choice instead of dumping the raw generator line.
const reasonSteps = {
  'unknown-printer': 0, 'unknown-revision': 0, 'xy-drive': 0, 'z-motor-option': 0,
  'unknown-board': 1, 'board-variant': 1, 'firmware-option': 1,
  'awd-slots': 1, 'extruder-driver': 1, 'missing-role': 1, 'z-drivers': 1,
  'unknown-toolhead': 2, 'toolhead-variant': 2, 'toolhead-connection': 2,
  'connection-without-toolhead': 2, 'can-adapter': 2, 'can-adapter-connection': 2,
  'awd-needs-toolhead': 2,
  'unknown-design': 3, 'unknown-component': 3,
  'unknown-probe': 4, 'homing': 4, 'awd-endstops': 4,
};

const reasonHints = {
  'z-drivers': 'This mainboard has fewer Z drivers than the printer needs.',
  'extruder-driver': 'This mainboard has no extruder driver; pick a toolhead board that drives the extruder.',
  'missing-role': 'This mainboard is missing a pin role the generator needs.',
  'awd-slots': 'This mainboard does not have the four XY driver slots AWD needs.',
  'awd-endstops': 'AWD needs wired X and Y endstops, so sensorless homing cannot be used.',
  'awd-needs-toolhead': 'AWD uses this board\'s extruder sockets, so a toolhead board is required.',
  'toolhead-connection': 'This toolhead does not support the selected data link.',
  'connection-without-toolhead': 'A data link needs a toolhead board; remove it or pick a toolhead.',
  'can-adapter': 'This toolhead speaks CAN and the mainboard has no native CAN; add a USB-to-CAN adapter.',
  'can-adapter-connection': 'A USB-to-CAN adapter only applies to a CAN toolhead.',
  'z-motor-option': 'This printer does not offer the requested number of Z motors.',
  'xy-drive': 'This printer does not offer the selected XY drive.',
};

function reasonHint(reason) {
  return reasonHints[reason] || '';
}

function focusReason(reason) {
  const target = reasonSteps[reason];
  if (target === undefined) return;
  const available = activeSteps();
  let index = available.findIndex((item) => steps.indexOf(item) === target);
  if (index === -1) {
    // The owning step is hidden in basic mode: stop at the closest earlier one.
    for (let stepIndex = target - 1; stepIndex >= 0 && index === -1; stepIndex -= 1) {
      index = available.findIndex((item) => steps.indexOf(item) === stepIndex);
    }
  }
  if (index === -1) return;
  step = index;
  renderStep();
}

function showError(error, explained) {
  let message = error && error.message;
  if (message && typeof message === 'object') {
    try { message = JSON.stringify(message); } catch { message = String(message); }
  }
  if (!message) message = String(error);
  const hint = explained ? reasonHint(explained.reason) : '';
  $('error').hidden = false;
  $('error').textContent = `Something went wrong:\n${hint ? hint + '\n' : ''}${message}`;
  if (!$('wizard').hidden) {
    if (explained) focusReason(explained.reason);
    focusFieldForError(message);
  }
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
window.addEventListener('hashchange', () => {
  const picks = readPayload(hashPayload());
  if (!picks) return;
  applyPayload(picks);
  sanitizeState();
  $('advanced-mode').checked = state.advanced;
  step = 0;
  renderStep();
});

boot();
