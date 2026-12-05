"""Toolhead wiring (cable bundle, CAN, USB) and the generated WIRING_AND_BOM.md plan."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

import generate
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import (
    render_firmware_md,
    render_printer_cfg,
    render_verify_md,
    render_wiring_md,
)

TODAY = "2026-12-04"


class ToolheadWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def selection(self, toolhead: str | None = None, connection: str | None = None):
        # Spider has no native CAN, so the CAN case has to mention an adapter.
        return self.catalog.resolve(
            "flying_gantry",
            None,
            "300",
            "spider",
            None,
            None,
            toolhead_id=toolhead,
            connection=connection,
        )

    def test_direct_wiring_needs_no_toolhead_board(self):
        selection = self.selection()
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.wiring, "direct")
        self.assertIn("Traditional wiring", firmware)
        self.assertIn("mainboard supplies the extruder driver", firmware)
        self.assertIn("cable bundle", verify)

    def test_can_wiring_documents_the_power_feed(self):
        selection = self.selection("btt_ebb36_42_can_v1_0", "can")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.wiring, "can")
        self.assertIn("CAN carries data only", firmware)
        self.assertIn("power feed", verify)

    def test_usb_wiring_documents_the_power_harness(self):
        selection = self.selection("btt_ebb36_gen2", "usb")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.wiring, "usb")
        self.assertIn("power harness", firmware)
        self.assertIn("USB data cable", verify)

    def test_manifest_records_the_wiring_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            direct = generate.write_bundle(self.selection(), Path(tmp) / "direct", "2026-12-03")
            usb = generate.write_bundle(
                self.selection("btt_ebb36_gen2", "usb"), Path(tmp) / "usb", "2026-12-03"
            )
        self.assertEqual(direct["selection"]["wiring"], "direct")
        self.assertEqual(usb["selection"]["wiring"], "usb")


class WiringPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def plan(self, toolhead="btt_ebb36_gen2", connection="can", board="octopus_v1_1", **kwargs):
        can_adapter_id = kwargs.pop("can_adapter_id", None)
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", board, None, None,
            toolhead, None, connection, can_adapter_id, **kwargs
        )
        return render_wiring_md(selection, TODAY)

    def test_ac_bed_gets_ssr_mains_parts_and_earth(self):
        text = self.plan(bed_power="ac")
        self.assertIn("### AC bed: mains silicone heater through an SSR", text)
        self.assertIn("750 W mains heater", text)
        self.assertIn("zero-cross type", text)
        self.assertIn("protective earth", text)
        self.assertIn("| At least 25 A", text)
        self.assertIn("| 10 A on the live conductor", text)
        self.assertIn("does not load the 24 V supply", text)
        self.assertIn("SSR `DC+`", text)
        self.assertNotIn("### DC bed", text)

    def test_ac_bed_parts_follow_the_chosen_mains(self):
        us = self.plan(bed_power="ac", mains="na_120_60")
        eu = self.plan(bed_power="ac", mains="eu_230_50")
        self.assertIn("On your 120 V / 60 Hz supply it draws 6.2 A", us)
        self.assertIn("| 10 A on the live conductor", us)
        self.assertIn("On your 230 V / 50 Hz supply it draws 3.3 A", eu)
        self.assertIn("| 5 A on the live conductor", eu)
        self.assertIn(
            "Mains supply: **230 V / 50 Hz — Europe, UK, Australia, most of Asia "
            "and Africa**",
            eu,
        )
        self.assertIn("It must accept your 230 V / 50 Hz supply", eu)
        self.assertIn("| At least 25 A at 230 V", eu)

    def test_unknown_mains_is_rejected(self):
        with self.assertRaises(ConfigError):
            self.plan(bed_power="ac", mains="mars_120")

    def test_psu_mains_fuse_and_circuit_follow_the_mains(self):
        us = self.plan(bed_power="ac", mains="na_120_60")
        self.assertIn("The supply draws about 2.5 A at 120 V / 60 Hz", us)
        self.assertIn("fit a 5 A inlet fuse or breaker", us)
        self.assertNotIn("over the 80 % rule", us)

        heavy = self.plan(
            bed_power="ac", bed_watts="1000", board="leviathan_v1_2",
            psu_voltage="48", mains="na_120_60",
        )
        self.assertIn("draw about 14.2 A on the mains", heavy)
        self.assertIn("over the 80 % rule for a 15 A branch at 120 V", heavy)

        heavy_eu = self.plan(
            bed_power="ac", bed_watts="1000", board="leviathan_v1_2",
            psu_voltage="48", mains="eu_230_50",
        )
        self.assertNotIn("over the 80 % rule", heavy_eu)

    def test_enclosed_build_keeps_the_80_percent_load_rule(self):
        open_frame = self.plan(bed_power="ac")
        enclosed = self.plan(bed_power="ac", enclosed=True)
        self.assertIn("At 80 % load", open_frame)
        self.assertNotIn("35 %", open_frame)
        self.assertNotIn("Enclosed:", open_frame)
        self.assertIn("At 80 % load", enclosed)
        self.assertNotIn("35 %", enclosed)
        self.assertIn("no chamber temperature was supplied", enclosed)
        self.assertIn("fit HT motors", enclosed)
        self.assertIn("rated for the chamber air temperature", enclosed)
        self.assertIn("not cleared for the chamber (temperature not set)", enclosed)
        self.assertNotIn("not cleared for", open_frame)
        # The enclosure must not change the recommended supply.
        self.assertIn("250 W at 24 V", open_frame)
        self.assertIn("250 W at 24 V", enclosed)

    def test_enclosed_warns_about_the_chamber_motors(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None, enclosed=True,
        )
        self.assertIn(
            "run inside the chamber",
            render_printer_cfg(selection, TODAY),
        )
        self.assertIn("HT", render_firmware_md(selection))
        awd = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_pro_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None, enclosed=True, xy_drive="awd",
        )
        self.assertIn(
            "run inside the chamber",
            render_printer_cfg(awd, TODAY),
        )

    def test_published_ambient_and_class_h_allowance_clear_the_warning(self):
        # LDO publishes Class H 180 °C but no ambient figure: the 60 °C
        # Class H engineering allowance covers 60 °C, not 61 °C.
        ldo = dict(
            motor_x="ldo_42sth48_2504ah",
            motor_y="ldo_42sth48_2504ah",
        )
        covered = self.plan(enclosed=True, chamber_temp="60", **ldo)
        self.assertNotIn("Enclosed:", covered)
        self.assertIn("HT motor for the 60 °C chamber", covered)
        self.assertIn("Class H allowance to 60 °C", covered)

        hot = self.plan(enclosed=True, chamber_temp="61", **ldo)
        self.assertIn("not covered by a published ambient rating", hot)
        self.assertIn("60 °C Class H allowance", hot)
        self.assertIn("Class H allowance to 60 °C", hot)

        # StepperOnline is rated -10 to 50 °C: 50 is covered, 60 is not.
        stepperonline = dict(
            motor_x="stepperonline_17hs19_2504s_h",
            motor_y="stepperonline_17hs19_2504s_h",
        )
        covered = self.plan(enclosed=True, chamber_temp="50", **stepperonline)
        self.assertNotIn("Enclosed:", covered)
        self.assertNotIn("not cleared", covered)
        self.assertIn("HT motor for the 50 °C chamber", covered)
        self.assertIn("published ambient -10 to 50 °C", covered)

        hot = self.plan(enclosed=True, chamber_temp="60", **stepperonline)
        self.assertIn("not covered by a published ambient rating", hot)
        self.assertIn("published ambient -10 to 50 °C", hot)
        self.assertNotIn("Class H allowance to", hot)

        cold = self.plan(enclosed=True, chamber_temp="-20", **stepperonline)
        self.assertIn("not covered by a published ambient rating", cold)

        missing = self.plan(enclosed=True, **stepperonline)
        self.assertIn("no chamber temperature was supplied", missing)

        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None, enclosed=True,
            chamber_temp="60", **stepperonline,
        )
        self.assertIn("chamber 60 °C", render_printer_cfg(selection, TODAY))
        cleared = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None, enclosed=True,
            chamber_temp="50", **stepperonline,
        )
        self.assertNotIn("chamber 50 °C", render_printer_cfg(cleared, TODAY))

    def test_siboor_class_h_uses_the_60_c_allowance(self):
        siboor = dict(
            motor_x="siboor_42sth48_2504_h",
            motor_y="siboor_42sth48_2504_h",
        )
        covered = self.plan(enclosed=True, chamber_temp="60", **siboor)
        self.assertNotIn("Enclosed:", covered)
        self.assertIn("HT motor for the 60 °C chamber", covered)
        self.assertIn("Class H 185 °C", covered)
        self.assertIn("no published ambient", covered)
        self.assertIn("Class H allowance to 60 °C", covered)

        hot = self.plan(enclosed=True, chamber_temp="61", **siboor)
        self.assertIn("not covered by a published ambient rating", hot)
        self.assertIn("Class H allowance to 60 °C", hot)

    def test_published_ambient_above_50_covers_a_hotter_chamber(self):
        # Phytron's 42 mm ZSS is rated -30 to +80 °C, not just Class H insulation.
        phytron = dict(
            motor_x="phytron_zss_43_200_25",
            motor_y="phytron_zss_43_200_25",
        )
        covered = self.plan(enclosed=True, chamber_temp="80", **phytron)
        self.assertNotIn("Enclosed:", covered)
        self.assertIn("HT motor for the 80 °C chamber", covered)
        self.assertIn("published ambient -30 to 80 °C", covered)
        self.assertIn("Class F 155 °C", covered)

        hot = self.plan(enclosed=True, chamber_temp="81", **phytron)
        self.assertIn("not covered by a published ambient rating", hot)
        self.assertIn("published ambient -30 to 80 °C", hot)

    def test_motors_outside_the_heated_chamber_skip_the_chamber_check(self):
        text = self.plan(
            enclosed=True,
            chamber_temp="60",
            xy_motor_mount="outside",
            motor_x="stepperonline_17hs19_2504s_h",
            motor_y="stepperonline_17hs19_2504s_h",
        )
        self.assertNotIn("not cleared", text)
        self.assertIn("Enclosed: the X/Y motors are mounted outside", text)
        self.assertIn("measure the air at each motor", text)

        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None, enclosed=True,
            chamber_temp="60", xy_motor_mount="outside",
        )
        verify = render_verify_md(selection)
        self.assertIn("measure the air at the X/Y", verify)
        self.assertNotIn("run inside the chamber", render_printer_cfg(selection, TODAY))

    def test_xy_motor_mount_validation(self):
        with self.assertRaises(ConfigError):
            self.plan(enclosed=True, xy_motor_mount="elsewhere")
        with self.assertRaises(ConfigError):
            self.plan(xy_motor_mount="outside")

    def test_chamber_temperature_validation(self):
        with self.assertRaises(ConfigError):
            self.plan(chamber_temp="60")
        for bad in ("-21", "101", "warm"):
            with self.subTest(chamber_temp=bad):
                with self.assertRaises(ConfigError):
                    self.plan(enclosed=True, chamber_temp=bad)

    def test_build_variables_reach_printer_cfg(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None,
            bed_thermistor="semitec_104gt", xy_pulley="16", filament="2.85",
        )
        config = render_printer_cfg(selection, TODAY)
        bed_section = config.split("[heater_bed]", 1)[1].split("[", 1)[0]
        self.assertIn("sensor_type: ATC Semitec 104GT-2", bed_section)
        self.assertIn("filament_diameter: 2.850", config)
        self.assertIn("rotation_distance: 32", config)
        default = self.catalog.resolve(
            "flying_gantry", "r2_d", "350", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can", None,
        )
        default_config = render_printer_cfg(default, TODAY)
        default_bed = default_config.split("[heater_bed]", 1)[1].split("[", 1)[0]
        self.assertIn("REPLACE_WITH_YOUR_THERMISTOR", default_bed)
        self.assertIn("filament_diameter: 1.750", default_config)
        self.assertIn("rotation_distance: 40", default_config)

    def test_build_variable_validation(self):
        for bad in ({"xy_pulley": "18"}, {"filament": "3"},
                    {"bed_thermistor": "pt100"}):
            with self.assertRaises(ConfigError):
                self.plan(**bad)

    def test_dc_bed_gets_current_fuse_wire_and_psu_note(self):
        text = self.plan(bed_power="dc")
        self.assertIn("### DC bed: 24 V heater through the BED output", text)
        self.assertIn("490 W 24 V heater and draws 20.4 A", text)
        self.assertIn("| 30 A on the positive lead", text)
        self.assertIn("10 AWG minimum for the 30 A fuse", text)
        self.assertIn("Required: the bed draws 490 W at 24 V (20.4 A)", text)
        self.assertIn("external MOSFET or SSR rated for at least 30 A", text)
        self.assertIn("own supply of at least 612 W", text)
        self.assertIn("run the rest on 250 W (10.4 A)", text)
        self.assertIn("bundled-harness ampacities", text)
        self.assertIn("BED-", text)

    def test_ac_bed_is_left_out_of_the_psu_budget(self):
        text = self.plan(bed_power="ac")
        self.assertIn("| Bed heater | 0 | on mains, not on the 24 V supply |", text)
        total = re.search(r"\| \*\*At 80 % load\*\* \| \*\*(\d+)\*\*", text)
        self.assertIsNotNone(total)
        self.assertGreaterEqual(int(total.group(1)), 100)
        self.assertIn(f"at least {_psu_from(text)} W", text)

    def test_dc_bed_counts_in_the_psu_budget(self):
        text = self.plan(bed_power="dc")
        self.assertIn("| Bed heater | 490 | 20.4 A at 24 V |", text)
        self.assertIn("| **Total** | **687** |", text)
        self.assertIn("**1000 W at 24 V (41.7 A)**", text)

    def test_psu_wiring_is_sized_from_the_budget(self):
        text = self.plan(bed_power="ac")
        self.assertIn("at least 250 W (10.4 A) continuous", text)
        self.assertIn("**24 V and PSU wiring**", text)
        self.assertIn("main fuse or breaker of 13 A", text)
        self.assertIn("14 AWG minimum for the 13 A fuse", text)
        self.assertIn("Fused branches from the block", text)
        self.assertIn("The PSU's mains input needs its own fuse or switch", text)
        dc = self.plan(bed_power="dc")
        self.assertIn("main fuse or breaker of 50 A", dc)
        self.assertIn("6 AWG minimum for the 50 A fuse", dc)

    def test_hotend_wattage_moves_the_psu_size(self):
        small = self.plan(bed_power="ac", hotend_watts="50")
        large = self.plan(bed_power="ac", hotend_watts="300")
        self.assertIn("at least 250 W", small)
        self.assertIn("at least 500 W", large)
        self.assertIn("| Hotend heater | 300 |", large)

    def test_non_native_board_uses_the_usb_can_adapter(self):
        text = self.plan(board="spider", can_adapter_id="btt_u2c_v2_1")
        self.assertIn("bridges to CAN", text)
        self.assertIn("U2C V2.1", text)
        self.assertIn("USB: Klipper host → adapter", text)
        self.assertIn("CANH / CANL: adapter → toolhead board", text)

    def test_native_can_board_reports_the_adapter_as_optional(self):
        text = self.plan(can_adapter_id="btt_u2c_v2_1")
        self.assertIn("native CAN bus, so no USB adapter is needed", text)
        self.assertIn("is optional here", text)
        self.assertIn("mainboard CAN header → toolhead board", text)

    def test_usb_connection_gets_data_and_a_power_harness(self):
        text = self.plan(connection="usb")
        self.assertIn("USB data plus a power harness", text)
        self.assertIn("24 V supply → toolhead `+24 V / GND`", text)
        self.assertIn("ls /dev/serial/by-id/", text)

    def test_direct_wiring_lists_the_mainboard_pins(self):
        text = self.plan(toolhead=None, connection=None)
        self.assertIn("direct to the mainboard", text)
        self.assertIn("| Extruder motor | step `PE2`", text)
        self.assertIn("| Hotend heater | `PA2`", text)
        self.assertIn("cable bundle", text)

    def test_toolhead_components_and_pins_are_listed(self):
        text = self.plan(probe_id="bltouch")
        self.assertIn("BigTreeTech EBB36 GEN2", text)
        self.assertIn("| Extruder motor | step `PB14`", text)
        self.assertIn("| Extruder thermistor | `PA3`", text)
        self.assertIn("| Part-cooling fan | `PD3`", text)
        self.assertIn("lis2dw CS", text)
        self.assertIn("| Toolhead 24 V | `+24 V / GND`", text)

    def test_bad_power_values_are_rejected(self):
        with self.assertRaises(ConfigError):
            self.plan(bed_power="240v")
        with self.assertRaises(ConfigError):
            self.plan(bed_watts="4000")
        with self.assertRaises(ConfigError):
            self.plan(hotend_watts="600")

    def test_custom_bed_wattage_comes_from_its_area(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "400", "octopus_v1_1", None, None
        )
        self.assertEqual(selection.bed_watts, "640")
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "400", "octopus_v1_1", None, None,
            bed_power="ac"
        )
        self.assertEqual(selection.bed_watts, "960")

    def test_generated_bundle_contains_the_wiring_plan(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            "btt_ebb36_gen2", None, "can"
        )
        with tempfile.TemporaryDirectory() as tmp:
            generate.write_bundle(selection, Path(tmp) / "bundle", TODAY)
            wiring = (Path(tmp) / "bundle" / "WIRING_AND_BOM.md").read_text(encoding="utf-8")
        self.assertIn("# Wiring and BOM:", wiring)
        self.assertIn("## 4. Mainboard connections", wiring)
        self.assertIn("## 6. Bill of materials", wiring)
        self.assertIn("## 7. Before applying power", wiring)

    def test_bom_lists_chosen_and_needed_parts(self):
        text = self.plan(bed_power="ac", probe_id="bltouch")
        self.assertIn("## 6. Bill of materials", text)
        self.assertIn("| Mainboard: BigTreeTech Octopus V1.1 | 1 | chosen |", text)
        self.assertIn("Toolhead board: BigTreeTech EBB36 GEN2", text)
        self.assertIn("Bed heater: 750 W, AC", text)
        self.assertIn("SSR, heatsink and thermal fuse", text)
        self.assertIn("| 24 V PSU: 250 W | 1 | needed |", text)
        self.assertIn("Klipper host", text)

    def test_dc_bed_bom_includes_bed_fuse_and_wire(self):
        text = self.plan(bed_power="dc")
        self.assertIn("Bed heater: 490 W, 24 V DC", text)
        self.assertIn("Bed fuse, wire and connector", text)
        self.assertIn("30 A fuse, 10 AWG", text)
        self.assertIn("External bed MOSFET or SSR", text)
        self.assertIn("Bed thermal fuse", text)

    def test_48v_uses_the_board_hv_drivers_and_keeps_the_rest_on_24v(self):
        text = self.plan(board="leviathan_v1_2", psu_voltage="48", bed_power="ac")
        self.assertIn("## 3. Power supplies", text)
        self.assertIn("### 24 V rail", text)
        self.assertIn("### 48 V driver rail", text)
        self.assertIn("The X and Y steppers run from a 48 V driver supply", text)
        self.assertIn("| 5 stepper motors | 35 |", text)
        self.assertIn("| 2 stepper motors | 14 |", text)
        self.assertIn("**200 W at 48 V (4.2 A)**", text)
        self.assertIn("`printer.cfg` configures TMC5160 for the X, Y sockets", text)
        self.assertIn("must not go in an HV socket", text)
        self.assertIn("Bond the 48 V supply's 0 V output", text)
        self.assertNotIn("Use steppers rated for 48 V", text)
        self.assertIn("Never feed 48 V into VIN", text)
        self.assertIn("| 48 V PSU: 200 W | 1 | needed |", text)
        self.assertNotIn("24 V supply ── mainboard ── X/Y/Z motors", text)

    def test_partial_hv_board_names_the_hv_sockets(self):
        text = self.plan(board="leviathan_v1_2", psu_voltage="48")
        self.assertIn(
            "| 5 stepper motors | 35 | the non-HV drivers and the toolhead's "
            "extruder driver stay on 24 V |",
            text,
        )
        self.assertIn("| 2 stepper motors | 14 |", text)
        self.assertIn("The bundle puts 48 V on the X, Y sockets only", text)
        self.assertIn("Board note: Only the two TMC5160 sockets take 48 V", text)

    def test_48v_follows_the_board_version(self):
        def plan(variant: str) -> str:
            selection = self.catalog.resolve(
                "flying_gantry", "r2_d", "350", "spider", variant, None,
                None, None, None, None, psu_voltage="48",
            )
            return render_wiring_md(selection, TODAY)

        # Spider 1.0/1.1 has no 60 V socket; 2.2 does, on X and Y.
        with self.assertRaises(ConfigError) as caught:
            plan("v1_1")
        self.assertIn("no recorded 48 V driver input", str(caught.exception))
        text = plan("v2_2")
        self.assertIn("The bundle puts 48 V on the X, Y sockets only", text)

    def test_48v_is_rejected_without_a_recorded_hv_driver_input(self):
        with self.assertRaises(ConfigError) as caught:
            self.plan(board="octopus_v1_1", psu_voltage="48")
        self.assertIn("no recorded 48 V driver input", str(caught.exception))
        text = self.plan(board="kraken", psu_voltage="48")
        self.assertIn("The X, Y, Z1, Z2, Z3 and Z4 steppers run from a 48 V", text)
        self.assertIn("onboard 48 V drivers run from the HV rail", text)

    def test_48v_maps_hv_driver_pins_per_board(self):
        def config(board: str, variant: str | None = None) -> str:
            selection = self.catalog.resolve(
                "flying_gantry", "r2_d", "350", board, variant, None,
                "btt_ebb36_gen2", None, "can", None, psu_voltage="48",
            )
            return render_printer_cfg(selection, TODAY)

        octopus = config("octopus_pro_v1_1")
        self.assertIn(
            "[tmc5160 stepper_x]\nspi_bus: spi1_PA6_PA7_PA5\ncs_pin: PC4", octopus
        )
        self.assertIn(
            "[tmc5160 stepper_z1]\nspi_bus: spi1_PA6_PA7_PA5\ncs_pin: PC7", octopus
        )
        manta = config("manta_m8p_v1_1")
        self.assertIn(
            "[tmc5160 stepper_x]\ncs_pin: PC10\nspi_software_miso_pin: PA6\n"
            "spi_software_mosi_pin: PA7\nspi_software_sclk_pin: PA5",
            manta,
        )
        manta_v2 = config("manta_m8p_v2_0")
        self.assertIn(
            "[tmc5160 stepper_y]\nspi_bus: spi1_PA6_PA7_PA5\ncs_pin: PE3", manta_v2
        )
        ez = config("octopus_max_ez")
        self.assertIn(
            "[tmc5160 stepper_x]\nspi_bus: spi4_PE13_PE14_PE12\ncs_pin: PG14", ez
        )
        super8 = config("mellow_super8")
        self.assertIn(
            "[tmc5160 stepper_z3]\nspi_bus: spi3_PB5_PB4_PB3\ncs_pin: PG2", super8
        )
        spider = config("spider", "v2_2")
        self.assertIn(
            "[tmc5160 stepper_y]\ncs_pin: PE15\nspi_software_miso_pin: PE13\n"
            "spi_software_mosi_pin: PE14\nspi_software_sclk_pin: PE12",
            spider,
        )
        # Only X and Y are 48 V sockets on the Spider; the rest keep 24 V drivers.
        self.assertIn("[tmc2209 stepper_z]\nuart_pin: PD10", spider)
        spider_v3 = config("spider_v3_0")
        self.assertIn(
            "[tmc5160 stepper_x]\ncs_pin: PE7\nspi_software_miso_pin: PE13\n"
            "spi_software_mosi_pin: PE14\nspi_software_sclk_pin: PE12",
            spider_v3,
        )
        # M1 and M2 are the only 60 V sockets, so Z stays on its TMC2209.
        self.assertIn("[tmc2209 stepper_z]\nuart_pin: PD10", spider_v3)
        king = config("spider_king")
        self.assertIn(
            "[tmc5160 stepper_x]\ncs_pin: PD2\nspi_software_miso_pin: PE13\n"
            "spi_software_mosi_pin: PE14\nspi_software_sclk_pin: PE12",
            king,
        )
        # Z sits on a 35 V socket, so it keeps its TMC2209.
        self.assertIn("[tmc2209 stepper_z]\nuart_pin: PC14", king)
        hv_super8 = config("mellow_super8_hv")
        self.assertIn(
            "[tmc5160 stepper_z3]\nspi_bus: spi3_PB5_PB4_PB3\ncs_pin: PG2",
            hv_super8,
        )

    def test_a_bed_within_the_board_rating_needs_no_mosfet(self):
        text = self.plan(board="octopus_pro_v1_1", bed_power="dc", bed_watts="200")
        self.assertIn(
            "Not needed: the bed draws 200 W at 24 V (8.3 A), within the board's "
            "240 W (10 A at 24 V) BED output",
            text,
        )
        self.assertNotIn("External bed MOSFET or SSR", text)

    def test_bed_requirements_use_wattage_and_voltage(self):
        oversized = self.plan(board="octopus_pro_v1_1", bed_power="dc")
        self.assertIn(
            "the bed draws 490 W at 24 V (20.4 A), above the board's 240 W "
            "(10 A at 24 V) BED output",
            oversized,
        )
        self.assertIn("External bed MOSFET or SSR", oversized)
        known = self.plan(board="mellow_super8", bed_power="dc")
        self.assertIn("the board's 360 W (15 A at 24 V) BED output", known)
        small = self.plan(board="mellow_flyboard_407zg", bed_power="dc")
        self.assertIn("the board's 144 W (6 A at 24 V) BED output", small)

    def test_undocumented_bed_output_uses_a_stated_threshold(self):
        text = self.plan(board="spider", bed_power="dc")
        self.assertIn("the board's rating is not recorded", text)
        self.assertIn("240 W (10 A at 24 V)", text)

    def test_bom_lists_per_motor_driver_types(self):
        text = self.plan(board="leviathan_v1_2")
        self.assertIn("TMC2209 drivers, UART; X=TMC5160, Y=TMC5160", text)

    def test_48v_is_rejected_without_a_driver_hv_input(self):
        with self.assertRaises(ConfigError):
            self.plan(board="mellow_flyboard_407zg", psu_voltage="48")
        with self.assertRaises(ConfigError):
            self.plan(board="octopus_v1_1", psu_voltage="48")
        with self.assertRaises(ConfigError):
            self.plan(psu_voltage="36")


def _psu_from(text: str) -> int:
    match = re.search(r"\*\*(\d+) W at 24 V", text)
    assert match, text
    return int(match.group(1))


if __name__ == "__main__":
    unittest.main()
