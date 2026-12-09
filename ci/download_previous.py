import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def main() -> None:
    out = Path(sys.argv[1])
    ref = urllib.parse.quote(os.environ["CI_COMMIT_REF_NAME"], safe="")
    url = (
        f"{os.environ['CI_API_V4_URL']}/projects/{os.environ['CI_PROJECT_ID']}"
        f"/jobs/artifacts/{ref}/raw/{out.name}"
        f"?job={urllib.parse.quote(os.environ['CI_JOB_NAME'])}"
        "&search_recent_successful_pipelines=true"
    )
    request = urllib.request.Request(url, headers={"JOB-TOKEN": os.environ["CI_JOB_TOKEN"]})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            out.write_bytes(response.read())
    except (urllib.error.URLError, OSError) as e:
        print(f"no previous {out.name}: {e}", file=sys.stderr)
        return
    print(f"downloaded previous {out.name}", file=sys.stderr)


if __name__ == "__main__":
    main()
