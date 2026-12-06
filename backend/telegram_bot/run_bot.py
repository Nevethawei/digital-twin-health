"""Run the WellWish Health Assistant Telegram bot."""

import logging

from .bot import build_app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    application = build_app()
    logging.getLogger(__name__).info("WellWish Health Assistant is starting.")
    application.run_polling()


if __name__ == "__main__":
    main()
