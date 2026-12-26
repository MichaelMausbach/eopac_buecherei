"""Binary Sensor: warnt vor bald fälligen / überfälligen Medien."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_DUE_SOON_DAYS, DOMAIN
from .coordinator import EopacDataUpdateCoordinator
from .sensor import _device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EopacDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EopacDueSoonBinarySensor(coordinator, entry)])


class EopacDueSoonBinarySensor(
    CoordinatorEntity[EopacDataUpdateCoordinator], BinarySensorEntity
):
    """AN, wenn mindestens ein Medium überfällig oder bald fällig ist.

    Praktisch z.B. für eine Sonos-TTS-Erinnerung nach dem gleichen Muster
    wie bei Waschmaschine/Trockner.
    """

    _attr_icon = "mdi:book-alert-outline"
    _attr_device_class = "problem"

    def __init__(self, coordinator: EopacDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = _device_info(entry)
        self._attr_unique_id = f"{entry.entry_id}_due_soon"
        self._attr_name = "Rückgabe bald fällig"

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        for item in self.coordinator.data["lendings"]:
            days = item.get("days_remaining")
            if days is not None and days <= DEFAULT_DUE_SOON_DAYS:
                return True
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not self.coordinator.data:
            return {}
        bald_faellig = [
            item
            for item in self.coordinator.data["lendings"]
            if item.get("days_remaining") is not None
            and item["days_remaining"] <= DEFAULT_DUE_SOON_DAYS
        ]
        return {"medien": bald_faellig, "schwellwert_tage": DEFAULT_DUE_SOON_DAYS}
