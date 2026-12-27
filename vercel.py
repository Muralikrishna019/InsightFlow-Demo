"""Optional same-origin API routing for a Vercel frontend and a Render backend."""

import argparse
import json
import re
from pathlib import Path


def config(origin):
    target = origin.removesuffix("/")
    if not re.fullmatch(
        r"https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.onrender\.com", target
    ):
        raise ValueError(
            "Use your own HTTPS Render service origin with no credentials or path."
        )
    return {
        "rewrites": [{"source": "/api/:path*", "destination": target + "/api/:path*"}]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    try:
        data = config(args.origin)
    except ValueError as error:
        parser.error(str(error))
    path = Path(__file__).parent / "frontend" / "vercel.json"
    if path.exists():
        parser.error(
            "A vercel.json already exists. Review that file before changing API origins."
        )
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print("Created", path)
    print("No deployment or network request has been made.")


if __name__ == "__main__":
    main()
