"""Config flow for Webhook Notifier integration."""
from __future__ import annotations

import json
import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.const import CONF_NAME

from .const import (
    DOMAIN,
    CONF_WEBHOOK_URL,
    CONF_WEBHOOK_TYPE,
    CONF_CRITICAL_PING,
    CONF_DEFAULT_USERNAME,
    CONF_DEFAULT_AVATAR_URL,
    CONF_CUSTOM_HEADERS,
    CONF_CUSTOM_PAYLOAD,
    WEBHOOK_TYPE_DISCORD,
    WEBHOOK_TYPE_CUSTOM,
    PING_NONE,
    PING_EVERYONE,
    PING_HERE,
)

_LOGGER = logging.getLogger(__name__)

class WebhookNotifyConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Webhook Notifier."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._name: str | None = None
        self._webhook_url: str | None = None
        self._webhook_type: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors = {}

        if user_input is not None:
            self._name = user_input[CONF_NAME]
            self._webhook_url = user_input[CONF_WEBHOOK_URL]
            self._webhook_type = user_input[CONF_WEBHOOK_TYPE]

            if not self._webhook_url.startswith(("http://", "https://")):
                errors[CONF_WEBHOOK_URL] = "invalid_url"

            if not errors:
                if self._webhook_type == WEBHOOK_TYPE_DISCORD:
                    return await self.async_step_discord()
                return await self.async_step_custom()

        data_schema = vol.Schema({
            vol.Required(CONF_NAME, default="Webhook Notifier"): str,
            vol.Required(CONF_WEBHOOK_URL): str,
            vol.Required(CONF_WEBHOOK_TYPE, default=WEBHOOK_TYPE_DISCORD): vol.In([
                WEBHOOK_TYPE_DISCORD,
                WEBHOOK_TYPE_CUSTOM,
            ]),
        })

        return self.async_show_form(
            step_id="user", data_schema=data_schema, errors=errors
        )

    async def async_step_discord(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle Discord template setup."""
        errors = {}

        if user_input is not None:
            data = {
                CONF_NAME: self._name,
                CONF_WEBHOOK_URL: self._webhook_url,
                CONF_WEBHOOK_TYPE: self._webhook_type,
                CONF_CRITICAL_PING: user_input.get(CONF_CRITICAL_PING, PING_NONE),
                CONF_DEFAULT_USERNAME: user_input.get(CONF_DEFAULT_USERNAME),
                CONF_DEFAULT_AVATAR_URL: user_input.get(CONF_DEFAULT_AVATAR_URL),
            }
            return self.async_create_entry(title=self._name, data=data)

        data_schema = vol.Schema({
            vol.Required(CONF_CRITICAL_PING, default=PING_NONE): vol.In([
                PING_NONE,
                PING_EVERYONE,
                PING_HERE,
            ]),
            vol.Optional(CONF_DEFAULT_USERNAME): str,
            vol.Optional(CONF_DEFAULT_AVATAR_URL): str,
        })

        return self.async_show_form(
            step_id="discord", data_schema=data_schema, errors=errors
        )

    async def async_step_custom(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle Custom webhook setup."""
        errors = {}

        if user_input is not None:
            headers_str = user_input.get(CONF_CUSTOM_HEADERS)
            if headers_str:
                try:
                    json.loads(headers_str)
                except ValueError:
                    errors[CONF_CUSTOM_HEADERS] = "invalid_json"

            if not errors:
                data = {
                    CONF_NAME: self._name,
                    CONF_WEBHOOK_URL: self._webhook_url,
                    CONF_WEBHOOK_TYPE: self._webhook_type,
                    CONF_CUSTOM_HEADERS: headers_str,
                    CONF_CUSTOM_PAYLOAD: user_input[CONF_CUSTOM_PAYLOAD],
                }
                return self.async_create_entry(title=self._name, data=data)

        data_schema = vol.Schema({
            vol.Required(
                CONF_CUSTOM_PAYLOAD, default='{"content": "{{ message }}"}'
            ): str,
            vol.Optional(
                CONF_CUSTOM_HEADERS, default='{"Content-Type": "application/json"}'
            ): str,
        })

        return self.async_show_form(
            step_id="custom", data_schema=data_schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> WebhookNotifyOptionsFlowHandler:
        """Get the options flow for this handler."""
        return WebhookNotifyOptionsFlowHandler(config_entry)


class WebhookNotifyOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow for the integration."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self.config_entry = config_entry
        self._webhook_url: str | None = None
        self._webhook_type: str | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle first step of options flow."""
        errors = {}

        if user_input is not None:
            self._webhook_url = user_input[CONF_WEBHOOK_URL]
            self._webhook_type = user_input[CONF_WEBHOOK_TYPE]

            if not self._webhook_url.startswith(("http://", "https://")):
                errors[CONF_WEBHOOK_URL] = "invalid_url"

            if not errors:
                if self._webhook_type == WEBHOOK_TYPE_DISCORD:
                    return await self.async_step_discord()
                return await self.async_step_custom()

        current_options = self.config_entry.options or self.config_entry.data
        data_schema = vol.Schema({
            vol.Required(
                CONF_WEBHOOK_URL,
                default=current_options.get(CONF_WEBHOOK_URL, ""),
            ): str,
            vol.Required(
                CONF_WEBHOOK_TYPE,
                default=current_options.get(CONF_WEBHOOK_TYPE, WEBHOOK_TYPE_DISCORD),
            ): vol.In([WEBHOOK_TYPE_DISCORD, WEBHOOK_TYPE_CUSTOM]),
        })

        return self.async_show_form(
            step_id="init", data_schema=data_schema, errors=errors
        )

    async def async_step_discord(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle Discord options setup."""
        errors = {}

        if user_input is not None:
            options = {
                CONF_WEBHOOK_URL: self._webhook_url,
                CONF_WEBHOOK_TYPE: self._webhook_type,
                CONF_CRITICAL_PING: user_input.get(CONF_CRITICAL_PING, PING_NONE),
                CONF_DEFAULT_USERNAME: user_input.get(CONF_DEFAULT_USERNAME),
                CONF_DEFAULT_AVATAR_URL: user_input.get(CONF_DEFAULT_AVATAR_URL),
            }
            return self.async_create_entry(title="", data=options)

        current_options = self.config_entry.options or self.config_entry.data
        data_schema = vol.Schema({
            vol.Required(
                CONF_CRITICAL_PING,
                default=current_options.get(CONF_CRITICAL_PING, PING_NONE),
            ): vol.In([PING_NONE, PING_EVERYONE, PING_HERE]),
            vol.Optional(
                CONF_DEFAULT_USERNAME,
                default=current_options.get(CONF_DEFAULT_USERNAME, ""),
            ): str,
            vol.Optional(
                CONF_DEFAULT_AVATAR_URL,
                default=current_options.get(CONF_DEFAULT_AVATAR_URL, ""),
            ): str,
        })

        return self.async_show_form(
            step_id="discord", data_schema=data_schema, errors=errors
        )

    async def async_step_custom(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle Custom options setup."""
        errors = {}

        if user_input is not None:
            headers_str = user_input.get(CONF_CUSTOM_HEADERS)
            if headers_str:
                try:
                    json.loads(headers_str)
                except ValueError:
                    errors[CONF_CUSTOM_HEADERS] = "invalid_json"

            if not errors:
                options = {
                    CONF_WEBHOOK_URL: self._webhook_url,
                    CONF_WEBHOOK_TYPE: self._webhook_type,
                    CONF_CUSTOM_HEADERS: headers_str,
                    CONF_CUSTOM_PAYLOAD: user_input[CONF_CUSTOM_PAYLOAD],
                }
                return self.async_create_entry(title="", data=options)

        current_options = self.config_entry.options or self.config_entry.data
        data_schema = vol.Schema({
            vol.Required(
                CONF_CUSTOM_PAYLOAD,
                default=current_options.get(
                    CONF_CUSTOM_PAYLOAD, '{"content": "{{ message }}"}'
                ),
            ): str,
            vol.Optional(
                CONF_CUSTOM_HEADERS,
                default=current_options.get(
                    CONF_CUSTOM_HEADERS, '{"Content-Type": "application/json"}'
                ),
            ): str,
        })

        return self.async_show_form(
            step_id="custom", data_schema=data_schema, errors=errors
        )
