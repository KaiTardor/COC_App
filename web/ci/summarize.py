"""Print the operational publication summary for the GitHub Actions step."""

import json
import os
from pathlib import Path

from web.ops import summary


def main():
    path = Path(os.environ.get("PUBLICATION_RECORD", ""))
    if not path.is_file():
        print("## Web publication\n\nNo operational record was produced.")
        return
    print(summary(json.loads(path.read_bytes())))


if __name__ == "__main__":
    main()
