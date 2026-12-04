# South Graphics Publisher

Telegram publisher for reusable graphic-design images from Wikimedia Commons.

## Setup

1. Add the Telegram bot token as GitHub Actions secret `BOT_TOKEN`.
2. Ensure the bot is an administrator in `@SouthGraphicsnews` (or set `CHANNEL_ID`).
3. Run the `South Graphics Publisher` workflow manually, or let its 15-minute schedule run.

The workflow is configured for real publishing (`TEST_MODE=false`) and sends up to one post per run. A post may contain 1–5 images; failed image downloads are skipped rather than cancelling the whole post. A post is not sent if no image can be downloaded.

Only Wikimedia Commons items with supported license metadata and creator/source attribution are selected. Metadata checks are not a legal guarantee that a license was applied by an authorized rights holder; review source pages when needed.
