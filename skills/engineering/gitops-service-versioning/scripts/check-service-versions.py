#!/usr/bin/env python3
"""
Generate a lightweight service version registry from GitOps deployment files.

This script is intentionally generic:
- scans repository files for container image declarations;
- captures every image occurrence, including multi-task jobs;
- resolves simple Jinja variables such as "{{ docker_image_name }}";
- compares tags with Docker Hub or GHCR when possible;
- writes a Markdown registry suitable for review and documentation.

Usage:
    python3 check-service-versions.py --root /path/to/repo
    python3 check-service-versions.py --root . --output SERVICES_VERSIONS.md --no-upstream
"""

from __future__ import annotations

import argparse
import json
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


DEFAULT_GLOBS = (
    "templates/**/*.hcl",
    "templates/**/*.hcl.j2",
    "deploy/**/*.hcl",
    "deploy/**/*.hcl.j2",
    "playbooks/**/*.yml",
    "playbooks/**/*.yaml",
    "**/*.nomad",
    "**/*.nomad.hcl",
    "**/*.nomad.hcl.j2",
)

IMAGE_PATTERNS = (
    re.compile(r'image\s*=\s*"(?P<image>[^"]+)"'),
    re.compile(r"image\s*=\s*'(?P<image>[^']+)'"),
    re.compile(r'image\s*:\s*"(?P<image>[^"]+)"'),
    re.compile(r"image\s*:\s*'(?P<image>[^']+)'"),
    re.compile(r"image\s*:\s*(?P<image>[^\s#]+)"),
)
TASK_PATTERN = re.compile(r'\btask\s+"(?P<task>[^"]+)"')
JINJA_VAR_PATTERN = re.compile(r"^\{\{\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\}\}$")
VERSION_TAG_PATTERN = re.compile(r"^v?\d+(?:[.\-]\d+)*(?:[.\-][A-Za-z0-9]+)*$")
MOVING_TAGS = {"latest", "main", "master", "stable", "nightly", "canary", "main-stable"}
HEADERS = {"User-Agent": "bpstrat-gitops-service-versioning/1.0"}


@dataclass(frozen=True)
class ImageRef:
    repository: str
    version: str
    is_digest: bool = False


@dataclass(frozen=True)
class ServiceImage:
    service: str
    runtime: str
    source: str
    image: str
    current: str
    upstream: str
    status: str


def http_json(url: str, headers: dict[str, str] | None = None) -> dict | None:
    req_headers = dict(HEADERS)
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        context = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=12, context=context) as response:
            body = response.read().decode("utf-8", "ignore")
            return json.loads(body) if body else {}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ssl.SSLError):
        return None


def parse_image_ref(raw: str) -> ImageRef | None:
    image = raw.strip().strip('"').strip("'")
    if not image or image.startswith("$"):
        return None

    if "@sha256:" in image:
        repository, digest = image.split("@sha256:", 1)
        return ImageRef(repository=repository, version=f"sha256:{digest}", is_digest=True)

    slash = image.rfind("/")
    colon = image.rfind(":")
    if colon > slash:
        return ImageRef(repository=image[:colon], version=image[colon + 1 :])

    return ImageRef(repository=image, version="Unknown")


def version_sort_key(tag: str) -> tuple:
    cleaned = tag.lower().lstrip("v")
    parts = re.split(r"[.\-+_]", cleaned)
    key: list[tuple[int, int | str]] = []
    for part in parts:
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return tuple(key)


def choose_latest_tag(tags: Iterable[str]) -> str | None:
    candidates = [
        tag
        for tag in tags
        if tag not in MOVING_TAGS and VERSION_TAG_PATTERN.match(tag)
    ]
    if not candidates:
        return None
    return sorted(candidates, key=version_sort_key)[-1]


def docker_hub_latest(repository: str) -> str | None:
    repo = repository if "/" in repository else f"library/{repository}"
    data = http_json(f"https://hub.docker.com/v2/repositories/{repo}/tags/?page_size=100")
    if not data:
        return None
    tags = [item.get("name") for item in data.get("results", []) if item.get("name")]
    return choose_latest_tag(tags)


def ghcr_latest(repository: str) -> str | None:
    repo = repository.removeprefix("ghcr.io/")
    token_data = http_json(
        f"https://ghcr.io/token?service=ghcr.io&scope=repository:{repo}:pull"
    )
    if not token_data:
        return None
    token = token_data.get("token") or token_data.get("access_token")
    if not token:
        return None
    tags_data = http_json(
        f"https://ghcr.io/v2/{repo}/tags/list",
        headers={"Authorization": f"Bearer {token}"},
    )
    if not tags_data:
        return None
    return choose_latest_tag(tags_data.get("tags", []))


def upstream_latest(repository: str) -> str:
    if repository.startswith("ghcr.io/"):
        return ghcr_latest(repository) or "Unknown"
    return docker_hub_latest(repository) or "Unknown"


def normalize(version: str) -> str:
    if version == "Unknown":
        return version
    cleaned = version.lower().lstrip("v").split("+", 1)[0]
    for suffix in ("-alpine", "-ubuntu", "-debian", "-distroless", "-fpm"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned


def status_for(current: str, upstream: str, is_digest: bool) -> str:
    if current == "Unknown":
        return "Local version unknown"
    if is_digest:
        return "Pinned by digest"
    if current in MOVING_TAGS:
        return "Using moving tag"
    if upstream == "Unknown":
        return "Upstream unknown"
    if normalize(current) == normalize(upstream):
        return "Up to date"
    return "Update available"


def discover_files(root: Path, globs: Iterable[str]) -> list[Path]:
    files: set[Path] = set()
    ignored_dirs = {".git", ".venv", "node_modules", "vendor", "_site"}
    for pattern in globs:
        for path in root.glob(pattern):
            if not path.is_file():
                continue
            if any(part in ignored_dirs for part in path.parts):
                continue
            files.add(path)
    return sorted(files)


def service_name_from_path(path: Path) -> str:
    name = path.name
    for suffix in (".nomad.hcl.j2", ".nomad.hcl", ".hcl.j2", ".yaml", ".yml", ".hcl"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return path.stem


def task_before(content: str, position: int) -> str | None:
    matches = list(TASK_PATTERN.finditer(content[:position]))
    if not matches:
        return None
    return matches[-1].group("task")


def collect_simple_vars(root: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    var_pattern = re.compile(r"^\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*:\s*[\"'](?P<value>[^\"']+)[\"']\s*$")
    for path in discover_files(root, ("**/*.yml", "**/*.yaml")):
        try:
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                match = var_pattern.match(line)
                if match:
                    values.setdefault(match.group("name"), match.group("value"))
        except OSError:
            continue
    return values


def image_matches(content: str) -> list[re.Match]:
    matches = []
    seen: set[tuple[int, int]] = set()
    for pattern in IMAGE_PATTERNS:
        for match in pattern.finditer(content):
            span = match.span("image")
            if span in seen:
                continue
            seen.add(span)
            matches.append(match)
    return sorted(matches, key=lambda item: item.start("image"))


def collect_images(root: Path, globs: Iterable[str], check_upstream: bool) -> list[ServiceImage]:
    simple_vars = collect_simple_vars(root)
    rows: list[ServiceImage] = []

    for path in discover_files(root, globs):
        content = path.read_text(encoding="utf-8", errors="ignore")
        matches = image_matches(content)
        if not matches:
            continue

        base_service = service_name_from_path(path)
        multi_image = len(matches) > 1

        for match in matches:
            raw_image = match.group("image").strip()
            source_image = raw_image
            var_match = JINJA_VAR_PATTERN.match(raw_image)
            if var_match:
                source_image = simple_vars.get(var_match.group("name"), raw_image)

            parsed = parse_image_ref(source_image)
            task = task_before(content, match.start("image"))
            service = base_service
            if multi_image:
                service = f"{base_service}/{task or parsed.repository.split('/')[-1] if parsed else 'image'}"

            if not parsed:
                rows.append(
                    ServiceImage(
                        service=service,
                        runtime="GitOps",
                        source=str(path.relative_to(root)),
                        image=source_image,
                        current="Unknown",
                        upstream="Unknown",
                        status="Unresolved image",
                    )
                )
                continue

            upstream = "Unknown" if not check_upstream else upstream_latest(parsed.repository)
            rows.append(
                ServiceImage(
                    service=service,
                    runtime="GitOps",
                    source=str(path.relative_to(root)),
                    image=parsed.repository,
                    current=parsed.version,
                    upstream=upstream,
                    status=status_for(parsed.version, upstream, parsed.is_digest),
                )
            )

    return sorted(rows, key=lambda row: (row.service, row.image, row.source))


def write_markdown(rows: list[ServiceImage], output: Path) -> None:
    with output.open("w", encoding="utf-8") as file:
        file.write("# Service Version Registry\n\n")
        file.write("| Service | Runtime | Image/Repo | Local/Desired | Upstream Latest | Status | Source |\n")
        file.write("|---|---|---|---|---|---|---|\n")
        for row in rows:
            file.write(
                f"| {row.service} | {row.runtime} | `{row.image}` | `{row.current}` | "
                f"`{row.upstream}` | {row.status} | `{row.source}` |\n"
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Repository root to scan.")
    parser.add_argument("--output", default="SERVICES_VERSIONS.md", help="Markdown output path.")
    parser.add_argument(
        "--glob",
        action="append",
        dest="globs",
        help="Additional glob to scan. Can be passed more than once.",
    )
    parser.add_argument(
        "--no-upstream",
        action="store_true",
        help="Skip Docker Hub/GHCR lookups and only generate local inventory.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = Path(args.root).resolve()
    globs = tuple(args.globs or DEFAULT_GLOBS)
    rows = collect_images(root, globs, check_upstream=not args.no_upstream)
    output = Path(args.output)
    if not output.is_absolute():
        output = root / output
    write_markdown(rows, output)
    print(f"Wrote {len(rows)} image entries to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
