// ╭──────────────────────────────────────────────────────────────────────────╮
// │                                                                          │
// │   W E A T H E R   I C O N                                                │
// │   the weather's glyph at any size, in the accent                         │
// │                                                                          │
// │   github.com/andreumassanet/impasto                                      │
// │                                                                          │
// ╰──────────────────────────────────────────────────────────────────────────╯

import QtQuick

import "../theme"

// The sky for the dashboard: the Nerd Font `glyph` `WeatherService` gives, or,
// where Settings → Modules → Weather → Icons says colour, Breeze's picture by
// the `name` `WeatherService.icon` gives ("few-clouds", "showers-night"...),
// drawn over it by `WeatherArt`.
Text {
    id: root

    property string name: ""
    property string glyph: ""
    property int size: 24

    width: root.size
    height: root.size
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    text: root.glyph !== "" ? root.glyph : "󰅤"
    font.family: Theme.fontMono
    font.pixelSize: Math.round(root.size * 0.85)
    color: art.shown ? "transparent" : Theme.accent

    WeatherArt {
        id: art

        name: root.name
        grow: 1.2
    }
}
