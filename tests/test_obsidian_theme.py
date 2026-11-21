"""Tests for the Obsidian theme `theme_manager.py` writes.

Run from the repository root:  python3 -m unittest discover -s tests -v

Everything runs against a scratch XDG tree set before the module is imported
(its paths are fixed at import). `obsidian` and `magick` are stubs on a
private PATH, vaults are folders under the scratch tree, and `Popen` is
mocked, so nothing under the real home is read or written and no process is
left sleeping.
"""

import atexit
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

SCRATCH = tempfile.mkdtemp(prefix="impasto-obsidian-test-")
atexit.register(shutil.rmtree, SCRATCH, ignore_errors=True)
# Unless another test module imported theme_manager first, whose paths then stand.
if "theme_manager" not in sys.modules:
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "config"),
                             ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        os.environ[variable] = os.path.join(SCRATCH, folder)
    os.environ["HOME"] = SCRATCH
os.environ.pop("IMPASTO_THEME_TARGETS", None)

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "home", ".config",
                       "quickshell", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))
import theme_manager  # noqa: E402

# Catppuccin Mocha (dark) and Latte (light), as theme/Palettes.qml has them.
MOCHA = {
    "background": "#1e1e2e", "surface": "#181825", "surfaceHover": "#313244",
    "border": "#45475a", "text": "#cdd6f4", "textMuted": "#a6adc8",
    "accent": "#89b4fa", "accentHover": "#b4befe", "accentText": "#11111b",
    "red": "#f38ba8", "green": "#a6e3a1", "yellow": "#f9e2af", "blue": "#89b4fa",
}
LATTE = {
    "background": "#eff1f5", "surface": "#e6e9ef", "surfaceHover": "#ccd0da",
    "border": "#bcc0cc", "text": "#4c4f69", "textMuted": "#6c6f85",
    "accent": "#1e66f5", "accentHover": "#04a5e5", "accentText": "#eff1f5",
    "red": "#d20f39", "green": "#40a02b", "yellow": "#df8e1d", "blue": "#1e66f5",
}
OPTIONS = {"fontFamily": "Inter, Cantarell, sans-serif", "fontMono": "JetBrainsMono Nerd Font Mono, monospace",
           "obsidianGround": "glass", "windowShadow": False, "obsidianSkippedVaults": []}
IMAGE = "QUJD"  # base64 of "ABC"; the CSS only embeds it


def setUpModule():
    # Refuse to run against anything but a scratch tree: the paths were fixed
    # at import, by whichever test module imported theme_manager first.
    for path in (theme_manager.STATE_DIR, theme_manager.OBSIDIAN_CONFIG_FILE,
                 theme_manager.OBSIDIAN_GLASS_DIR):
        assert path.startswith(tempfile.gettempdir()), f"not a scratch path: {path}"


def variable(css, name):
    """The value of a `--name: value;` declaration in a generated theme."""
    return re.search(rf"--{re.escape(name)}: ([^;]+);", css).group(1)


class ObsidianCase(unittest.TestCase):
    """A scratch Obsidian: a PATH with stubs, a config file and no state."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="case-", dir=SCRATCH)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        quiet = mock.patch.object(sys, "stderr", io.StringIO())
        quiet.start()
        self.addCleanup(quiet.stop)
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        self.stub("obsidian", "exit 0")
        # magick: write something where `jpg:<path>` says; print no swatches.
        self.stub("magick", 'for last; do :; done\n'
                            'case "$last" in jpg:*) printf JPEG > "${last#jpg:}";; esac')
        patcher = mock.patch.dict(os.environ, {"PATH": self.bin})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("IMPASTO_THEME_TARGETS", None)

        for path in (theme_manager.STATE_DIR, theme_manager.OBSIDIAN_GLASS_DIR,
                     os.path.dirname(theme_manager.OBSIDIAN_CONFIG_FILE)):
            shutil.rmtree(path, ignore_errors=True)
        # Never start or stop a real process.
        self.real_touch_later = theme_manager.touch_later
        touch = mock.patch.object(theme_manager, "touch_later")
        self.touch = touch.start()
        self.addCleanup(touch.stop)
        stopper = mock.patch.object(theme_manager, "stop_motion")
        stopper.start()
        self.addCleanup(stopper.stop)

        self.wallpaper = os.path.join(self.root, "wall.png")
        with open(self.wallpaper, "wb") as handle:
            handle.write(b"PNG")
        theme_manager.ensure_state_dir()
        theme_manager.save_state({"activeTheme": "mocha", "currentWallpaper": self.wallpaper})

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"#!/bin/sh\n{body}\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def make_vault(self, name, appearance=None):
        """A vault folder; `appearance` is written as is (a dict, or raw text)."""
        vault = os.path.join(self.root, name)
        os.makedirs(os.path.join(vault, ".obsidian"))
        if appearance is not None:
            text = appearance if isinstance(appearance, str) else json.dumps(appearance)
            with open(os.path.join(vault, ".obsidian", "appearance.json"), "w") as handle:
                handle.write(text)
        return os.path.realpath(vault)

    def register(self, *vaults, raw=None):
        """Write obsidian.json listing these vaults, or `raw` instead."""
        path = theme_manager.OBSIDIAN_CONFIG_FILE
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(raw if raw is not None else json.dumps(
                {"vaults": {f"id{index}": {"path": vault, "ts": 1}
                            for index, vault in enumerate(vaults)}}))

    def read_text(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as handle:
            return handle.read()

    def appearance(self, vault):
        with open(os.path.join(vault, ".obsidian", "appearance.json"), encoding="utf-8") as handle:
            return json.load(handle)

    def set_appearance(self, vault, data):
        with open(os.path.join(vault, ".obsidian", "appearance.json"), "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def theme_dir(self, vault):
        return os.path.join(vault, ".obsidian", "themes", "Impasto")

    def records(self):
        with open(theme_manager.OBSIDIAN_RECORD_FILE, encoding="utf-8") as handle:
            return json.load(handle)

    def reconcile(self, colors=MOCHA, **changes):
        theme_manager.reconcile_obsidian(colors, {**OPTIONS, **changes})

    def set_targets(self, targets):
        os.environ["IMPASTO_THEME_TARGETS"] = json.dumps(targets)
        self.addCleanup(os.environ.pop, "IMPASTO_THEME_TARGETS", None)


class VaultDiscovery(ObsidianCase):
    def test_a_missing_file_is_no_vaults(self):
        self.assertEqual(theme_manager.obsidian_vaults(), [])

    def test_bad_json_and_wrong_shapes_are_no_vaults(self):
        for raw in ("{not json", "[]", '{"vaults": []}', '{"vaults": {"a": 3}}'):
            self.register(raw=raw)
            self.assertEqual(theme_manager.obsidian_vaults(), [], raw)

    def test_a_vault_whose_folder_is_gone_is_dropped(self):
        kept = self.make_vault("kept")
        self.register(kept, os.path.join(self.root, "gone"))
        self.assertEqual(theme_manager.obsidian_vaults(), [{"path": kept, "name": "kept"}])

    def test_two_paths_to_one_folder_are_one_vault(self):
        real = self.make_vault("real")
        link = os.path.join(self.root, "link")
        os.symlink(real, link)
        self.register(link, real)
        self.assertEqual(theme_manager.obsidian_vaults(), [{"path": real, "name": "real"}])

    def test_without_obsidian_on_path_there_are_none(self):
        self.register(self.make_vault("vault"))
        os.remove(os.path.join(self.bin, "obsidian"))
        self.assertEqual(theme_manager.obsidian_vaults(), [])

    def test_the_action_prints_the_list(self):
        vault = self.make_vault("vault")
        self.register(vault)
        with mock.patch.object(sys, "argv", ["theme_manager.py", "list-obsidian-vaults"]), \
                redirect_stdout(io.StringIO()) as output:
            theme_manager.main()
        self.assertEqual(json.loads(output.getvalue()), [{"path": vault, "name": "vault"}])


class BuildObsidianCss(unittest.TestCase):
    def build(self, colors=MOCHA, image=IMAGE, **options):
        return theme_manager.build_obsidian_css(
            colors, theme_manager.normalize_obsidian_options({**OPTIONS, **options}), image)

    def test_the_colours_sit_on_both_mode_classes(self):
        css = self.build()
        self.assertRegex(css, r"(?m)^\.theme-dark,\n\.theme-light \{")
        self.assertEqual(variable(css, "interactive-accent"), MOCHA["accent"])

    def test_color_scheme_follows_the_ground_not_the_obsidian_mode(self):
        self.assertIn("color-scheme: dark;", self.build(MOCHA))
        self.assertIn("color-scheme: light;", self.build(LATTE))

    def test_the_fonts_are_the_shells(self):
        css = self.build(fontFamily="Inter, SF Pro Text, sans-serif", fontMono="Fira Code, monospace")
        self.assertEqual(variable(css, "font-interface-theme"), "Inter, 'SF Pro Text', sans-serif")
        self.assertEqual(variable(css, "font-text-theme"), "Inter, 'SF Pro Text', sans-serif")
        self.assertEqual(variable(css, "font-monospace-theme"), "'Fira Code', monospace")

    def test_a_font_name_cannot_close_the_rule(self):
        css = self.build(fontFamily='Inter; } body { display: none')
        self.assertNotIn("display: none;", css)
        self.assertEqual(css.count("{"), css.count("}"))

    def test_text_meets_the_contrast_floor_on_every_ground(self):
        for palette in (MOCHA, LATTE):
            css = self.build(palette)
            text = variable(css, "text-normal")
            for ground in ("background-secondary", "background-primary", "background-modifier-hover"):
                contrast = theme_manager.contrast_on_terminal(text, variable(css, ground))
                self.assertGreaterEqual(contrast, theme_manager.MIN_CONTRAST - 0.01,
                                        f"{ground} in {palette['background']}")

    def test_classic_and_a_missing_picture_are_solid(self):
        self.assertNotIn("data:", self.build(obsidianGround="classic"))
        self.assertNotIn("data:", self.build(image=""))

    def test_glass_and_liquid_carry_the_picture_and_their_own_veil(self):
        glass = self.build(obsidianGround="glass")
        liquid = self.build(obsidianGround="liquid")
        for css in (glass, liquid):
            self.assertIn(f'url("data:image/jpeg;base64,{IMAGE}")', css)
        self.assertRegex(glass, r"\.app-container \{\n  background-color: rgba\([^)]*, 0\.9\)")
        self.assertRegex(liquid, r"\.app-container \{\n  background-color: rgba\([^)]*, 0\.72\)")

    def test_an_unknown_ground_is_glass(self):
        self.assertIn("data:image/jpeg", self.build(obsidianGround="plaid"))
        self.assertEqual(theme_manager.normalize_obsidian_options({})["ground"], "glass")

    def test_the_popover_shadow_needs_window_shadow(self):
        self.assertNotIn("0 0 14px", self.build(windowShadow=False))
        self.assertIn("0 0 14px rgba(0, 0, 0, 0.5)", self.build(windowShadow=True))

    def test_the_header_says_written_by_impasto(self):
        self.assertTrue(self.build().startswith("/* Written by impasto"))


class WriteTheme(ObsidianCase):
    def test_the_folder_holds_a_theme_named_as_the_folder(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile()
        manifest = json.loads(self.read_text(self.theme_dir(vault), "manifest.json"))
        self.assertEqual(manifest["name"], os.path.basename(self.theme_dir(vault)))
        for key in ("version", "minAppVersion", "author"):
            self.assertIn(key, manifest)
        css = self.read_text(self.theme_dir(vault), "theme.css")
        self.assertIn("data:image/jpeg;base64,", css)

    def test_unchanged_bytes_are_not_rewritten(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile()
        css_file = os.path.join(self.theme_dir(vault), "theme.css")
        before = os.stat(css_file)
        self.reconcile()
        after = os.stat(css_file)
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.reconcile(MOCHA, windowShadow=True)
        self.assertNotEqual(before.st_ino, os.stat(css_file).st_ino)

    def test_the_first_install_touches_the_file_later_and_a_rewrite_does_not(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile()
        self.touch.assert_called_once_with(os.path.join(self.theme_dir(vault), "theme.css"))
        self.touch.reset_mock()
        self.reconcile(MOCHA, windowShadow=True)
        self.touch.assert_not_called()

    def test_the_touch_is_detached_and_takes_the_path_as_an_argument(self):
        with mock.patch.object(theme_manager.subprocess, "Popen") as popen:
            self.real_touch_later("/some/dir/theme.css")
        command = popen.call_args.args[0]
        self.assertEqual(command[:2], ["sh", "-c"])
        self.assertNotIn("/some/dir", command[2])
        self.assertEqual(command[-1], "/some/dir/theme.css")
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_classic_never_asks_for_the_wallpaper_picture(self):
        vault = self.make_vault("vault")
        self.register(vault)
        with mock.patch.object(theme_manager, "obsidian_glass_image") as image:
            self.reconcile(obsidianGround="classic")
        image.assert_not_called()

    def test_the_picture_is_cached_by_wallpaper(self):
        first = theme_manager.obsidian_glass_image(self.wallpaper)
        self.assertEqual(first, "SlBFRw==")  # JPEG
        os.remove(os.path.join(self.bin, "magick"))
        self.assertEqual(theme_manager.obsidian_glass_image(self.wallpaper), first)

    def test_no_magick_is_solid_not_an_error(self):
        os.remove(os.path.join(self.bin, "magick"))
        self.assertEqual(theme_manager.obsidian_glass_image(self.wallpaper), "")

    def test_a_vault_that_was_never_opened_is_left_alone(self):
        bare = os.path.join(self.root, "bare")
        os.makedirs(bare)
        self.register(bare)
        self.reconcile()
        self.assertEqual(os.listdir(bare), [])

    def test_someone_elses_theme_of_that_name_is_left_alone(self):
        vault = self.make_vault("vault", {"cssTheme": "Mine"})
        foreign = self.theme_dir(vault)
        os.makedirs(foreign)
        with open(os.path.join(foreign, "manifest.json"), "w") as handle:
            json.dump({"name": "Impasto", "author": "somebody"}, handle)
        self.register(vault)
        self.reconcile()
        self.assertEqual(os.listdir(foreign), ["manifest.json"])
        self.assertEqual(self.appearance(vault), {"cssTheme": "Mine"})

    def test_without_obsidian_nothing_is_written(self):
        vault = self.make_vault("vault")
        self.register(vault)
        os.remove(os.path.join(self.bin, "obsidian"))
        self.reconcile()
        self.assertFalse(os.path.exists(os.path.join(vault, ".obsidian", "themes")))
        self.assertFalse(os.path.exists(theme_manager.OBSIDIAN_RECORD_FILE))


class FirstSight(ObsidianCase):
    def test_other_keys_are_kept_and_the_previous_theme_recorded(self):
        vault = self.make_vault("vault", {"cssTheme": "Minimal", "baseFontSize": 17, "theme": "system"})
        self.register(vault)
        self.reconcile()
        self.assertEqual(self.appearance(vault),
                         {"cssTheme": "Impasto", "baseFontSize": 17, "theme": "system"})
        self.assertEqual(self.records(), {vault: "Minimal"})

    def test_a_vault_with_no_theme_or_already_on_impasto_records_the_default(self):
        absent = self.make_vault("absent", {"baseFontSize": 16})
        already = self.make_vault("already", {"cssTheme": "Impasto"})
        self.register(absent, already)
        self.reconcile()
        self.assertEqual(self.records(), {absent: "", already: ""})

    def test_a_missing_appearance_file_is_created(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile()
        self.assertEqual(self.appearance(vault), {"cssTheme": "Impasto"})
        self.assertEqual(self.records(), {vault: ""})

    def test_an_unreadable_file_is_left_alone_and_not_recorded(self):
        for index, raw in enumerate(("{broken", "[1, 2]")):
            vault = self.make_vault(f"vault{index}", raw)
            self.register(vault)
            self.reconcile()
            with open(os.path.join(vault, ".obsidian", "appearance.json")) as handle:
                self.assertEqual(handle.read(), raw)
            self.assertEqual(self.records(), {})

    def test_a_second_push_keeps_the_first_record(self):
        # Two writers racing end up here: the second finds Impasto selected.
        vault = self.make_vault("vault", {"cssTheme": "Minimal"})
        self.register(vault)
        self.reconcile()
        self.reconcile()
        self.assertEqual(self.records(), {vault: "Minimal"})

    def test_a_theme_picked_by_hand_afterwards_is_not_ticked_again(self):
        vault = self.make_vault("vault", {"cssTheme": "Minimal"})
        self.register(vault)
        self.reconcile()
        self.set_appearance(vault, {"cssTheme": "Things"})
        self.reconcile(MOCHA, windowShadow=True)
        self.assertEqual(self.appearance(vault), {"cssTheme": "Things"})


class Release(ObsidianCase):
    def themed(self, *names, appearance=None):
        vaults = [self.make_vault(name, appearance if appearance is not None else {"cssTheme": "Minimal"})
                  for name in names]
        self.register(*vaults)
        self.reconcile()
        return vaults

    def test_a_skipped_vault_gets_its_previous_theme_back(self):
        kept, skipped = self.themed("kept", "skipped")
        self.reconcile(obsidianSkippedVaults=[skipped])
        self.assertEqual(self.appearance(skipped), {"cssTheme": "Minimal"})
        self.assertFalse(os.path.exists(self.theme_dir(skipped)))
        self.assertEqual(self.records(), {kept: "Minimal"})
        self.assertEqual(self.appearance(kept), {"cssTheme": "Impasto"})
        self.assertTrue(os.path.isdir(self.theme_dir(kept)))

    def test_the_default_theme_comes_back_as_an_explicit_empty_string(self):
        (vault,) = self.themed("vault", appearance={"theme": "obsidian"})
        self.reconcile(obsidianSkippedVaults=[vault])
        self.assertEqual(self.appearance(vault), {"theme": "obsidian", "cssTheme": ""})

    def test_a_skipped_vault_is_matched_through_a_symlink(self):
        (vault,) = self.themed("vault")
        link = os.path.join(self.root, "link")
        os.symlink(vault, link)
        self.reconcile(obsidianSkippedVaults=[link])
        self.assertFalse(os.path.exists(self.theme_dir(vault)))

    def test_a_skipped_vault_that_was_never_themed_is_not_touched(self):
        vault = self.make_vault("vault", {"cssTheme": "Minimal"})
        self.register(vault)
        self.reconcile(obsidianSkippedVaults=[vault])
        self.assertEqual(self.appearance(vault), {"cssTheme": "Minimal"})
        self.assertFalse(os.path.exists(self.theme_dir(vault)))

    def test_a_theme_picked_by_hand_is_not_overridden_by_a_release(self):
        (vault,) = self.themed("vault")
        self.set_appearance(vault, {"cssTheme": "Things"})
        self.reconcile(obsidianSkippedVaults=[vault])
        self.assertEqual(self.appearance(vault), {"cssTheme": "Things"})
        self.assertFalse(os.path.exists(self.theme_dir(vault)))
        self.assertEqual(self.records(), {})

    def test_including_the_vault_again_themes_it_afresh(self):
        (vault,) = self.themed("vault")
        self.reconcile(obsidianSkippedVaults=[vault])
        self.reconcile()
        self.assertEqual(self.appearance(vault), {"cssTheme": "Impasto"})
        self.assertEqual(self.records(), {vault: "Minimal"})

    def test_turning_the_target_off_releases_every_vault(self):
        first, second = self.themed("first", "second")
        self.set_targets(["kitty"])
        self.reconcile()
        for vault in (first, second):
            self.assertEqual(self.appearance(vault), {"cssTheme": "Minimal"})
            self.assertFalse(os.path.exists(self.theme_dir(vault)))
        self.assertEqual(self.records(), {})

    def test_an_unreadable_appearance_keeps_the_record_for_next_time(self):
        (vault,) = self.themed("vault")
        with open(os.path.join(vault, ".obsidian", "appearance.json"), "w") as handle:
            handle.write("{broken")
        self.reconcile(obsidianSkippedVaults=[vault])
        self.assertEqual(self.records(), {vault: "Minimal"})
        self.assertTrue(os.path.isdir(self.theme_dir(vault)))


class RecordSafety(ObsidianCase):
    """The record is the only copy of the theme to put back: it must never be lost."""

    themed = Release.themed

    def write_records(self, text):
        with open(theme_manager.OBSIDIAN_RECORD_FILE, "w", encoding="utf-8") as handle:
            handle.write(text)

    def test_an_unreadable_record_file_stops_every_write(self):
        (vault,) = self.themed("vault")
        for broken in ("{broken", ""):
            self.write_records(broken)
            self.reconcile(obsidianSkippedVaults=[vault])
            self.assertEqual(self.read_text(theme_manager.OBSIDIAN_RECORD_FILE), broken)
            self.assertEqual(self.appearance(vault), {"cssTheme": "Impasto"})
            self.assertTrue(os.path.isdir(self.theme_dir(vault)))

    def test_a_vault_out_of_reach_keeps_its_record(self):
        (vault,) = self.themed("vault")
        hidden = os.path.join(self.root, "hidden")
        os.rename(os.path.join(vault, ".obsidian"), hidden)
        self.set_targets(["kitty"])
        self.reconcile()
        self.assertEqual(self.records(), {vault: "Minimal"})
        os.rename(hidden, os.path.join(vault, ".obsidian"))
        self.reconcile()
        self.assertEqual(self.appearance(vault), {"cssTheme": "Minimal"})
        self.assertEqual(self.records(), {})

    def test_the_record_is_saved_before_the_theme_is_switched(self):
        vault = self.make_vault("vault", {"cssTheme": "Minimal"})
        self.register(vault)
        real_write = theme_manager.write_obsidian_appearance

        def killed_after_switch(path, appearance, css_theme):
            real_write(path, appearance, css_theme)
            raise KeyboardInterrupt  # stands in for a kill, which no handler sees

        with mock.patch.object(theme_manager, "write_obsidian_appearance", killed_after_switch):
            with self.assertRaises(KeyboardInterrupt):
                self.reconcile()
        self.assertEqual(self.records(), {vault: "Minimal"})

    def test_a_failed_switch_leaves_no_record(self):
        vault = self.make_vault("vault", {"cssTheme": "Minimal"})
        self.register(vault)
        with mock.patch.object(theme_manager, "write_obsidian_appearance",
                               side_effect=PermissionError("read-only")):
            self.reconcile()
        self.assertEqual(self.records(), {})
        self.reconcile()
        self.assertEqual(self.records(), {vault: "Minimal"})

    def test_a_symlinked_appearance_file_is_written_through_the_link(self):
        vault = self.make_vault("vault")
        shared = os.path.join(self.root, "shared-appearance.json")
        with open(shared, "w", encoding="utf-8") as handle:
            json.dump({"cssTheme": "Minimal"}, handle)
        link = os.path.join(vault, ".obsidian", "appearance.json")
        os.symlink(shared, link)
        self.register(vault)
        self.reconcile()
        self.assertTrue(os.path.islink(link))
        self.assertEqual(self.appearance(vault), {"cssTheme": "Impasto"})

    def test_someone_elses_impasto_theme_is_neither_deselected_nor_removed(self):
        (vault,) = self.themed("vault")
        with open(os.path.join(self.theme_dir(vault), "manifest.json"), "w") as handle:
            json.dump({"name": "Impasto", "author": "someone"}, handle)
        self.reconcile(obsidianSkippedVaults=[vault])
        self.assertEqual(self.appearance(vault), {"cssTheme": "Impasto"})
        self.assertTrue(os.path.isdir(self.theme_dir(vault)))
        self.assertEqual(self.records(), {})

    def test_release_works_after_obsidian_left_the_path(self):
        (vault,) = self.themed("vault")
        os.remove(os.path.join(self.bin, "obsidian"))
        self.set_targets(["kitty"])
        self.reconcile()
        self.assertEqual(self.appearance(vault), {"cssTheme": "Minimal"})
        self.assertFalse(os.path.exists(self.theme_dir(vault)))

    def test_an_empty_appearance_file_is_left_alone(self):
        vault = self.make_vault("vault", "")
        self.register(vault)
        self.reconcile()
        self.assertEqual(self.read_text(vault, ".obsidian", "appearance.json"), "")
        self.assertEqual(self.records(), {})

    def test_a_palette_push_reads_the_options_saved_by_a_refresh_before_it(self):
        (vault,) = self.themed("vault")
        self.reconcile(obsidianSkippedVaults=[vault])
        theme_manager.write_obsidian_theme(MOCHA)
        self.assertFalse(os.path.exists(self.theme_dir(vault)))


class Actions(ObsidianCase):
    def run_action(self, *arguments):
        with mock.patch.object(sys, "argv", ["theme_manager.py", *arguments]):
            try:
                theme_manager.main()
            except SystemExit as stop:
                return stop.code
        return None

    def test_with_nothing_saved_a_target_just_turned_on_still_writes(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.assertFalse(os.path.exists(theme_manager.OBSIDIAN_PALETTE_FILE))
        self.run_action("refresh-obsidian")
        self.assertTrue(os.path.isfile(os.path.join(self.theme_dir(vault), "theme.css")))
        self.assertEqual(self.appearance(vault), {"cssTheme": "Impasto"})

    def test_the_shell_s_colours_and_options_win_over_the_saved_ones(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile(LATTE)
        payload = {"colors": MOCHA, "options": {**OPTIONS, "obsidianGround": "classic"}}
        self.run_action("refresh-obsidian", json.dumps(payload))
        css = self.read_text(self.theme_dir(vault), "theme.css")
        self.assertIn("color-scheme: dark;", css)
        self.assertNotIn("data:", css)

    def test_missing_parts_come_from_the_saved_file(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile(LATTE)
        self.run_action("refresh-obsidian", json.dumps({"options": {**OPTIONS, "windowShadow": True}}))
        css = self.read_text(self.theme_dir(vault), "theme.css")
        self.assertIn("color-scheme: light;", css)
        self.assertIn("0 0 14px", css)

    def test_off_in_the_environment_releases_through_the_action(self):
        vault = self.make_vault("vault", {"cssTheme": "Minimal"})
        self.register(vault)
        self.run_action("refresh-obsidian", json.dumps({"colors": MOCHA, "options": OPTIONS}))
        self.set_targets(["kitty"])
        status = self.run_action("refresh-obsidian", json.dumps({"colors": MOCHA, "options": OPTIONS}))
        self.assertIsNone(status)  # not LEFT_ALONE
        self.assertEqual(self.appearance(vault), {"cssTheme": "Minimal"})
        self.assertFalse(os.path.exists(self.theme_dir(vault)))

    def test_bad_json_fails_quietly(self):
        self.assertEqual(self.run_action("refresh-obsidian", "{nope"), 1)


class WallpaperHook(ObsidianCase):
    def hook(self, saved_options=OPTIONS, active="mocha"):
        theme_manager.save_state({"activeTheme": active, "currentWallpaper": self.wallpaper})
        with open(theme_manager.OBSIDIAN_PALETTE_FILE, "w") as handle:
            json.dump({"colors": MOCHA, "options": saved_options}, handle)
        with mock.patch.object(theme_manager, "reconcile_obsidian") as reconcile:
            theme_manager.refresh_obsidian_for_wallpaper()
        return reconcile

    def test_a_fixed_palette_with_glass_is_refreshed(self):
        reconcile = self.hook()
        reconcile.assert_called_once()
        self.assertEqual(reconcile.call_args.args[0], MOCHA)

    def test_the_adaptive_palette_is_skipped_since_its_push_follows(self):
        self.hook(active="adaptive").assert_not_called()

    def test_classic_is_skipped_since_there_is_no_picture_to_redraw(self):
        self.hook({**OPTIONS, "obsidianGround": "classic"}).assert_not_called()

    def test_nothing_saved_is_skipped(self):
        with mock.patch.object(theme_manager, "reconcile_obsidian") as reconcile:
            theme_manager.refresh_obsidian_for_wallpaper()
        reconcile.assert_not_called()

    def test_the_target_off_is_skipped(self):
        self.set_targets(["kitty"])
        self.hook().assert_not_called()

    def test_set_wallpaper_runs_it_and_keeps_its_result(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.reconcile()
        theme_manager.save_state({"activeTheme": "mocha", "currentWallpaper": self.wallpaper})
        css_file = os.path.join(self.theme_dir(vault), "theme.css")
        before = self.read_text(css_file)
        other = os.path.join(self.root, "other.png")
        with open(other, "wb") as handle:
            handle.write(b"PNG-2")
        self.stub("magick", 'for last; do :; done\n'
                            'case "$last" in jpg:*) printf OTHER > "${last#jpg:}";; esac')
        with mock.patch.object(theme_manager, "extract_colors"):
            self.assertTrue(theme_manager.set_wallpaper(other))
        self.assertNotEqual(self.read_text(css_file), before)

    def test_a_failure_in_the_hook_does_not_fail_the_wallpaper(self):
        with mock.patch.object(theme_manager, "saved_obsidian_palette", side_effect=OSError("boom")), \
                mock.patch.object(theme_manager, "extract_colors"):
            self.assertTrue(theme_manager.set_wallpaper(self.wallpaper))


class PaletteRegistry(ObsidianCase):
    def test_obsidian_is_written_before_spotify_refreshes(self):
        names = [name for name, _ in theme_manager.PALETTE_WRITERS]
        self.assertIn("obsidian", names)
        self.assertLess(names.index("obsidian"), len(names) - 1 - names[::-1].index("spotify"))
        self.assertEqual(names[-1], "spotify")

    def test_a_palette_push_writes_vaults_only_when_the_target_is_on(self):
        vault = self.make_vault("vault")
        self.register(vault)
        self.set_targets(["kitty"])
        with mock.patch.object(theme_manager, "PALETTE_WRITERS",
                               tuple(entry for entry in theme_manager.PALETTE_WRITERS
                                     if entry[0] == "obsidian")):
            theme_manager.push_palette(MOCHA)
            self.assertFalse(os.path.exists(self.theme_dir(vault)))
            self.set_targets(["kitty", "obsidian"])
            theme_manager.push_palette(MOCHA)
        self.assertTrue(os.path.isdir(self.theme_dir(vault)))

    def test_a_push_without_saved_options_reads_the_settings_file(self):
        vault = self.make_vault("vault")
        self.register(vault)
        with open(theme_manager.SHELL_SETTINGS_FILE, "w") as handle:
            json.dump({"fontFamily": "Lora, serif", "obsidianGround": "classic"}, handle)
        theme_manager.write_obsidian_theme(MOCHA)
        css = self.read_text(self.theme_dir(vault), "theme.css")
        self.assertEqual(variable(css, "font-text-theme"), "Lora, serif")
        self.assertNotIn("data:", css)


class Failures(ObsidianCase):
    def test_a_vault_that_cannot_be_written_does_not_stop_the_others(self):
        broken = self.make_vault("broken")
        fine = self.make_vault("fine")
        self.register(broken, fine)
        with open(os.path.join(broken, ".obsidian", "themes"), "w") as handle:
            handle.write("a file where the folder should go")
        with redirect_stderr_to_buffer():
            self.reconcile()
        self.assertTrue(os.path.isfile(os.path.join(self.theme_dir(fine), "theme.css")))

    def test_a_failing_write_is_reported_not_raised(self):
        self.register(self.make_vault("vault"))
        with mock.patch.object(theme_manager, "write_text_atomically", side_effect=OSError("disk full")), \
                redirect_stderr_to_buffer() as stderr:
            self.reconcile()
        self.assertIn("disk full", stderr.getvalue())

    def test_a_failing_magick_is_solid_not_an_error(self):
        self.stub("magick", "echo broken >&2; exit 1")
        with redirect_stderr_to_buffer():
            self.assertEqual(theme_manager.obsidian_glass_image(self.wallpaper), "")


def redirect_stderr_to_buffer():
    return redirect_stderr(io.StringIO())


if __name__ == "__main__":
    unittest.main()
