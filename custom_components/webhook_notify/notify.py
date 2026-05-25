"""Support for Webhook notification service."""
from __future__ import annotations

from datetime import datetime
import json
import logging
import os
import re
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.components.notify import (
    DOMAIN as NOTIFY_DOMAIN,
    NotifyEntity,
    NotifyEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME, ATTR_MESSAGE
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import template
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.components.camera import async_get_image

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


def _slugify(name: str) -> str:
    """Convert a name to a slug suitable for a service name."""
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9_]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    return slug or "webhook_notifier"

async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Webhook Notifier entity and legacy notify service."""
    entity = WebhookNotifyEntity(hass, config_entry)
    async_add_entities([entity])

    # Also register a legacy-style notify.<name> service that accepts
    # message, title, and a full `data` dict for rich features.
    service_name = _slugify(
        config_entry.data.get(CONF_NAME) or config_entry.title or "webhook_notifier"
    )

    legacy_schema = vol.Schema(
        {
            vol.Required(ATTR_MESSAGE): cv.string,
            vol.Optional("title"): cv.string,
            vol.Optional("data"): dict,
        },
        extra=vol.ALLOW_EXTRA,
    )

    async def handle_legacy_send(call: ServiceCall) -> None:
        """Handle a call to the legacy notify.<name> service."""
        message: str = call.data[ATTR_MESSAGE]
        title: str | None = call.data.get("title")
        data: dict[str, Any] = call.data.get("data") or {}
        await entity.async_send_message(message, title=title, data=data)

    hass.services.async_register(
        NOTIFY_DOMAIN,
        service_name,
        handle_legacy_send,
        schema=legacy_schema,
    )
    _LOGGER.debug("Registered legacy notify service: notify.%s", service_name)

    # Remove the service when the config entry is unloaded.
    config_entry.async_on_unload(
        lambda: hass.services.async_remove(NOTIFY_DOMAIN, service_name)
    )


class WebhookNotifyEntity(NotifyEntity):
    """Representation of a Webhook notify entity."""

    _attr_has_entity_name = True

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        """Initialize the notify entity."""
        self.hass = hass
        self._config_entry = config_entry
        self._attr_unique_id = config_entry.entry_id
        
        name = config_entry.data.get(CONF_NAME) or config_entry.title
        self._attr_name = name

    @property
    def supported_features(self) -> NotifyEntityFeature:
        """Return supported features."""
        return NotifyEntityFeature.TITLE

    @property
    def _webhook_url(self) -> str:
        """Return the webhook URL."""
        return self._config_entry.options.get(CONF_WEBHOOK_URL, self._config_entry.data.get(CONF_WEBHOOK_URL))

    @property
    def _webhook_type(self) -> str:
        """Return the webhook type (discord or custom)."""
        return self._config_entry.options.get(CONF_WEBHOOK_TYPE, self._config_entry.data.get(CONF_WEBHOOK_TYPE, WEBHOOK_TYPE_DISCORD))

    @property
    def _critical_ping(self) -> str:
        """Return the critical ping target."""
        return self._config_entry.options.get(CONF_CRITICAL_PING, self._config_entry.data.get(CONF_CRITICAL_PING, PING_NONE))

    @property
    def _default_username(self) -> str | None:
        """Return the default username."""
        return self._config_entry.options.get(CONF_DEFAULT_USERNAME, self._config_entry.data.get(CONF_DEFAULT_USERNAME))

    @property
    def _default_avatar_url(self) -> str | None:
        """Return the default avatar URL."""
        return self._config_entry.options.get(CONF_DEFAULT_AVATAR_URL, self._config_entry.data.get(CONF_DEFAULT_AVATAR_URL))

    @property
    def _custom_headers(self) -> str | None:
        """Return the custom headers."""
        return self._config_entry.options.get(CONF_CUSTOM_HEADERS, self._config_entry.data.get(CONF_CUSTOM_HEADERS))

    @property
    def _custom_payload(self) -> str:
        """Return the custom payload."""
        return self._config_entry.options.get(CONF_CUSTOM_PAYLOAD, self._config_entry.data.get(CONF_CUSTOM_PAYLOAD, '{"content": "{{ message }}"}'))

    async def async_send_message(self, message: str, title: str | None = None, data: dict | None = None, **kwargs: Any) -> None:
        """Send a notification message.

        This method now accepts a `data` dict directly (the standard Home Assistant
        notify service passes the payload under the `data` key) and also
        normalises a possible nested `data` entry (e.g. ``data: {data: {...}}``)
        that was used in the original examples.
        """
        # Normalise payload data – Home Assistant may provide it as a separate
        # argument or nested inside ``kwargs['data']``.
        payload_data = data or {}
        if not payload_data:
            # Look for a nested dict supplied via the original ``kwargs``
            # signature (e.g. ``kwargs.get('data')`` may contain ``{'data': {...}}``).
            nested = kwargs.get("data") or {}
            if isinstance(nested, dict) and "data" in nested:
                payload_data = nested.get("data", {})
            else:
                payload_data = nested
        
        # 1. Fetch attachments (cameras, files, URLs)
        attachments = await self._async_get_attachments(payload_data)
        
        # 2. Build payload and headers
        payload: dict | str = {}
        headers: dict | None = None
        
        if self._webhook_type == WEBHOOK_TYPE_DISCORD:
            payload = self._build_discord_payload(message, title, payload_data, attachments)
        else:
            payload = self._build_custom_payload(message, title, payload_data)
            if self._custom_headers:
                try:
                    headers = json.loads(self._custom_headers)
                except Exception as err:
                    _LOGGER.error("Failed to parse custom headers JSON: %s", err)
        
        # 3. Dispatch Webhook
        await self._async_send_webhook(payload, headers, attachments)
        
        # 4. Record notification to update last_sent state
        self._async_record_notification()

    async def _async_get_attachments(self, data: dict[str, Any]) -> list[tuple[str, bytes, str]]:
        """Retrieve attachments from cameras, files, or URLs."""
        attachments: list[tuple[str, bytes, str]] = []
        
        # 1. Parse Camera Entities
        camera_entries = data.get("camera") or data.get("camera_entity") or data.get("camera_entities") or []
        if isinstance(camera_entries, str):
            camera_entries = [camera_entries]
            
        for entity_id in camera_entries:
            if not entity_id.startswith("camera."):
                continue
            try:
                image = await async_get_image(self.hass, entity_id)
                filename = f"{entity_id.split('.')[-1]}.jpg"
                attachments.append((filename, image.content, image.content_type))
            except Exception as err:
                _LOGGER.error("Failed to fetch image from camera %s: %s", entity_id, err)
                
        # 2. Parse Image URLs or Paths
        image_entries = data.get("image") or data.get("image_path") or data.get("image_url") or data.get("file") or []
        if isinstance(image_entries, str):
            image_entries = [image_entries]
            
        session = async_get_clientsession(self.hass)
        for idx, entry in enumerate(image_entries):
            if not isinstance(entry, str):
                continue
            
            # Web URL
            if entry.startswith(("http://", "https://")):
                try:
                    async with session.get(entry, timeout=10) as response:
                        if response.status == 200:
                            content = await response.read()
                            content_type = response.headers.get("Content-Type", "image/jpeg")
                            filename = f"url_image_{idx}.jpg"
                            if "png" in content_type:
                                filename = f"url_image_{idx}.png"
                            elif "gif" in content_type:
                                filename = f"url_image_{idx}.gif"
                            attachments.append((filename, content, content_type))
                        else:
                            _LOGGER.error("Failed to download image from %s (Status: %s)", entry, response.status)
                except Exception as err:
                    _LOGGER.error("Error downloading image from %s: %s", entry, err)
                    
            # Local file path
            else:
                path = entry
                if not os.path.isabs(path):
                    path = self.hass.config.path(path)
                    
                if os.path.exists(path):
                    try:
                        def read_file(file_path):
                            with open(file_path, "rb") as f:
                                return f.read()
                        
                        content = await self.hass.async_add_executor_job(read_file, path)
                        filename = os.path.basename(path)
                        content_type = "image/jpeg"
                        if filename.endswith(".png"):
                            content_type = "image/png"
                        elif filename.endswith(".gif"):
                            content_type = "image/gif"
                        attachments.append((filename, content, content_type))
                    except Exception as err:
                        _LOGGER.error("Failed to read local file %s: %s", path, err)
                else:
                    _LOGGER.error("Local image file does not exist: %s", path)
                    
        return attachments

    def _build_discord_payload(
        self, message: str, title: str | None = None, data: dict[str, Any] = None, attachments: list = None
    ) -> dict[str, Any]:
        """Construct the Discord webhook payload."""
        if data is None:
            data = {}
        if attachments is None:
            attachments = []
            
        payload: dict[str, Any] = {}
        
        # Mentions & pings
        mention_target = data.get("mention")
        if not mention_target and (data.get("critical") or data.get("priority") == "high"):
            mention_target = self._critical_ping
            
        # Determine username & avatar URL
        username = data.get("username") or self._default_username
        avatar_url = data.get("avatar_url") or self._default_avatar_url
        if username:
            payload["username"] = username
        if avatar_url:
            payload["avatar_url"] = avatar_url
            
        if data.get("tts"):
            payload["tts"] = True
            
        use_embed = (
            title is not None
            or "fields" in data
            or "color" in data
            or "footer" in data
            or len(attachments) > 0
            or "embeds" in data
        )

        if "embeds" in data:
            payload["embeds"] = data["embeds"]
            if mention_target in (PING_EVERYONE, PING_HERE):
                payload["content"] = f"@{mention_target}"
            elif mention_target and mention_target != PING_NONE:
                payload["content"] = mention_target
        elif use_embed:
            embed: dict[str, Any] = {
                "description": message,
            }
            if title:
                embed["title"] = title
                
            color_val = data.get("color")
            if color_val:
                if isinstance(color_val, str):
                    color_val = color_val.lstrip("#")
                    try:
                        embed["color"] = int(color_val, 16)
                    except ValueError:
                        embed["color"] = 3447003
                elif isinstance(color_val, int):
                    embed["color"] = color_val
            else:
                if data.get("critical") or mention_target in (PING_EVERYONE, PING_HERE):
                    embed["color"] = 15548997  # Red (0xED4245)
                else:
                    embed["color"] = 5818482  # Blurple (0x5865F2)
                    
            if "fields" in data:
                embed["fields"] = data["fields"]
                
            if "thumbnail" in data:
                embed["thumbnail"] = {"url": data["thumbnail"]}
                
            if "footer" in data:
                if isinstance(data["footer"], dict):
                    embed["footer"] = data["footer"]
                else:
                    embed["footer"] = {"text": str(data["footer"])}
                    
            if data.get("timestamp", True):
                embed["timestamp"] = datetime.utcnow().isoformat() + "Z"
                
            if attachments:
                embed["image"] = {"url": f"attachment://{attachments[0][0]}"}
                
            payload["embeds"] = [embed]
            
            if mention_target in (PING_EVERYONE, PING_HERE):
                payload["content"] = f"@{mention_target}"
            elif mention_target and mention_target != PING_NONE:
                payload["content"] = mention_target
        else:
            if mention_target in (PING_EVERYONE, PING_HERE):
                payload["content"] = f"@{mention_target}\n{message}"
            elif mention_target and mention_target != PING_NONE:
                payload["content"] = f"{mention_target}\n{message}"
            else:
                payload["content"] = message
                
        return payload

    def _build_custom_payload(self, message: str, title: str | None = None, data: dict[str, Any] = None) -> dict | str:
        """Construct the Custom webhook payload using Jinja2 rendering."""
        if data is None:
            data = {}
            
        try:
            rendered = template.Template(self._custom_payload, self.hass).async_render(
                variables={
                    "message": message,
                    "title": title,
                    "data": data,
                }
            )
            try:
                return json.loads(rendered)
            except json.JSONDecodeError:
                return rendered
        except Exception as err:
            _LOGGER.error("Error rendering custom payload template: %s", err)
            return {"message": message, "title": title, "data": data}

    async def _async_send_webhook(
        self, payload: dict[str, Any] | str, headers: dict[str, str] | None, attachments: list[tuple[str, bytes, str]]
    ) -> None:
        """Send the webhook request."""
        session = async_get_clientsession(self.hass)
        
        req_headers = {}
        if headers:
            req_headers.update(headers)
            
        try:
            if attachments:
                form_data = aiohttp.FormData()
                
                if isinstance(payload, str):
                    if self._webhook_type == WEBHOOK_TYPE_DISCORD:
                        form_data.add_field("payload_json", payload)
                    else:
                        form_data.add_field("payload", payload)
                else:
                    json_str = json.dumps(payload)
                    if self._webhook_type == WEBHOOK_TYPE_DISCORD:
                        form_data.add_field("payload_json", json_str)
                    else:
                        form_data.add_field("payload", json_str)
                        
                for idx, (filename, content, content_type) in enumerate(attachments):
                    field_name = f"files[{idx}]" if self._webhook_type == WEBHOOK_TYPE_DISCORD else f"file{idx}"
                    form_data.add_field(
                        field_name,
                        content,
                        filename=filename,
                        content_type=content_type
                    )
                    
                async with session.post(self._webhook_url, data=form_data, headers=req_headers, timeout=15) as response:
                    if response.status not in (200, 201, 204):
                        body = await response.text()
                        _LOGGER.error("Failed to send webhook to %s (Status: %s): %s", self._webhook_url, response.status, body)
                    else:
                        _LOGGER.debug("Successfully sent webhook with attachments to %s", self._webhook_url)
            else:
                if "Content-Type" not in req_headers:
                    req_headers["Content-Type"] = "application/json"
                    
                if isinstance(payload, str):
                    data = payload
                else:
                    data = json.dumps(payload)
                    
                async with session.post(self._webhook_url, data=data, headers=req_headers, timeout=15) as response:
                    if response.status not in (200, 201, 204):
                        body = await response.text()
                        _LOGGER.error("Failed to send webhook to %s (Status: %s): %s", self._webhook_url, response.status, body)
                    else:
                        _LOGGER.debug("Successfully sent webhook to %s", self._webhook_url)
                        
        except Exception as err:
            _LOGGER.error("Error sending webhook: %s", err)
