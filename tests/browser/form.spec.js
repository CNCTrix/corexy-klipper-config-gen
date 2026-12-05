import { test, expect } from './fixtures.js';

// Generation runs the real generator through Pyodide, so it is checked on one
// Chromium and one WebKit project; android-chromium repeats desktop's engine.
const GENERATION_PROJECTS = ['desktop-chromium', 'iphone-webkit'];

function generationOnly() {
  test.skip(
    !GENERATION_PROJECTS.includes(test.info().project.name),
    'generation runs on desktop Chromium and iPhone WebKit'
  );
}

// Stubbed generator tests must not race the offline service worker: a worker's
// own fetch handler is invisible to page.route, so it can serve the real
// generate.py instead of the stub.
async function withoutServiceWorker(page) {
  await page.addInitScript(() => {
    navigator.serviceWorker.register = () => Promise.reject(new Error('disabled'));
  });
}

async function downloadText(page, name) {
  const link = page.locator(`#downloads a[download="${name}"]`);
  const href = await link.getAttribute('href');
  return page.evaluate(async (url) => (await fetch(url)).text(), href);
}

async function toReview(page) {
  while (await page.locator('#next').isVisible()) await page.locator('#next').click();
}

test('the printer dropdown covers every gantry, drive and Z combination', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  const values = await page.locator('#printer option')
    .evaluateAll((options) => options.map((option) => option.value));
  expect(values).toEqual([
    'flying_gantry:ab:4', 'flying_gantry:awd:4',
    'moving_bed:ab:2', 'moving_bed:ab:3', 'moving_bed:ab:4',
    'moving_bed:awd:2', 'moving_bed:awd:3', 'moving_bed:awd:4',
  ]);
});

test('form loads on this device', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#progress')).toContainText('Machine and size');
});

test('question mark shows an explanation on the same page', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('.help').first().click();
  await expect(page.locator('.help-box').first()).toBeVisible();
  await expect(page.locator('.help-box').first()).toContainText('gantry');
});

test('help stays on the form and links to the field guide', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  const before = await page.locator('#progress').textContent();
  await page.locator('.help').first().click();
  await expect(page.locator('.help-box').first()).toBeVisible();
  await expect(page.locator('.help-box a').first()).toHaveAttribute('href', /FIELD_GUIDE\.md/);
  expect(await page.locator('#progress').textContent()).toBe(before);
});

test('advanced mode reveals extra options', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#build_x')).toHaveCount(0);
  await page.locator('#advanced-mode').check();
  await expect(page.locator('#build_x')).toBeVisible();
  await expect(page.locator('#z_rotation_distance')).toBeVisible();
  await expect(page.locator('#max_velocity')).toBeVisible();
  await expect(page.locator('#gantry_corners')).toBeVisible();
  await expect(page.locator('#frame_outer_x')).toBeVisible();
  await expect(page.locator('#frame_toolhead_width')).toBeVisible();
});

test('advanced mode validates measured geometry and Z drive overrides', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.selectOption('#printer', 'moving_bed:ab:3');
  await expect(page.locator('#z_positions')).toBeVisible();
  await expect(page.locator('#gantry_corners')).toHaveCount(0);

  await page.fill('#z_positions', '0,0');
  await expect(page.locator('#error-z_positions')).toContainText('needs 3');
  await page.fill('#z_positions', '0,0;150,352;300,0');
  await expect(page.locator('#error-z_positions')).toBeHidden();

  await page.fill('#z_gear_ratio', '80-16');
  await expect(page.locator('#error-z_gear_ratio')).toContainText('80:16');
  await page.fill('#z_gear_ratio', 'none');
  await expect(page.locator('#error-z_gear_ratio')).toBeHidden();
});

test('switching leveling styles drops stale geometry from the review', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.fill('#gantry_corners', '0,0');
  await expect(page.locator('#error-gantry_corners')).toContainText('needs 2');
  await page.selectOption('#printer', 'moving_bed:ab:3');
  await expect(page.locator('#gantry_corners')).toHaveCount(0);
  await expect(page.locator('#error-gantry_corners')).toHaveCount(0);
  await page.fill('#level_points', '0,0;1,1;2,2');
  await expect(page.locator('#error-level_points')).toBeHidden();
  await page.selectOption('#printer', 'flying_gantry:ab:4');
  await expect(page.locator('#error-level_points')).toContainText('needs 4');
  await page.selectOption('#printer', 'moving_bed:ab:3');
  await page.fill('#level_points', '');
  await toReview(page);
  await expect(page.locator('#generate')).toBeEnabled();
  await expect(page.locator('.review')).not.toContainText('Leveling geometry');
});

test('custom machine and geometry overrides reach the generated config', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.selectOption('#printer', 'moving_bed:ab:3');
  await page.fill('#z_rotation_distance', '4');
  await page.fill('#z_gear_ratio', '2:1');
  await page.fill('#max_velocity', '500');
  await page.fill('#max_accel', '8000');
  await page.fill('#max_z_velocity', '20');
  await page.fill('#max_z_accel', '400');
  await page.fill('#square_corner_velocity', '8');
  await page.fill('#z_positions', '0,0;150,352;300,0');
  await page.fill('#level_points', '30,5;150,245;270,5');
  await toReview(page);
  await expect(page.locator('#generate')).toBeEnabled();
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 120000 });

  const manifest = JSON.parse(await downloadText(page, 'manifest.json'));
  expect(manifest.selection.machine).toEqual({
    z_rotation_distance: '4',
    z_gear_ratio: '2:1',
    max_velocity: '500',
    max_accel: '8000',
    max_z_velocity: '20',
    max_z_accel: '400',
    square_corner_velocity: '8',
  });
  expect(manifest.selection.geometry.z_positions).toEqual(['0,0', '150,352', '300,0']);
  const printerCfg = await downloadText(page, 'printer.cfg');
  expect(printerCfg).toContain('max_velocity: 500');
  expect(printerCfg).toContain('rotation_distance: 4');
  expect(printerCfg).toContain('gear_ratio: 2:1');
  expect(printerCfg).toContain('   150,352');
  expect(printerCfg).toContain('   150,245');
});

test('measured frame, toolhead clearance and chamber equipment produce a fit report', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.fill('#frame_outer_x', '480');
  await page.fill('#frame_outer_y', '520');
  await page.fill('#frame_outer_z', '500');
  await page.fill('#frame_extrusion_width', '20');
  await page.selectOption('#frame_profile', '2020');
  await page.fill('#frame_gantry_x', '440');
  await page.fill('#frame_gantry_y', '480');
  await page.fill('#frame_toolhead_clearances', 'Stealthburner,45,45,55,45,60');
  await page.fill('#frame_chamber_items', [
    'PTC heater,rear,120,60,140,1',
    'carbon filter,rear,120,60,120,1',
    'circulation fan,left,25,120,120,1',
    'CPAP blower,external,120,100,80,1',
  ].join('\n'));
  await page.fill('#frame_margin', '5');
  await page.fill('#frame_rail_x', '300');
  await page.fill('#frame_rail_y', '300');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('Frame fit');
  await expect(page.locator('#generate')).toBeEnabled();
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(8, { timeout: 120000 });

  const report = await downloadText(page, 'FRAME_FIT.md');
  expect(report).toContain('Frame clear opening | 440 mm | 480 mm | 460 mm');
  expect(report).toContain('Stealthburner');
  expect(report).toContain('PTC heater');
  expect(report).toContain('CPAP blower');
  expect(report).toContain('not counted');
  expect(report).toContain('All supplied measurements pass');
  const cuts = await downloadText(page, 'CUT_LIST.md');
  expect(cuts).toContain('X rail, full width | 4 | 480 mm');
  expect(cuts).toContain('Y rail, between X rails | 4 | 480 mm');
  expect(cuts).toContain('Corner post | 4 | 460 mm');
  expect(cuts).toContain('Frame extrusion total: 5680 mm');
  const manifest = JSON.parse(await downloadText(page, 'manifest.json'));
  expect(manifest.selection.frame).toEqual({
    outer_x: '480', outer_y: '520', outer_z: '500',
    inner_x: '', inner_y: '', inner_z: '',
    rail_x: '300', rail_y: '300', gantry_x: '440', gantry_y: '480',
    toolhead_width: '', toolhead_depth: '',
    toolheads: ['Stealthburner,45,45,55,45,60'],
    chamber_items: [
      'PTC heater,rear,120,60,140,1',
      'carbon filter,rear,120,60,120,1',
      'circulation fan,left,25,120,120,1',
      'CPAP blower,external,120,100,80,1',
    ],
    joint: 'x_continuous',
    corner_cube: '',
    profile: '2020', derive: false,
    extrusion_width: '20', margin: '5',
  });
});

test('derived frame size uses the fit requirement and selected profile', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.selectOption('#frame_source', 'derived');
  await page.selectOption('#frame_profile', '2020');
  await page.fill('#frame_inner_z', '460');
  await page.fill('#frame_toolhead_clearances', 'Stealthburner,45,45,55,45,60');
  await page.fill('#frame_margin', '5');
  await toReview(page);
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(8, { timeout: 120000 });

  const cuts = await downloadText(page, 'CUT_LIST.md');
  expect(cuts).toContain('Frame outside: 440 mm x 450 mm x 500 mm');
  expect(cuts).toContain('X rail, full width | 4 | 440 mm');
  expect(cuts).toContain('Y rail, between X rails | 4 | 410 mm');
  expect(cuts).toContain('Corner post | 4 | 460 mm');
  expect(cuts).toContain('Source: derived minimum');
  const manifest = JSON.parse(await downloadText(page, 'manifest.json'));
  expect(manifest.selection.frame.derive).toBe(true);
  expect(manifest.selection.frame.profile).toBe('2020');
  expect(manifest.selection.frame.outer_x).toBe('');
});

test('the machine step no longer asks for a revision', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#printer')).toBeVisible();
  await expect(page.locator('#revision')).toHaveCount(0);
});

test('all steps can be navigated', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await toReview(page);
  await expect(page.locator('#generate')).toBeVisible();
  await expect(page.locator('#progress')).toContainText('Review and download');
});

test('no-probe option defaults to a physical Z endstop', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#next').click();
  await page.locator('#next').click();
  await expect(page.locator('#probe')).toBeVisible();
  await page.selectOption('#probe', 'none');
  await page.locator('#next').click();
  await expect(page.locator('#step')).toContainText('Probe: none');
  await expect(page.locator('#step')).toContainText('Z homing: endstop');
});

test('a bad bed size is caught before generating', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#bed', 'custom');
  await page.fill('#custom_bed_size', '-5');
  await page.locator('#custom_bed_size').blur();
  await expect(page.locator('#error-custom_bed_size')).toBeVisible();
  await expect(page.locator('#error-custom_bed_size')).toContainText('greater than zero');
  await expect(page.locator('#custom_bed_size')).toHaveClass(/invalid/);
  await expect(page.locator('#next')).toBeDisabled();

  await page.fill('#custom_bed_size', '320');
  await expect(page.locator('#error-custom_bed_size')).toBeHidden();
  await expect(page.locator('#next')).toBeEnabled();
});

test('a bad build size is caught before generating', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.fill('#build_x', '0');
  await page.locator('#build_x').blur();
  await expect(page.locator('#error-build_x')).toContainText('greater than zero');
  await expect(page.locator('#next')).toBeDisabled();

  await page.fill('#build_x', '240');
  await expect(page.locator('#error-build_x')).toBeHidden();
  await expect(page.locator('#next')).toBeEnabled();
});

test('moving bed generation uses the default revision', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#printer', 'moving_bed:ab:3');
  await toReview(page);
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 120000 });
  await expect(page.locator('#result')).toBeVisible();

  const manifest = JSON.parse(await downloadText(page, 'manifest.json'));
  expect(manifest.selection.printer).toBe('moving_bed');
  expect(manifest.selection.revision).toBe('original');
});

test('advanced mode offers a hotend fan for the toolhead design', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();

  for (let step = 0; step < 6 && !(await page.locator('#hotend_fan').isVisible()); step += 1) {
    await page.locator('#next').click();
  }
  await expect(page.locator('#hotend_fan')).toBeVisible();
  await page.selectOption('#design', 'stealthburner');
  await page.selectOption('#hotend_fan', 'hotend_4010');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('Hotend fan: hotend_4010');
});

test('a CAN toolhead on a board without CAN asks for an adapter', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'spider');
  await page.locator('#next').click();
  await expect(page.locator('#toolhead')).toBeVisible();
  await page.selectOption('#toolhead', 'btt_ebb36_42_can_v1_2');
  await expect(page.locator('#can_adapter')).toBeVisible();
  await page.selectOption('#connection', 'can');
  await expect(page.locator('#can_adapter option[value="fysetc_ucan"]')).toHaveCount(1);
  await page.selectOption('#can_adapter', 'fysetc_ucan');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('CAN adapter: fysetc_ucan');
});

test('the toolhead step shows the accelerometer and its axes map', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'octopus_v1_1');
  await page.locator('#next').click();
  await page.selectOption('#toolhead', 'fysetc_h42_combo');
  await expect(page.locator('#step')).toContainText('Toolhead details');
  await expect(page.locator('#step')).toContainText('Accelerometer: adxl345');
  await expect(page.locator('#step')).toContainText('Axes map: -y,z,-x');
  await expect(page.locator('#step')).toContainText('Firmware to build');
  await expect(page.locator('#step')).toContainText('Bootloader: None (DFU upload); 8KiB with Katapult');
  await expect(page.locator('#step')).toContainText('Clock: 12MHz crystal');
  await expect(page.locator('#step')).toContainText('mounts the sensor rotated');
  await page.selectOption('#toolhead', 'btt_ebb36_gen2');
  await expect(page.locator('#step')).toContainText('Accelerometer: lis2dw');
  await expect(page.locator('#step')).toContainText('Axes map: x,y,z');
  await expect(page.locator('#step')).toContainText('default orientation');
});

test('a mainboard with native CAN is not asked for an adapter', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'octopus_v1_1');
  await page.locator('#next').click();
  await page.selectOption('#toolhead', 'btt_ebb36_42_can_v1_2');
  await page.selectOption('#connection', 'can');
  await expect(page.locator('#can_adapter')).toHaveCount(0);
});

async function pickAdvancedConfiguration(page) {
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'spider');
  await page.locator('#next').click();
  await page.selectOption('#toolhead', 'btt_ebb36_42_can_v1_2');
  await page.selectOption('#connection', 'can');
  await page.selectOption('#can_adapter', 'fysetc_ucan');
}

test('a reload restores the selection from the URL', async ({ page }) => {
  await page.goto('/index.html');
  await pickAdvancedConfiguration(page);
  await expect(page).toHaveURL(/#s=/);

  await page.reload();
  await expect(page.locator('#advanced-mode')).toBeChecked();
  await page.locator('#next').click();
  await expect(page.locator('#board')).toHaveValue('spider');
});

test('the last selection is restored without the URL fragment', async ({ page }) => {
  await page.goto('/index.html');
  await pickAdvancedConfiguration(page);

  await page.goto('/index.html');
  await expect(page).toHaveURL(/#s=/);
  await expect(page.locator('#advanced-mode')).toBeChecked();
  await page.locator('#next').click();
  await expect(page.locator('#board')).toHaveValue('spider');
});

test('a shared link restores the selection in a fresh browser', async ({ page, browser }) => {
  await page.goto('/index.html');
  await pickAdvancedConfiguration(page);
  const shared = page.url();

  const context = await browser.newContext();
  const fresh = await context.newPage();
  await fresh.goto(shared);
  await expect(fresh.locator('#advanced-mode')).toBeChecked();
  await fresh.locator('#next').click();
  await expect(fresh.locator('#board')).toHaveValue('spider');
  await fresh.locator('#next').click();
  await expect(fresh.locator('#can_adapter')).toHaveValue('fysetc_ucan');
  await context.close();
});

test('an unknown id in a link falls back to the default', async ({ page }) => {
  const payload = encodeURIComponent(JSON.stringify({
    v: 1,
    s: { advanced: true, printer: 'moving_bed', board: 'retired_board', bed: 'custom' },
  }));
  await page.goto(`/index.html#s=${payload}`);
  await expect(page.locator('#advanced-mode')).toBeChecked();
  await page.locator('#next').click();
  await expect(page.locator('#board')).toHaveValue('octopus_v1_1');
});

test('a CAN adapter is written to the generated printer.cfg', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'spider');
  await page.locator('#next').click();
  await expect(page.locator('#toolhead')).toBeVisible();
  await page.selectOption('#toolhead', 'btt_ebb36_42_can_v1_2');
  await page.selectOption('#connection', 'can');
  await page.selectOption('#can_adapter', 'fysetc_ucan');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('CAN adapter: fysetc_ucan');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 120000 });
  await expect(page.locator('#result')).toBeVisible();

  const printerCfg = await downloadText(page, 'printer.cfg');
  expect(printerCfg).toContain('# CAN adapter: FYSETC UCAN (STM32F072CBT6)');
  expect(printerCfg).toContain(
    '# WARNING: Fysetc Spider has no native CAN bus; CAN runs through the FYSETC UCAN adapter.'
  );
});

test('the Z motor choice in step 1 changes the generated config', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.selectOption('#printer', 'moving_bed:ab:2');
  await page.locator('#next').click();
  await page.selectOption('#board', 'spider');
  await page.locator('#next').click();
  await page.selectOption('#toolhead', 'btt_ebb36_gen2');
  await page.selectOption('#connection', 'usb');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('Fixed gantry, moving bed — AB motors (2 XY drivers), 2 Z motors');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 120000 });

  const printerCfg = await downloadText(page, 'printer.cfg');
  expect(printerCfg).toContain('   -66,150');
  expect(printerCfg).toContain('   366,150');
  expect(printerCfg).toContain('[z_tilt]');
  expect(printerCfg).toContain('[include essential_macros.cfg]');
  expect(printerCfg).not.toContain('[stepper_z2]');
  const macros = await downloadText(page, 'essential_macros.cfg');
  expect(macros).toContain('[bed_mesh]');
  expect(macros).toContain('BED_MESH_CALIBRATE');
});

test('advanced mode sets the bed heat soak in the generated config', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();

  for (let step = 0; step < 6 && !(await page.locator('#bed_soak').isVisible()); step += 1) {
    await page.locator('#next').click();
  }
  await expect(page.locator('#bed_soak')).toBeVisible();
  await page.fill('#bed_soak', '45');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('Bed soak: 45 s');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 120000 });

  const macros = await downloadText(page, 'essential_macros.cfg');
  expect(macros).toContain('variable_soak: 45');
  expect(macros).toContain('G4 P{SOAK * 1000}');
});

test('sensorless bundle homes X/Y before the physical Z switch', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#next').click();
  await page.locator('#next').click();
  await expect(page.locator('#probe')).toBeVisible();
  await page.selectOption('#probe', 'sensorless');
  await toReview(page);
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 120000 });

  const printerCfg = await downloadText(page, 'printer.cfg');
  expect(printerCfg).toContain('\n[safe_z_home]\n');
  expect(printerCfg).toContain('home_xy_position: 150,150');
  const sequence = printerCfg.split('[gcode_macro HOME_SEQ]')[1].split('\n[')[0];
  expect(sequence).toContain('G28 Z0');
  expect(sequence.indexOf('G28 Y0')).toBeLessThan(sequence.indexOf('G28 Z0'));
  expect(sequence.indexOf('G28 X0')).toBeLessThan(sequence.indexOf('G28 Z0'));
});

test('the physical Z switch defaults to the bed centre and offers custom X/Y', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  for (let step = 0; step < 6 && !(await page.locator('#z_endstop_position').isVisible()); step += 1) {
    await page.locator('#next').click();
  }
  await expect(page.locator('#z_endstop_position')).toHaveValue('center');
  await expect(page.locator('#z_endstop_x')).toHaveCount(0);
  await page.selectOption('#z_endstop_position', 'custom');
  await expect(page.locator('#z_endstop_x')).toBeVisible();
  await expect(page.locator('#z_endstop_y')).toBeVisible();
  await expect(page.locator('#error-z_endstop_x')).toContainText('both X and Y');
  await expect(page.locator('#next')).toBeDisabled();
  await page.fill('#z_endstop_x', '150');
  await page.fill('#z_endstop_y', '150');
  await expect(page.locator('#next')).toBeEnabled();
});

test('motion and start-macro fields have explanations', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  for (const id of ['z_rotation_distance', 'z_gear_ratio', 'max_velocity', 'max_accel',
    'max_z_velocity', 'max_z_accel', 'square_corner_velocity']) {
    await expect(page.locator(`label[for="${id}"] .help`)).toHaveCount(1);
  }
  for (let step = 0; step < 6 && !(await page.locator('#starters').isVisible()); step += 1) {
    await page.locator('#next').click();
  }
  await expect(page.locator('label[for="starters"] .help')).toHaveCount(1);
  await expect(page.locator('label[for="bed_soak"] .help')).toHaveCount(1);
  await expect(page.locator('#starters')).toHaveValue('yes');
});

test('generator errors are readable and point at the field', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  // Replace the generator with a stub so this exercises the error path without
  // depending on which inputs the real validator happens to reject.
  await withoutServiceWorker(page);
  await page.route('**/generate.py', (route) => route.fulfill({
    contentType: 'text/plain',
    body: 'import sys\n\n\n'
      + 'def main(argv=None):\n'
      + '    print("error: bed size must be greater than zero", file=sys.stderr)\n'
      + '    return 2\n',
  }));

  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#bed', 'custom');
  await page.fill('#custom_bed_size', '320');
  await toReview(page);
  await page.locator('#generate').click();

  await expect(page.locator('#error')).toBeVisible({ timeout: 120000 });
  await expect(page.locator('#error')).toContainText('bed size must be greater than zero');
  await expect(page.locator('#error')).not.toContainText('[object Object]');
  // The failure sends the user back to the field it belongs to.
  await expect(page.locator('#custom_bed_size')).toBeVisible();
  await expect(page.locator('#custom_bed_size')).toHaveClass(/invalid/);
  await expect(page.locator('#custom_bed_size')).toBeFocused();
});

test('a rejection reason opens the step that owns it', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  // The stub answers like the real CLI with --explain, so this checks the form's
  // reason parsing and step focus without depending on a real invalid selection.
  await withoutServiceWorker(page);
  await page.route('**/generate.py', (route) => route.fulfill({
    contentType: 'text/plain',
    body: 'import json, sys\n\n\n'
      + 'def main(argv=None):\n'
      + '    print("error: board test_board exposes 3 Z driver(s); printer needs 4", file=sys.stderr)\n'
      + '    print("reason: " + json.dumps({"reason": "z-drivers", "field": "board", "details": {"board": "test_board", "available": 3, "needed": 4}}, sort_keys=True), file=sys.stderr)\n'
      + '    return 2\n',
  }));

  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await toReview(page);
  await page.locator('#generate').click();

  await expect(page.locator('#error')).toBeVisible({ timeout: 120000 });
  await expect(page.locator('#error')).toContainText('fewer Z drivers than the printer needs');
  await expect(page.locator('#error')).toContainText('needs 4');
  // The reason code sends the user to the mainboard step, not the review page.
  await expect(page.locator('#step')).toContainText('Mainboard');
});

test('a 48 V build writes both supplies into WIRING_AND_BOM.md', async ({ page }) => {
  generationOnly();
  test.setTimeout(240000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'leviathan_v1_2');
  await expect(page.locator('#psu_voltage')).toBeVisible();
  await page.selectOption('#psu_voltage', '48');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('24 V board + 48 V driver rail');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 180000 });

  const wiring = await downloadText(page, 'WIRING_AND_BOM.md');
  expect(wiring).toContain('## 3. Power supplies');
  expect(wiring).toContain('### 24 V rail');
  expect(wiring).toContain('### 48 V driver rail');
  expect(wiring).toContain('The X and Y steppers run from a 48 V driver supply');
  expect(wiring).toContain('| 5 stepper motors |');
  expect(wiring).toContain('| 2 stepper motors | 14 |');
  expect(wiring).toContain('`printer.cfg` configures TMC5160 for the X, Y sockets');
  expect(wiring).toContain('200 W at 48 V');
  expect(wiring).toContain('Never feed 48 V into VIN');
  expect(wiring).toMatch(/\| 24 V PSU: \d+ W \| 1 \| needed \|/);
  expect(wiring).toMatch(/\| 48 V PSU: 200 W \| 1 \| needed \|/);
});

test('the bed step states the BED limit as wattage at 24 V', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#step')).toContainText('handles up to 240 W (10 A at 24 V)');
  await page.selectOption('#bed_power', 'ac');
  await expect(page.locator('#step')).toContainText('draws mains wattage');
});

test('the mains supply sizes the AC bed parts', async ({ page }) => {
  generationOnly();
  test.setTimeout(240000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#mains', 'eu_230_50');
  await expect(page.locator('#step')).toContainText('230 V / 50 Hz');
  await page.selectOption('#bed_power', 'ac');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('230 V / 50 Hz');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 180000 });

  const wiring = await downloadText(page, 'WIRING_AND_BOM.md');
  expect(wiring).toContain('Mains supply: **230 V / 50 Hz');
  expect(wiring).toContain('On your 230 V / 50 Hz supply it draws');
  expect(wiring).toContain('It must accept your 230 V / 50 Hz supply');
  expect(wiring).toContain('5 A on the live conductor');
});

test('build variables reach printer.cfg and the supply margin', async ({ page }) => {
  generationOnly();
  test.setTimeout(240000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#bed_thermistor', 'semitec_104gt');
  await page.selectOption('#xy_pulley', '16');
  await page.selectOption('#filament', '2.85');
  await page.selectOption('#enclosed', 'chamber');
  await expect(page.locator('#chamber_temp')).toHaveValue('60');
  await page.selectOption('#motor_x', 'stepperonline_17hs19_2504s_h');
  await page.selectOption('#motor_y', 'stepperonline_17hs19_2504s_h');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('Enclosed — 60 °C');
  await expect(page.locator('#step')).toContainText('Semitec 104GT-2');
  await expect(page.locator('#step')).toContainText('16T');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 180000 });

  const cfg = await downloadText(page, 'printer.cfg');
  expect(cfg).toContain('sensor_type: ATC Semitec 104GT-2');
  expect(cfg).toContain('filament_diameter: 2.850');
  expect(cfg).toContain('rotation_distance: 32');
  expect(cfg).toContain('chamber 60 °C');
  const wiring = await downloadText(page, 'WIRING_AND_BOM.md');
  expect(wiring).toContain('At 80 % load');
  expect(wiring).toContain('published ambient -10 to 50 °C');
  expect(wiring).toContain('not cleared for the 60 °C chamber');
});

test('motors mounted outside the heated chamber skip the chamber warning', async ({ page }) => {
  generationOnly();
  test.setTimeout(240000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#enclosed', 'chamber');
  await expect(page.locator('#enclosed')).toHaveValue('chamber');
  await page.selectOption('#enclosed', 'outside');
  await expect(page.locator('#enclosed')).toHaveValue('outside');
  await toReview(page);
  await expect(page.locator('#step')).toContainText('X/Y motors outside');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 180000 });

  const cfg = await downloadText(page, 'printer.cfg');
  expect(cfg).not.toContain('Enclosed:');
  const wiring = await downloadText(page, 'WIRING_AND_BOM.md');
  expect(wiring).toContain('mounted outside the heated chamber');
  expect(wiring).not.toContain('not cleared for');
});

test('48 V is offered only when the board records HV drivers', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();
  await page.locator('#next').click();
  await page.selectOption('#board', 'octopus_v1_1');
  await expect(page.locator('#psu_voltage')).toHaveCount(0);
  await expect(page.locator('#step')).toContainText('records no high-voltage driver input');
  await page.selectOption('#board', 'spider_king');
  await expect(page.locator('#psu_voltage')).toBeVisible();
  // Spider 1.x has no 60 V socket; v2.2 does.
  await page.selectOption('#board', 'spider');
  await page.selectOption('#variant', 'v1_1');
  await expect(page.locator('#psu_voltage')).toHaveCount(0);
  await page.selectOption('#variant', 'v2_2');
  await expect(page.locator('#psu_voltage')).toBeVisible();
});

test('generation produces four downloads', async ({ page }) => {
  generationOnly();
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await toReview(page);
  await page.locator('#generate').click();

  await page.waitForFunction(() => {
    const result = document.getElementById('result');
    const error = document.getElementById('error');
    return result.hidden === false || error.hidden === false;
  }, null, { timeout: 120000 });
  await expect(page.locator('#error')).toBeHidden();
  await expect(page.locator('#result')).toBeVisible();
  await expect(page.locator('#downloads a')).toHaveCount(6);
});

test('AWD is only offered on mainboards with second X and Y drivers', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#printer option[value="flying_gantry:awd:4"]')).toHaveCount(1);
  await page.selectOption('#printer', 'flying_gantry:awd:4');
  await page.locator('#next').click();
  await page.selectOption('#board', 'leviathan_v1_2');
  await expect(page.locator('#step')).toContainText('AWD: not supported');

  await page.locator('#back').click();
  await expect(page.locator('#printer option[value="flying_gantry:awd:4"]')).toHaveCount(0);
  await expect(page.locator('#printer')).toHaveValue('flying_gantry:ab:4');
  await expect(page.locator('#awd-support')).toContainText('AWD: not supported');
});

test('every mainboard in the data is offered in the form', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#next').click();
  const boards = await page.evaluate(async () => (
    await (await fetch('./data/boards.json')).json()
  ).boards);
  await expect(page.locator('#board option')).toHaveCount(boards.length);
  for (const board of boards) {
    await expect(page.locator(`#board option[value="${board.id}"]`)).toHaveCount(1);
  }
  await expect(page.locator('#board option[value="spider_king"]')).toHaveText('FYSETC Spider King');
});

test('the board step labels AWD the same way as the hardware page', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#next').click();
  await expect(page.locator('#step')).toContainText('AWD: toolhead board required');
  await page.selectOption('#board', 'octopus_max_ez');
  await expect(page.locator('#step')).toContainText('AWD: direct');
  await page.selectOption('#board', 'spider_king');
  await expect(page.locator('#step')).toContainText('AWD: direct');
  await expect(page.locator('#board option[value="spider_king"]')).toHaveText('FYSETC Spider King');
  await expect(page.locator('#board option[value="mellow_flyboard_407zg"]'))
    .toHaveText('Mellow Fly 9 (Flyboard FLY407ZG)');
  await page.selectOption('#board', 'leviathan_v1_2');
  await expect(page.locator('#step')).toContainText('AWD: not supported');
});

test('AWD on an eight-driver board waits for a toolhead board', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#printer', 'flying_gantry:awd:4');
  await page.locator('#next').click();
  await page.locator('#next').click();
  await expect(page.locator('#toolhead')).toBeVisible();
  await expect(page.locator('#step')).toContainText('Choose a toolhead board in step 3');

  await toReview(page);
  await expect(page.locator('#generate')).toBeDisabled();
  await expect(page.locator('#awd-requirement')).toContainText('Choose a toolhead board');

  await page.locator('#back').click();
  await page.locator('#back').click();
  await page.selectOption('#toolhead', 'btt_ebb_sb2209_usb');
  await toReview(page);
  await expect(page.locator('#generate')).toBeEnabled();
  await expect(page.locator('#step')).toContainText('AWD — toolhead board required');
});

test('AWD on a ten-driver board runs without a toolhead board', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#printer', 'flying_gantry:awd:4');
  await page.locator('#next').click();
  await page.selectOption('#board', 'octopus_max_ez');
  await expect(page.locator('#step')).toContainText('AWD: direct');
  await page.selectOption('#board', 'spider_king');
  await expect(page.locator('#step')).toContainText('AWD: direct');
  await toReview(page);
  await expect(page.locator('#generate')).toBeEnabled();
  await expect(page.locator('#step')).toContainText('AWD — direct');
});

test('a link with AWD on an unsupported board falls back to AB motors', async ({ page }) => {
  const payload = encodeURIComponent(JSON.stringify({
    v: 1,
    s: { printer: 'flying_gantry:awd:4', board: 'leviathan_v1_2' },
  }));
  await page.goto(`/index.html#s=${payload}`);
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#printer')).toHaveValue('flying_gantry:ab:4');
  await expect(page.locator('#printer option[value="flying_gantry:awd:4"]')).toHaveCount(0);
  await toReview(page);
  await expect(page.locator('#step')).toContainText('XY drive: AB motors');
});
