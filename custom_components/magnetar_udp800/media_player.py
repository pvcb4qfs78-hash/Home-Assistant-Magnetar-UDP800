"""Media player entity for the Magnetar UDP800."""

from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MagnetarConfigEntry, MagnetarCoordinator
from .entity import MagnetarEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MagnetarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the media player."""
    async_add_entities([MagnetarMediaPlayer(entry.runtime_data)])


class MagnetarMediaPlayer(MagnetarEntity, MediaPlayerEntity):
    """The player.

    Only on and off are known. Playback cannot be read, so the state is
    assumed, which makes dashboards show play and pause as separate buttons.
    """

    _attr_name = None
    _attr_assumed_state = True
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.VOLUME_MUTE
    )

    def __init__(self, coordinator: MagnetarCoordinator) -> None:
        """Initialize the media player."""
        super().__init__(coordinator, "media_player")
        self._attr_is_volume_muted = False

    @property
    def state(self) -> MediaPlayerState:
        """Return on or off."""
        return MediaPlayerState.ON if self.coordinator.data else MediaPlayerState.OFF

    async def async_turn_on(self) -> None:
        """Wake the player and turn it on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self) -> None:
        """Turn the player off."""
        await self.coordinator.async_turn_off()

    async def async_media_play(self) -> None:
        """Send play."""
        await self.coordinator.async_command("play")

    async def async_media_pause(self) -> None:
        """Send pause."""
        await self.coordinator.async_command("pause")

    async def async_media_stop(self) -> None:
        """Send stop."""
        await self.coordinator.async_command("stop")

    async def async_media_next_track(self) -> None:
        """Send next."""
        await self.coordinator.async_command("next")

    async def async_media_previous_track(self) -> None:
        """Send #PRE."""
        await self.coordinator.async_command("rebounce")

    async def async_volume_up(self) -> None:
        """Send volume up."""
        await self.coordinator.async_command("volumeup")

    async def async_volume_down(self) -> None:
        """Send volume down."""
        await self.coordinator.async_command("volumedown")

    async def async_mute_volume(self, mute: bool) -> None:
        """Send the mute toggle; the real mute state cannot be read."""
        await self.coordinator.async_command("mute")
        self._attr_is_volume_muted = mute
        self.async_write_ha_state()
