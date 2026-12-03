from pathlib import Path

def patch(path, pairs):
    p = Path(path)
    text = p.read_text(encoding="utf-8", newline="")
    nl = "\r\n" if "\r\n" in text else "\n"
    for old, new in pairs:
        old_n, new_n = old.replace("\n", nl), new.replace("\n", nl)
        assert text.count(old_n) == 1, (path, old[:60], text.count(old_n))
        text = text.replace(old_n, new_n)
    p.write_text(text, encoding="utf-8", newline="")

patch("generate.py", [
    (
        '    parser.add_argument(\n        "--z-motors",\n',
        '    parser.add_argument(\n'
        '        "--xy-drive",\n'
        '        choices=("ab", "awd"),\n'
        '        help="XY motors: ab (two) or awd (four, generic_cartesian kinematics)",\n'
        '    )\n'
        '    parser.add_argument(\n        "--z-motors",\n',
    ),
    (
        '            "bed_mm": selection.bed,\n            "z_motors": selection.z_motors,\n',
        '            "bed_mm": selection.bed,\n'
        '            "z_motors": selection.z_motors,\n'
        '            "xy_drive": selection.xy_drive,\n',
    ),
    (
        '        z_motors=args.z_motors,\n    )\n',
        '        z_motors=args.z_motors,\n        xy_drive=args.xy_drive,\n    )\n',
    ),
    (
        '        z_motors=selection.get("z_motors"),\n    )\n',
        '        z_motors=selection.get("z_motors"),\n        xy_drive=selection.get("xy_drive"),\n    )\n',
    ),
])

patch("docs/app.js", [
    # one dropdown: every gantry/XY/Z combination as a single choice id
    (
        "const state = {\n  printer: '', bed: '300', z_motors: '3',\n",
        "function printerChoices() {\n"
        "  return data.printers.flatMap((printer) =>\n"
        "    (printer.xy_drives || [{ id: 'ab', label: 'AB motors - two XY drivers' }])\n"
        "      .flatMap((drive) => (printer.z_motor_options || [printer.z_motors]).map((z) => ({\n"
        "        id: `${printer.id}:${drive.id}:${z}`,\n"
        "        printer: printer.id,\n"
        "        drive: drive.id,\n"
        "        z,\n"
        "        label: `${printer.id === 'flying_gantry' ? 'Flying gantry' : 'Fixed gantry, moving bed'}`\n"
        "          + ` - ${drive.id.toUpperCase()}${drive.id === 'awd' ? ' (4 XY motors)' : ''}`\n"
        "          + `, ${z} Z motors`,\n"
        "      }))));\n"
        "}\n"
        "\n"
        "function printerChoice(id) {\n"
        "  const choices = printerChoices();\n"
        "  const found = choices.find((choice) => choice.id === id);\n"
        "  if (found) return found;\n"
        "  const byPrinter = choices.find((choice) => choice.printer === id);\n"
        "  return byPrinter || choices[0];\n"
        "}\n"
        "\n"
        "const state = {\n  printer: '', bed: '300',\n",
    ),
    (
        "  state.printer = pick(data.printers, state.printer, data.printers[0].id);\n"
        "  if (!['2', '3'].includes(state.z_motors)) state.z_motors = '3';\n",
        "  state.printer = printerChoice(state.printer).id;\n",
    ),
    (
        "  const familyOptions = data.printers.map((p) => [p.id,\n"
        "    p.id === 'flying_gantry'\n"
        "      ? 'Flying gantry - bed stays still'\n"
        "      : 'Moving bed - bed moves up and down']);\n",
        "  const familyOptions = printerChoices().map((choice) => [choice.id, choice.label]);\n",
    ),
    (
        "      ${select('printer', 'Which kind of printer do you have?', familyOptions, state.printer)}\n"
        "      ${select('bed', 'How big is the bed?', bedOptions, isPreset ? state.bed : 'custom')}\n"
        "      ${isPreset ? '' : text('custom_bed_size', 'Bed size in mm', state.bed || '', 'Enter the length of one side.')}\n"
        "      ${state.printer === 'moving_bed' ? select('z_motors', 'How many Z motors lift the bed?', [['3', '3 - one per corner (Z_TILT)'], ['2', '2 - centre left and right']], state.z_motors)\n"
        "        + '<p class=\"hint\">Two motors still mesh the bed; Z_TILT levels left/right only, so tram front/back by hand. Four drivers are enough with a toolhead board.</p>' : ''}\n",
        "      ${select('printer', 'Which kind of printer do you have?', familyOptions, state.printer)}\n"
        "      <p class=\"hint\">AWD uses four XY motors through Klipper's generic Cartesian kinematics and needs four XY driver slots; nine-driver boards provide them.</p>\n"
        "      ${select('bed', 'How big is the bed?', bedOptions, isPreset ? state.bed : 'custom')}\n"
        "      ${isPreset ? '' : text('custom_bed_size', 'Bed size in mm', state.bed || '', 'Enter the length of one side.')}\n",
    ),
    (
        "  bind('printer', 'printer');\n  if (state.printer === 'moving_bed') bind('z_motors', 'z_motors');\n",
        "  bind('printer', 'printer');\n",
    ),
    (
        "    'Printer': state.printer,\n    'Bed': state.bed,\n"
        "    'Z motors': state.printer === 'moving_bed' ? (state.z_motors === '2' ? '2 (centre left/right)' : '3') : '4',\n",
        "    'Printer': printerChoice(state.printer).label,\n    'Bed': state.bed,\n",
    ),
    (
        "  const args = [\n    '--printer', state.printer,\n    '--bed', state.bed,\n",
        "  const choice = printerChoice(state.printer);\n"
        "  const printerDefaults = data.printers.find((p) => p.id === choice.printer);\n"
        "  const args = [\n    '--printer', choice.printer,\n    '--bed', state.bed,\n",
    ),
    (
        "  add('--build-z', state.build_z);\n"
        "  if (state.printer === 'moving_bed' && state.z_motors === '2') args.push('--z-motors', '2');\n",
        "  add('--build-z', state.build_z);\n"
        "  if (choice.drive !== 'ab') args.push('--xy-drive', choice.drive);\n"
        "  if (String(choice.z) !== String((printerDefaults || {}).z_motors)) {\n"
        "    args.push('--z-motors', String(choice.z));\n"
        "  }\n",
    ),
])
print("cli and form patched")
