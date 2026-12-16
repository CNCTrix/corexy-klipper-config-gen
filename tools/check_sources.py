"""Check the provenance links recorded in ``data/*.json``.

    python tools/check_sources.py             # check every source
    python tools/check_sources.py --list      # show what would be checked

Every provenance field is checked: ``sources`` lists and the singular ``source``
and ``temperature_source`` keys used by components, probes and motors. An entry
is either an absolute http(s) URL or a path relative to the repository (for
example ``reference/toolhead/ebb-can-v1.0.cfg``); free-text notes such as
``community designs`` are ignored. URLs must answer: 404 and 410 mean the page
is gone and fail the check, as do network errors and statuses that are not a
success. A host that blocks automated requests (403, 429, 503, ...) passes only
when it is listed in ``tools/source_link_allowlist.json`` with a reason.
Reference files must exist in the checkout.

The weekly ``source-links`` workflow runs this so provenance cannot rot
silently.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ALLOWLIST = Path(__file__).resolve().parent / "source_link_allowlist.json"
URL_PREFIXES = ("http://", "https://")
DEAD_STATUSES = {404, 410}
USER_AGENT = (
    "corexy-klipper-config-gen-source-check "
    "(+https://github.com/CNCTrix/corexy-klipper-config-gen)"
)
RETRY_DELAY = 1.0
RETRY_STATUSES = {408, 425, 429, 500, 502, 503, 504}


def _record(text: object, context: str, urls: dict, paths: dict) -> None:
    """Sort one provenance entry into URLs, reference files or prose."""

    value = str(text).strip()
    if value.startswith(URL_PREFIXES):
        urls.setdefault(value, set()).add(context)
    elif value.startswith("reference/"):
        paths.setdefault(value, set()).add(context)
    # Anything else is a note such as "community designs", not a link.


def _walk(node: object, file_name: str, context: str, urls: dict, paths: dict) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("id"), str):
            context = f"{file_name}:{node['id']}"
        for key, value in node.items():
            if key == "sources" and isinstance(value, list):
                for entry in value:
                    _record(entry, context, urls, paths)
            elif key in ("source", "temperature_source") and isinstance(value, str):
                _record(value, context, urls, paths)
            else:
                _walk(value, file_name, context, urls, paths)
    elif isinstance(node, list):
        for item in node:
            _walk(item, file_name, context, urls, paths)


def collect_sources(data_dir: Path | str = DATA_DIR) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Return ``(urls, reference_paths)`` found in the JSON catalogs."""

    urls: dict[str, set[str]] = {}
    paths: dict[str, set[str]] = {}
    for source_file in sorted(Path(data_dir).glob("*.json")):
        document = json.loads(source_file.read_text(encoding="utf-8"))
        _walk(document, f"data/{source_file.name}", "", urls, paths)
    return urls, paths


def load_allowlist(path: Path | str = ALLOWLIST) -> dict[str, dict[str, object]]:
    """Return ``host -> {"reason": str, "review_after": date or None}`` for hosts allowed to block automated requests.

    A ``review_after`` date must be a valid ISO date; once today is past it the
    allowance expires and the check fails again, so allowances are revisited
    instead of becoming permanent.
    """

    target = Path(path)
    if not target.exists():
        return {}
    document = json.loads(target.read_text(encoding="utf-8"))
    hosts: dict[str, dict[str, object]] = {}
    for entry in document.get("allow", []):
        host = str(entry.get("host", "")).strip().lower()
        if not host:
            raise ValueError(f"{target}: every allow entry needs a host")
        reason = str(entry.get("reason", "")).strip()
        review_raw = str(entry.get("review_after") or "").strip()
        review_after = None
        if review_raw:
            try:
                review_after = date.fromisoformat(review_raw)
            except ValueError as exc:
                raise ValueError(
                    f"{target}: review_after {review_raw!r} for {host!r} is not a valid ISO date"
                ) from exc
        hosts[normalise_host(host)] = {"reason": reason, "review_after": review_after}
    return hosts


def normalise_host(host: str) -> str:
    host = host.strip().lower()
    return host[4:] if host.startswith("www.") else host


def host_of(url: str) -> str:
    return normalise_host(urlparse(url).netloc)


def fetch_status(
    url: str,
    timeout: float = 15.0,
    attempts: int = 3,
    opener=urllib.request.urlopen,
    delay: float = RETRY_DELAY,
) -> tuple[int | None, str]:
    """Fetch ``url`` and return ``(status, error)``; ``status`` is None on failure."""

    status: int | None = None
    error = "no attempt was made"
    for attempt in range(attempts):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
        try:
            with opener(request, timeout=timeout) as response:
                return int(response.status), ""
        except urllib.error.HTTPError as exc:
            status, error = int(exc.code), f"HTTP {exc.code}"
            if status not in RETRY_STATUSES:
                break
        except Exception as exc:  # URLError, socket timeouts, TLS and DNS failures
            status, error = None, f"{type(exc).__name__}: {exc}"
        if attempt + 1 < attempts:
            time.sleep(delay * (attempt + 1))
    return status, error


def classify(
    url: str,
    status: int | None,
    error: str,
    allowlist: dict[str, dict[str, object]],
    today: date | None = None,
) -> tuple[str, str]:
    """Return ``(state, detail)`` for one URL: ok, dead, allowed, expired, blocked, unreachable.

    An allowlisted host passes as ``allowed`` unless its ``review_after`` date
    has passed, in which case it is ``expired`` and fails the check. Dead pages
    (404/410) are never excused by the allowlist.
    """

    if today is None:
        today = date.today()
    if status is not None and 200 <= status < 300:
        return "ok", ""
    if status in DEAD_STATUSES:
        return "dead", f"HTTP {status}"
    host = host_of(url)
    entry = allowlist.get(host)
    if entry is not None:
        review_after = entry.get("review_after")
        if review_after is not None and today > review_after:
            return (
                "expired",
                f"allowance for {host} expired on {review_after.isoformat()}; "
                "renew or remove it",
            )
        return "allowed", entry.get("reason", "")
    if status is None:
        return "unreachable", error
    return "blocked", f"HTTP {status}"


def missing_references(paths: dict[str, set[str]], root: Path | str = ROOT) -> list[str]:
    base = Path(root)
    return sorted(path for path in paths if not (base / path).exists())


def run(
    data_dir: Path | str = DATA_DIR,
    allowlist_path: Path | str = ALLOWLIST,
    timeout: float = 15.0,
    fetcher=fetch_status,
) -> dict[str, object]:
    """Check every source and return a summary with per-URL results."""

    urls, paths = collect_sources(data_dir)
    allowlist = load_allowlist(allowlist_path)
    results = []
    for url in sorted(urls):
        status, error = fetcher(url, timeout=timeout)
        state, detail = classify(url, status, error, allowlist)
        results.append(
            {
                "url": url,
                "state": state,
                "detail": detail,
                "status": status,
                "used_by": sorted(urls[url]),
            }
        )
    return {
        "urls": results,
        "references": paths,
        "missing": missing_references(paths),
    }


def failures(summary: dict[str, object]) -> list[str]:
    problems = []
    for result in summary["urls"]:  # type: ignore[index]
        if result["state"] in {"dead", "blocked", "unreachable", "expired"}:
            problems.append(f"{result['url']} ({result['state']}: {result['detail']})")
    for path in summary["missing"]:  # type: ignore[index]
        problems.append(f"{path} (missing reference file)")
    return problems


def main(argv: list[str] | None = None, fetcher=fetch_status) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default=str(DATA_DIR), help="catalog directory")
    parser.add_argument("--allowlist", default=str(ALLOWLIST), help="allowlist JSON file")
    parser.add_argument("--timeout", type=float, default=15.0, help="per-request timeout in seconds")
    parser.add_argument("--list", action="store_true", help="print the sources without fetching them")
    parser.add_argument(
        "--write-status",
        metavar="PATH",
        help="record the check date and counts for docs/HARDWARE.md",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    if args.list:
        urls, paths = collect_sources(args.data_dir)
        for url in sorted(urls):
            print(f"url     {url}  ({', '.join(sorted(urls[url]))})")
        for path in sorted(paths):
            print(f"file    {path}  ({', '.join(sorted(paths[path]))})")
        return 0

    summary = run(args.data_dir, args.allowlist, args.timeout, fetcher)
    results = summary["urls"]
    users = {result["state"]: 0 for result in results}
    for result in results:
        if result["state"] == "ok":
            continue
        detail = f" ({result['detail']})" if result["detail"] else ""
        print(f"{result['state'].upper():11} {result['url']}{detail}")
        if result["state"] == "allowed":
            print(f"            allowlisted: {result['used_by'][0]}")
    for result in results:
        users[result["state"]] += 1
    for path in summary["missing"]:
        print(f"MISSING     {path}")
    print(
        f"{len(results)} URLs: "
        f"{users.get('ok', 0)} ok, {users.get('allowed', 0)} allowlisted, "
        f"{users.get('dead', 0)} dead, {users.get('blocked', 0)} blocked, "
        f"{users.get('unreachable', 0)} unreachable"
    )
    references = summary["references"]
    print(f"{len(references)} reference files: {len(summary['missing'])} missing")

    problems = failures(summary)
    if args.write_status:
        counts = {state: users.get(state, 0) for state in ("ok", "allowed", "dead", "blocked", "unreachable")}
        status = {
            "checked": date.today().isoformat(),
            "urls": len(results),
            **counts,
            "references": len(references),
            "missing": sorted(summary["missing"]),
            "problems": problems,
        }
        target = Path(args.write_status)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(status, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"wrote {target}")
    if problems:
        print(f"\n{len(problems)} source link(s) need attention", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
