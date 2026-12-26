"""Sensoren für die eOPAC Bücherei Integration."""
from __future__ import annotations

import re
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_LIBRARY, CONF_USERNAME, DOMAIN
from .coordinator import EopacDataUpdateCoordinator

BALANCE_RE = re.compile(r"-?\d+[.,]\d+")


def _device_info(entry: ConfigEntry) -> DeviceInfo:
    library = entry.data[CONF_LIBRARY]
    username = entry.data[CONF_USERNAME]
    return DeviceInfo(
        identifiers={(DOMAIN, f"{library}_{username}")},
        name=entry.title,
        manufacturer="BVS eOPAC",
        model=library,
        configuration_url=f"https://eopac.net/{library}/reader/",
    )


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EopacDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            EopacLendingsSensor(coordinator, entry),
            EopacReservationsSensor(coordinator, entry),
            EopacBalanceSensor(coordinator, entry),
        ]
    )


class _EopacBaseSensor(CoordinatorEntity[EopacDataUpdateCoordinator], SensorEntity):
    def __init__(self, coordinator: EopacDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = _device_info(entry)


class EopacLendingsSensor(_EopacBaseSensor):
    """Anzahl ausgeliehener Medien, mit Details als Attribute."""

    _attr_icon = "mdi:book-open-page-variant"
    _attr_native_unit_of_measurement = "Medien"

    def __init__(self, coordinator: EopacDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_lendings"
        self._attr_name = "Ausgeliehene Medien"

    @property
    def native_value(self) -> int | None:
        if not self.coordinator.data:
            return None
        return len(self.coordinator.data["lendings"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not self.coordinator.data:
            return {}
        data = self.coordinator.data
        return {
            "medien": data["lendings"],
            "naechste_faelligkeit": data["next_due_date"],
            "ueberfaellig": data["overdue_count"],
            "stand": data["last_update"],
        }


class EopacReservationsSensor(_EopacBaseSensor):
    """Anzahl Vormerkungen, mit Details als Attribute."""

    _attr_icon = "mdi:bookmark-outline"
    _attr_native_unit_of_measurement = "Medien"

    def __init__(self, coordinator: EopacDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_reservations"
        self._attr_name = "Vorgemerkte Medien"

    @property
    def native_value(self) -> int | None:
        if not self.coordinator.data:
            return None
        return len(self.coordinator.data["reservations"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not self.coordinator.data:
            return {}
        return {"medien": self.coordinator.data["reservations"]}


class EopacBalanceSensor(_EopacBaseSensor):
    """Kontostand (Gebühren), z.B. -0,10 €."""

    _attr_icon = "mdi:currency-eur"
    _attr_native_unit_of_measurement = "€"
    _attr_device_class = "monetary"

    def __init__(self, coordinator: EopacDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_balance"
        self._attr_name = "Kontostand"

    @property
    def native_value(self) -> float | None:
        if not self.coordinator.data:
            return None
        raw = self.coordinator.data["overview"].get("kontostand")
        if not raw:
            return None
        match = BALANCE_RE.search(raw.replace(".", "").replace(",", "."))
        if not match:
            # Fallback: einfache Komma->Punkt Ersetzung ohne Tausenderpunkt-Handling
            match = BALANCE_RE.search(raw.replace(",", "."))
        return float(match.group()) if match else None
