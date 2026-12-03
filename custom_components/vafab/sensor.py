"""Sensorer för VAFAB Miljö."""

from __future__ import annotations

from datetime import date
from typing import Any

from VafabApi.UnofficialTypes import RhService

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import VafabConfigEntry, VafabCoordinator, parse_pickup_date


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VafabConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Skapa en sensor per tjänst, samt en sammanfattande 'nästa hämtning'."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _add_new_services() -> None:
        new = [sid for sid in coordinator.data if sid not in known]
        if not new:
            return
        known.update(new)
        async_add_entities(VafabServiceSensor(coordinator, sid) for sid in new)

    async_add_entities([VafabNextPickupSensor(coordinator)])
    _add_new_services()
    # Fångar tjänster som tillkommer senare utan att integrationen laddas om.
    entry.async_on_unload(coordinator.async_add_listener(_add_new_services))


class VafabEntity(CoordinatorEntity[VafabCoordinator]):
    """Gemensam bas: alla entiteter för en adress delar en enhet."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VafabCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.building_id)},
            name=entry.title,
            manufacturer="VAFAB Miljö",
            entry_type=DeviceEntryType.SERVICE,
        )


class VafabServiceSensor(VafabEntity, SensorEntity):
    """Nästa hämtningsdatum för en tjänst (t.ex. restavfall, matavfall)."""

    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: VafabCoordinator, service_id: int) -> None:
        super().__init__(coordinator)
        self._service_id = service_id
        self._attr_unique_id = f"{coordinator.building_id}_{service_id}"
        service = coordinator.data[service_id]
        self._attr_name = service.description or service.wasteType

    @property
    def _service(self) -> RhService | None:
        return self.coordinator.data.get(self._service_id)

    @property
    def available(self) -> bool:
        return super().available and self._service is not None

    @property
    def native_value(self) -> date | None:
        service = self._service
        return parse_pickup_date(service.nextWastePickup) if service else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        service = self._service
        if service is None:
            return None
        return {
            # Oförändrad text från API:t. Används om värdet inte är ett datum
            # (t.ex. "v8 Feb 2027") så att man kan tolka det själv i en template.
            "raw_value": service.nextWastePickup,
            "waste_type": service.wasteType,
            "frequency": service.wastePickupFrequency,
            "pickups_per_year": service.wastePickupsPerYear,
            "number_of_bins": service.numberOfBins,
            "bin_size": service.binType.size,
            "bin_unit": service.binType.unit,
            "container_type": service.binType.containerType,
        }


class VafabNextPickupSensor(VafabEntity, SensorEntity):
    """Närmaste kommande hämtning oavsett tjänst."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_translation_key = "next_pickup"

    def __init__(self, coordinator: VafabCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.building_id}_next_pickup"

    def _upcoming(self) -> list[tuple[date, RhService]]:
        pairs = (
            (parse_pickup_date(s.nextWastePickup), s)
            for s in self.coordinator.data.values()
        )
        return sorted(((d, s) for d, s in pairs if d is not None), key=lambda p: p[0])

    @property
    def native_value(self) -> date | None:
        upcoming = self._upcoming()
        return upcoming[0][0] if upcoming else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        raw_values = {
            (s.description or s.wasteType): s.nextWastePickup
            for s in self.coordinator.data.values()
        }
        upcoming = self._upcoming()
        if not upcoming:
            return {"raw_values": raw_values}
        first = upcoming[0][0]
        return {
            "raw_values": raw_values,
            "services": [
                s.description or s.wasteType for d, s in upcoming if d == first
            ],
        }
