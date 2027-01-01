# Magnetar UDP800 for Home Assistant

A custom integration that controls a Magnetar UDP800 Blu-ray player over your
local network. It can perform all 56 commands listed in the UDP800’s manual.

The integration and all of its commands should work for the UDP800 MK1 and MK2, as well as the UDP900 MK2
All commands except “Power On” will work for the UD900 MK1; unfortunately this is due to a hardware limitation on the player’s end and cannot be fixed.

## Requirements

- Home Assistant 2026.3 or newer, on the same network as the player
- The player must be connected to the network using an Ethernet cable. Giving it a fixed IP address in your
  router is recommended. It is not recommended that you use the player’s own settings to give it a fixed IP address, as this will cause a 20 second delay from the time the player starts until it can receive IP commands.
- If the player has a network standby or Wake-on-LAN setting, turn it on

Home Assistant in Docker needs host networking for discovery, MAC address
lookup and Wake-on-LAN. Home Assistant OS already has it.

## Install with HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=pvcb4qfs78-hash&repository=Home-Assistant-Magnetar-UDP800&category=integration)

Click the button, then download **Magnetar UDP800** and restart Home Assistant.
HACS must already be installed.

If the button doesn't work, add the repository by hand:

1. In HACS, open the menu (⋮) and choose **Custom repositories**.
2. Add `https://github.com/pvcb4qfs78-hash/Home-Assistant-Magnetar-UDP800`
   with the type **Integration**.
3. Search HACS for **Magnetar UDP800** and download it.
4. Restart Home Assistant.

To install by hand instead, copy `custom_components/magnetar_udp800` into the
`custom_components` folder of your Home Assistant configuration and restart.

## Set up

1. **Turn the player on.**
2. Go to **Settings → Devices & services → Add integration** and choose
   **Magnetar UDP800**.
3. The integration looks for a network device whose MAC address belongs to
   Magnetar (`F0:87:7F`). If it doesn't find the player automatically, enter its IP address.
4. The MAC address is looked up automatically. You are only asked for it if
   that fails.

Home Assistant may also find the player by itself and offer it under
**Discovered**.

To change either address later, open the integration's menu (⋮) and choose
**Reconfigure**. If Home Assistant notices the player at a new IP address, it
updates the address itself.

## Entities

| Entity | What it does |
|---|---|
| Media player | On, off, play, pause, stop, next, previous, volume up/down, mute |
| Remote | Sends any of the 56 commands |
| Buttons | A **Power toggle** that turns the player on or off, and the 45 other commands the media player doesn't offer. |

### Remote commands

```yaml
action: remote.send_command
target:
  entity_id: remote.magnetar_udp800_remote
data:
  command:
    - mainmenu
    - down
    - select
  delay_secs: 0.5
```

You can write a command as its name (`tray`), its original name
(`magnetar_tray`) or its code (`EJT`).

`power` `on` `off` `tray` `dim` `puretone` `volumeup` `volumedown` `mute`
`0`–`9` `clear` `jump` `mainmenu` `information` `titlemenu` `popupmenu` `up`
`down` `left` `right` `select` `set` `return` `red` `green` `blue` `yellow`
`play` `pause` `stop` `rebounce` `next` `reverse` `fastforward` `audiotrack`
`subtitles` `angle` `zoom` `secondaudio` `abrepeat` `repeat`
`pictureinpicture` `resolution` `caption` `option` `image` `hdr`

Put quotes around `"on"`, `"off"` and the digits in YAML.

## How it behaves

- **Power status:** the player is pinged every 10 seconds, without root. It is
  shown as off after three missed pings in a row, so about 30 seconds after you
  turn it off with its own remote.
- **Turning on:** sends Wake-on-LAN, waits up to about a minute for the player
  to accept connections, then sends `#PON`. If it doesn't wake, the action
  reports an error.
- **While off:** the media player and remote show `off` and can still be turned
  on, as can the **Power toggle** button. The other buttons are unavailable. Off and unplugged look the same.
- **Playback and mute are not known.** The player shows as on or off, never as
  playing or paused. Mute is a toggle, so it can get out of step if you also
  use the player's own remote.

## Troubleshooting

- **It won't turn on:** check the network standby setting and the MAC address
  under **Reconfigure**. It can't wake while it has no power.
- **Setup can't connect:** the player must be on, since it leaves the network
  when it is off.
- **Logs:** choose **Enable debug logging** on the integration's page. The log
  then includes the player's reply to each command.

## Original scripts

`magnetar_commands.yaml` and `sendto_ip.sh` are the shell commands this
integration is based on. They are kept for reference and aren't needed. The
[original guide](https://community.home-assistant.io/t/got-my-magnetar-udp800-blu-ray-player-working/996099)
explains them.

## Development

This integration was created entirely in Claude Code by an enthusiastic Magnetar and Home Assistant user with very little coding ability. Use at your own risk.
