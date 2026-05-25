# Home Assistant Webhook Notifier Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)

A flexible Home Assistant integration that creates `notify` entities targeting webhooks. It supports out-of-the-box Discord formatting (rich embeds, mentions, field mapping) as well as custom JSON payloads rendered dynamically via Home Assistant's Jinja2 template engine.

---

## Features

*   **Discord Webhook Template**: Rich embeds, custom usernames/avatars, text-to-speech, and automatic timestamp insertion.
*   **Custom JSON Payload Template**: Define your own JSON schemas and dynamic headers, rendered using Home Assistant's native Jinja2 engine (allowing lookup of states, attributes, and variables).
*   **Urgent & Critical Notifications**: Preconfigured `@everyone` or `@here` mentions for Discord, or custom roles/users targets.
*   **Camera & Image Snapshots**: Dynamic retrieval of camera stills and file paths, uploaded via `multipart/form-data` and referenced automatically inside your Discord embeds (`attachment://filename.jpg`).
*   **100% UI-Configurable**: Intuitive Setup Flow and Options Flow to configure and reload settings dynamically without restarting Home Assistant.

---

## Installation

### Installation via HACS (Custom Repository)

1. Open **HACS** in your Home Assistant sidebar.
2. Click the three dots in the top-right corner and select **Custom repositories**.
3. Paste the URL of this repository: `https://github.com/Lululoe/ha-discord-webhook`
4. Choose **Integration** as the Category and click **Add**.
5. Find **Webhook Notifier** in HACS and click **Download**.
6. Restart Home Assistant.

---

## Configuration

1. Go to **Settings > Devices & Services** in the Home Assistant UI.
2. Click **+ Add Integration** in the bottom right.
3. Search for **Webhook Notifier** and follow the step-by-step setup:
   *   **Discord Template**: Input your webhook URL and customize default usernames, avatars, or global critical ping targets.
   *   **Custom Schema**: Input your endpoint URL, optional JSON headers, and your Jinja2-rendered JSON template (e.g. `{"content": "{{ message }}", "temp": "{{ states('sensor.temperature') }}"}`).

> [!TIP]
> You can click **Configure** on the integration card at any time to modify your webhook parameters or swap templates on-the-fly.

---

## Service Usage & Examples

Trigger notifications using either the generic `notify.notify` service (message and optional title) or the more feature‑rich `notify.send_message` action for this integration.

### Discord Webhook with Embed & Fields
```yaml
action: notify.send_message
target:
  entity_id: notify.discord_webhook_notifier
data:
  title: "🏠 Security Alert"
  message: "Motion has been detected in the living room!"
  data:
    color: "#FF5733"
    fields:
      - name: "Sensor"
        value: "binary_sensor.living_room_motion"
        inline: true
      - name: "Battery"
        value: "92%"
        inline: true
    footer: "Security System"
```

### Discord Webhook with Camera Snapshot (Multipart Upload)
```yaml
action: notify.send_message
target:
  entity_id: notify.discord_webhook_notifier
data:
  title: "📹 Front Door Activity"
  message: "Someone is at the front door!"
  data:
    camera: camera.front_door
    critical: true
```
*Note: This grabs the current image from the camera, uploads it as a file attachment, and displays it as the main image inside the Discord embed.*

### Custom Schema Webhook (Jinja2 Rendered)
If you set up a custom notifier, you can specify dynamic payloads in your configuration:
```json
{
  "event": "ha_notification",
  "text": "{{ message }}",
  "meta": {
    "title": "{{ title }}",
    "timestamp": "{{ now().isoformat() }}",
    "device_status": "{{ data.status | default('unknown') }}"
  }
}
```
And trigger it using:
```yaml
action: notify.send_message
target:
  entity_id: notify.custom_webhook_notifier
data:
  title: "Server Warning"
  message: "NAS storage space is running low!"
  data:
    status: "warning"
```
