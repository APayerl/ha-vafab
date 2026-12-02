"""Data-coordinator för VAFAB Miljö."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
import random

import requests
from VafabApi import VafabUnafficial
from VafabApi.UnofficialTypes import RhService

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BUILDING_ID,
    DOMAIN,
    MAX_JITTER,
    MAX_UPDATE_INTERVAL,
    MIN_UPDATE_INTERVAL,
    RETRY_BACKOFF,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

type VafabConfigEntry = ConfigEntry[VafabCoordinator]


def parse_pickup_date(value: str | None) -> date | None:
    """Tolka ett datum från API:t (ISO-datum eller ISO-datumtid)."""
    if not value:
        return None
    if (parsed := dt_util.parse_datetime(value)) is not None:
        return parsed.date()
    return dt_util.parse_date(value)


def storage_key(building_id: str) -> str:
    return f"{DOMAIN}_{building_id}"


class VafabCoordinator(DataUpdateCoordinator[dict[int, RhService]]):
    """Hämtar tjänster (kärl/hämtningar) för en byggnad. Nyckel = tjänstens ID.

    Schema för uppdateringar:
    * Normalt slumpas nästa hämtning till 2–4 dygn efter den förra.
    * Senast hämtade data och planerad nästa hämtning sparas, så en omstart av
      Home Assistant inte i onödan gör ett nytt anrop.
    * Så fort ett sparat hämtningsdatum har passerat görs en ny hämtning inom
      10 minuter (slumpat).
    * Misslyckas ett anrop försöker vi igen efter en timme.
    """

    config_entry: VafabConfigEntry

    def __init__(self, hass: HomeAssistant, entry: VafabConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=RETRY_BACKOFF[0],
        )
        self.building_id: str = entry.data[CONF_BUILDING_ID]
        self._store: Store = Store(hass, STORAGE_VERSION, storage_key(self.building_id))
        self._next_update: datetime | None = None
        self._failures = 0

    # ------------------------------------------------------------------ start
    async def async_initialize(self) -> None:
        """Använd sparade data om de finns, annars hämta direkt."""
        if await self._async_restore():
            return
        await self.async_config_entry_first_refresh()

    async def _async_restore(self) -> bool:
        try:
            stored = await self._store.async_load()
            if not stored:
                return False
            data = {
                svc.id: svc
                for svc in (RhService.from_dict(d) for d in stored["services"])
            }
            self._next_update = dt_util.parse_datetime(stored["next_update"])
        except Exception:  # noqa: BLE001 - trasig cache ska aldrig stoppa uppstart
            _LOGGER.warning("Kunde inte läsa sparade data, hämtar på nytt", exc_info=True)
            return False
        if not data or self._next_update is None:
            return False

        self.update_interval = self._delay(data, fresh=False)
        _LOGGER.debug("Återställde sparade data, nästa hämtning om %s", self.update_interval)
        self.async_set_updated_data(data)
        return True

    # --------------------------------------------------------------- schemalägg
    @staticmethod
    def _jitter() -> timedelta:
        return timedelta(seconds=random.uniform(0, MAX_JITTER.total_seconds()))

    @staticmethod
    def _random_interval() -> timedelta:
        return timedelta(
            seconds=random.uniform(
                MIN_UPDATE_INTERVAL.total_seconds(), MAX_UPDATE_INTERVAL.total_seconds()
            )
        )

    def _retry_delay(self) -> timedelta:
        """Nästa väntetid efter ett misslyckande (ökande, med tak)."""
        delay = RETRY_BACKOFF[min(self._failures, len(RETRY_BACKOFF) - 1)]
        self._failures += 1
        return delay

    def _delay(self, data: dict[int, RhService], *, fresh: bool) -> timedelta:
        """Tid till nästa hämtning: det som inträffar först av planerad tid
        och att ett hämtningsdatum har passerat.

        fresh=True betyder att datan nyss hämtades. Om den ändå innehåller
        passerade datum (API:t ej uppdaterat) räknas det som ett misslyckande
        och vi väntar med ökande tid i stället för att slå mot API:t i en loop.
        """
        now = dt_util.utcnow()
        jitter = self._jitter()
        candidates: list[timedelta] = []
        stale = False

        if self._next_update is not None:
            candidates.append(self._next_update - now)

        dates = [
            d
            for s in data.values()
            if (d := parse_pickup_date(s.nextWastePickup)) is not None
        ]
        if dates:
            earliest = min(dates)
            if earliest < dt_util.now().date():
                stale = True
                candidates.append(self._retry_delay() if fresh else jitter)
            else:
                # Första ögonblicket då datumet har passerat, plus 0–10 min.
                midnight = dt_util.start_of_local_day(earliest + timedelta(days=1))
                candidates.append(midnight - now + jitter)

        if fresh and not stale:
            self._failures = 0  # lyckad hämtning med aktuella datum

        delay = min(candidates) if candidates else RETRY_BACKOFF[-1]
        # Ligger tidpunkten redan bakom oss (t.ex. HA var avstängd): hämta snart.
        return delay if delay > timedelta(0) else jitter

    # ------------------------------------------------------------------ hämta
    async def _async_update_data(self) -> dict[int, RhService]:
        try:
            result = await self.hass.async_add_executor_job(
                VafabUnafficial.get_service_info, self.building_id
            )
        except (requests.RequestException, ValueError, KeyError, TypeError) as err:
            # Misslyckades: försök igen snart i stället för att vänta dagar.
            self.update_interval = self._retry_delay()
            raise UpdateFailed(f"Kunde inte hämta data från VAFAB: {err}") from err

        data = {s.id: s for s in result.services if s.isActive}

        self._next_update = dt_util.utcnow() + self._random_interval()
        self.update_interval = self._delay(data, fresh=True)
        _LOGGER.debug("Nästa hämtning om %s", self.update_interval)

        await self._store.async_save(
            {
                "next_update": self._next_update.isoformat(),
                "services": [s.to_dict() for s in data.values()],
            }
        )
        return data

    async def async_remove_storage(self) -> None:
        await self._store.async_remove()
