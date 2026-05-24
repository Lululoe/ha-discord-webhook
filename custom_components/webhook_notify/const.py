"""Constants for the Webhook Notifier integration."""

DOMAIN = "webhook_notify"

CONF_WEBHOOK_URL = "webhook_url"
CONF_WEBHOOK_TYPE = "webhook_type"
CONF_CRITICAL_PING = "critical_ping"
CONF_DEFAULT_USERNAME = "default_username"
CONF_DEFAULT_AVATAR_URL = "default_avatar_url"
CONF_CUSTOM_HEADERS = "custom_headers"
CONF_CUSTOM_PAYLOAD = "custom_payload"

WEBHOOK_TYPE_DISCORD = "discord"
WEBHOOK_TYPE_CUSTOM = "custom"

PING_NONE = "none"
PING_EVERYONE = "everyone"
PING_HERE = "here"
