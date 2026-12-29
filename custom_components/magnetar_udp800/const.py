"""Constants and command table for the Magnetar UDP800 integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "magnetar_udp800"
MANUFACTURER = "Magnetar"
MODEL = "UDP800"

PORT = 8102

PING_INTERVAL = timedelta(seconds=10)
# Consecutive missed pings before a player that was on is reported as off.
MISSED_PINGS_FOR_OFF = 3
# The player keeps answering pings briefly after #POF; ignore those replies.
POWER_OFF_GRACE = 60.0

# Every command in magnetar_commands.yaml: its name there (without the
# "magnetar_" prefix) and its three-character code.
COMMANDS: dict[str, str] = {
    "power": "POW",
    "tray": "EJT",
    "on": "PON",
    "off": "POF",
    "dim": "DIM",
    "puretone": "PUR",
    "volumeup": "VUP",
    "volumedown": "VDN",
    "mute": "MUT",
    "1": "NU1",
    "2": "NU2",
    "3": "NU3",
    "4": "NU4",
    "5": "NU5",
    "6": "NU6",
    "7": "NU7",
    "8": "NU8",
    "9": "NU9",
    "0": "NU0",
    "clear": "CLR",
    "jump": "GOT",
    "mainmenu": "HOM",
    "information": "OST",
    "titlemenu": "TTL",
    "popupmenu": "MNU",
    "up": "NUP",
    "left": "NLT",
    "right": "NRT",
    "down": "NDN",
    "select": "SEL",
    "set": "SET",
    "return": "RET",
    "red": "RED",
    "green": "GRN",
    "blue": "BLU",
    "yellow": "YLW",
    "stop": "STP",
    "play": "PLA",
    "pause": "PAU",
    "rebounce": "PRE",
    "reverse": "REV",
    "fastforward": "FWD",
    "next": "NXT",
    "audiotrack": "AUD",
    "subtitles": "SUB",
    "angle": "ANG",
    "zoom": "ZOM",
    "secondaudio": "SAP",
    "abrepeat": "ATP",
    "repeat": "RPT",
    "pictureinpicture": "PIP",
    "resolution": "HDM",
    "caption": "SUH",
    "option": "OPT",
    "image": "SEH",
    "hdr": "HDR",
}

# Commands offered by the media player entity, so not duplicated as buttons.
MEDIA_PLAYER_COMMANDS = frozenset(
    {
        "on",
        "off",
        "play",
        "pause",
        "stop",
        "next",
        "rebounce",
        "volumeup",
        "volumedown",
        "mute",
    }
)

# Buttons enabled out of the box; the rest can be enabled in the entity settings.
DEFAULT_BUTTONS = frozenset(
    {
        "power",
        "tray",
        "mainmenu",
        "titlemenu",
        "popupmenu",
        "information",
        "option",
        "up",
        "down",
        "left",
        "right",
        "select",
        "return",
        "reverse",
        "fastforward",
        "audiotrack",
        "subtitles",
    }
)
