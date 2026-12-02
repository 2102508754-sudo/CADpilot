"""Submit a CAD prompt to n8n and print its webhook result."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DEFAULT_WEBHOOK = "http://127.0.0.1:5678/webhook/cadpilot-generate"


def submit_prompt(prompt: str, webhook: str = DEFAULT_WEBHOOK) -> tuple[int, dict]:
    """Return the webhook status and JSON result, including workflow errors."""
    request = Request(
        webhook,
        data=json.dumps({"prompt": prompt}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        response = urlopen(request, timeout=220)
    except HTTPError as exc:
        response = exc
    with response:
        result = json.load(response)
        if not isinstance(result, dict):
            raise ValueError("n8n did not return a JSON object")
        return response.status, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", help="CAD instructions in natural language")
    parser.add_argument("--webhook", default=DEFAULT_WEBHOOK, help="n8n production or test URL")
    args = parser.parse_args()

    try:
        status, result = submit_prompt(args.prompt, args.webhook)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Could not read the n8n webhook response: {exc}\n")
    print(json.dumps(result, indent=2))
    if status != 200 or result.get("status") != "completed":
        parser.exit(1, f"CAD workflow did not complete (HTTP {status}).\n")


if __name__ == "__main__":
    main()
