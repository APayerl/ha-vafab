"""Config flow för VAFAB Miljö. Varje adress blir en egen instans."""

from __future__ import annotations

import logging
from typing import Any

import requests
import voluptuous as vol
from VafabApi import VafabUnafficial

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CONF_ADDRESS, CONF_BUILDING_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)


class VafabConfigFlow(ConfigFlow, domain=DOMAIN):
    """Hanterar flödet för att lägga till en adress."""

    VERSION = 1

    def __init__(self) -> None:
        self._address: str = ""
        self._buildings: list[str] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            self._address = user_input[CONF_ADDRESS].strip()
            try:
                result = await self.hass.async_add_executor_job(
                    VafabUnafficial.get_address_identifier, self._address
                )
            except (requests.RequestException, ValueError, KeyError, TypeError):
                _LOGGER.exception("Adresssökning mot VAFAB misslyckades")
                errors["base"] = "cannot_connect"
            else:
                self._buildings = list(result.buildings) if result.succeeded else []
                if not self._buildings:
                    errors["base"] = "address_not_found"
                elif len(self._buildings) == 1:
                    return await self._create(self._buildings[0])
                else:
                    return await self.async_step_building()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_ADDRESS, default=self._address): str}
            ),
            errors=errors,
        )

    async def async_step_building(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Adressen matchade flera byggnader – låt användaren välja."""
        if user_input is not None:
            return await self._create(user_input[CONF_BUILDING_ID])

        return self.async_show_form(
            step_id="building",
            data_schema=vol.Schema(
                {vol.Required(CONF_BUILDING_ID): vol.In(self._buildings)}
            ),
            description_placeholders={"address": self._address},
        )

    async def _create(self, building_id: str) -> ConfigFlowResult:
        # Samma byggnad kan bara läggas till en gång; olika byggnader = flera instanser.
        await self.async_set_unique_id(building_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self._address,
            data={CONF_ADDRESS: self._address, CONF_BUILDING_ID: building_id},
        )
