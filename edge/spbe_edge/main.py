"""`spbe-edge`: run the edge service. Binds 127.0.0.1 only, until PIN/JWT login lands (M4)."""

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="spbe-edge", description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(
        "spbe_edge.api.app:create_app_from_env", factory=True, host="127.0.0.1", port=args.port
    )
