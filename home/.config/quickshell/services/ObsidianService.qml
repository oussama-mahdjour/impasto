// ╭──────────────────────────────────────────────────────────────────────────╮
// │                                                                          │
// │   O B S I D I A N   S E R V I C E                                        │
// │   vaults · and the push of the theme written into them                   │
// │                                                                          │
// │   github.com/andreumassanet/impasto                                      │
// │                                                                          │
// ╰──────────────────────────────────────────────────────────────────────────╯

pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

// The vaults Obsidian knows, for Settings, and the refresh of the theme
// `theme_manager.py` writes into them. A change of palette is pushed with the
// others (`ThemeService`); this carries what is not a palette: the fonts, the
// ground, the shadow, which vaults are left out and whether the target is on.
// Those reach the file after the shell holds them, so they are passed along
// rather than read back.
Singleton {
    id: root

    property var vaults: []

    readonly property Process query: Process {
        command: [ThemeService.script, "list-obsidian-vaults"]
        stdout: StdioCollector {
            onStreamFinished: {
                const found = ThemeService.parseJson(text, "the Obsidian vaults")
                if (Array.isArray(found))
                    root.vaults = found
            }
        }
    }

    // Read each time the page opens: a vault opened since is worth showing.
    function load(): void {
        if (!root.query.running)
            root.query.running = true
    }

    // ── REFRESH ─────────────────────────────────────────────────────────────

    // Several settings change in one gesture (a ground, a font), so wait for
    // the last of them.
    readonly property Timer debounce: Timer {
        interval: 200
        onTriggered: root.run()
    }

    // Before the settings are read they hold defaults, which would be
    // written over the vaults.
    function refresh(): void {
        if (SettingsService.arrived)
            root.debounce.restart()
    }

    function run(): void {
        // A running Process ignores being started, so the latest is queued.
        if (root.process.running) {
            root.again = true
            return
        }
        const payload = {
            options: {
                fontFamily: SettingsService.fontFamily,
                fontMono: SettingsService.fontMono,
                obsidianGround: SettingsService.obsidianGround,
                windowShadow: SettingsService.windowShadow,
                obsidianSkippedVaults: Array.from(SettingsService.obsidianSkippedVaults ?? [])
            }
        }
        const colors = ThemeService.currentColors()
        if (colors)
            payload.colors = colors
        root.process.command = [ThemeService.script, "refresh-obsidian", JSON.stringify(payload)]
        root.process.running = true
    }

    property bool again: false

    readonly property Process process: Process {
        environment: ({ IMPASTO_THEME_TARGETS: JSON.stringify(SettingsService.themeTargets ?? null) })
        onExited: if (root.again) {
            root.again = false
            root.run()
        }
    }
}
