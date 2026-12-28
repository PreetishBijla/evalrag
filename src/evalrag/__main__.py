import asyncio
import sys

import uvicorn


def main() -> None:
    server = uvicorn.Server(uvicorn.Config("evalrag.main:app", port=8000))
    # psycopg's async mode cannot use Windows' default ProactorEventLoop.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(server.serve(), loop_factory=factory)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass  # Ctrl+C: the server has already shut down
