// ╭──────────────────────────────────────────────────────────────────────────╮
// │                                                                          │
// │   W O R K S P A C E   S T R I P                                          │
// │   the strip in the chosen style · the pills, or the widget               │
// │                                                                          │
// │   github.com/andreumassanet/impasto                                      │
// │                                                                          │
// ╰──────────────────────────────────────────────────────────────────────────╯

import QtQuick

import "../../theme"
import "../../services"

// The one place that knows which strip a style is, so the bar, the settings'
// tiles and the layout editor draw the same thing. Pills are their own strip,
// with the apps and the special pill always in; every other style is
// `WorkspacesWidget`, which has its own apps switch and special pill.
Item {
    id: root

    property bool chromeless: false
    property bool overWallpaper: false
    // A still strip with nothing to click, for the settings.
    property bool preview: false
    // `SettingsService.workspaceStyle` unless a picker draws another; plain
    // numbers while Super is held, when `workspaceNumbersOnSuper` says so.
    property string style: SettingsService.workspaceNumbersOnSuper === true && HyprlandService.superHeld
        ? "numbers" : SettingsService.workspaceStyle

    implicitWidth: loader.item ? loader.item.implicitWidth : 0
    implicitHeight: Theme.capsuleHeight

    Loader {
        id: loader

        anchors.fill: parent
        sourceComponent: root.style === "pills" ? pills : widget
    }

    Component {
        id: pills

        WorkspacePills {
            chromeless: root.chromeless
            overWallpaper: root.overWallpaper
            preview: root.preview
        }
    }

    Component {
        id: widget

        WorkspacesWidget {
            chromeless: root.chromeless
            overWallpaper: root.overWallpaper
            style: root.style
            preview: root.preview
        }
    }
}
