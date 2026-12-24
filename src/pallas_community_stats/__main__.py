import uvicorn

from pallas_community_stats.app import create_app
from pallas_community_stats.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level="info",
        # Rate limiting validates the original socket peer and forwarding chain itself.
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
