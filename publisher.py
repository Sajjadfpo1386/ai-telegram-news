import json
import logging
import mimetypes
import requests

from album_builder import build_media_group, close_album_files

VERSION = "1.1"
REQUEST_TIMEOUT = 120
log = logging.getLogger("south-graphics.publisher")


def publish_album(images, caption, bot_token, channel_id):
    """Publish one image with sendPhoto or 2-5 images as a Telegram album."""
    bot_token = str(bot_token or "").strip()
    channel_id = str(channel_id or "").strip()
    if not bot_token:
        raise ValueError("BOT_TOKEN is missing.")
    if not channel_id:
        raise ValueError("CHANNEL_ID is missing.")
    if not isinstance(images, (list, tuple)) or not 1 <= len(images) <= 5:
        raise ValueError("A post must contain between one and five images.")
    if not caption or not str(caption).strip():
        raise ValueError("Caption cannot be empty.")

    if len(images) == 1:
        image_file, extension = images[0]
        extension = str(extension or ".jpg")
        mime = mimetypes.guess_type("image" + extension)[0] or "image/jpeg"
        image_file.seek(0)
        url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
        response = requests.post(
            url,
            data={"chat_id": channel_id, "caption": caption[:1024], "parse_mode": "HTML"},
            files={"photo": (f"south_graphics{extension}", image_file, mime)},
            timeout=REQUEST_TIMEOUT,
        )
        try:
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise RuntimeError(f"Telegram sendPhoto failed: {response.text[:1000]}") from exc
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram rejected photo: {payload}")
        message = payload.get("result", {})
        message_id = message.get("message_id")
        log.info("Single image published. Message ID: %s", message_id)
        return {"success": True, "message_ids": [message_id], "count": 1, "chat": channel_id}

    payload, files = build_media_group(images, caption)
    url = f"https://api.telegram.org/bot{bot_token}/sendMediaGroup"
    try:
        response = requests.post(
            url, data={"chat_id": channel_id, **payload}, files=files,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError("Telegram API rejected album: " + str(result))
        messages = result.get("result", [])
        if len(messages) != len(images):
            raise RuntimeError(
                f"Telegram confirmed {len(messages)} of {len(images)} images."
            )
        message_ids = [message.get("message_id") for message in messages]
        log.info("Album published with %d images. IDs: %s", len(messages), message_ids)
        return {"success": True, "message_ids": message_ids, "count": len(messages), "chat": channel_id}
    finally:
        close_album_files(files)
