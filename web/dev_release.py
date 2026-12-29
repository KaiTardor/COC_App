"""Assemble and verify the actual Cloudflare DEV asset tree; never contacts Cloudflare."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from .contract import ASSET_LIMIT
from .optimize import VERSION, load, package, packed_bytes
from .publish import public_audit
from .seo import EXTRA_ASSETS, write_site


SITE = Path(__file__).parent / "cloudflare"
CONFIG = SITE / "wrangler.dev.jsonc"
LIMIT = 20_000
SNAPSHOT = r"\d{8}T\d{6}Z-[a-f0-9]{8}"
HASH = r"[a-f0-9]{64}"
BUNDLE = re.compile(r"assets/(?:[A-Za-z0-9_-]+-[A-Za-z0-9_-]+\.(?:js|css)"
                    r"|silkscreen-latin-[A-Za-z0-9_-]+\.woff2|silkscreen-OFL-[A-Za-z0-9_-]+\.txt)")
PUBLIC = re.compile(
    rf"(?:index\.html|current\.json|frontend-assets\.json|robots\.txt|_headers|_redirects|{BUNDLE.pattern}"
    rf"|blobs/{HASH}\.json|versions/{SNAPSHOT}\.json)"
)
FORBIDDEN = re.compile(
    rb"(?i)(?:sourceMappingURL\s*=|BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|"
    rb"databricks_(?:host|token)|coc_activation_(?:url|token)|"
    rb"https?://[^/\"'\s]*(?:databricks\.(?:net|com)|coc-activation-[^/\"'\s]+)|"
    rb"dapi[a-f0-9]{32}\b|/Volumes/(?:dev|pro)_coc/)"
)
# Only the anonymous public request route of the matching environment may be
# embedded in its frontend bundles. DEV accepts only the DEV URL and PRO only
# the PRO URL; the exact path is required (no /activate, /admin/requests,
# query string or credentials).
PUBLIC_REQUEST = {
    "dev": re.compile(rb"""(["'`])https://coc-activation-dev\.clanreport\.workers\.dev/request\1"""),
    "pro": re.compile(rb"""(["'`])https://coc-activation-pro\.clanreport\.workers\.dev/request\1"""),
}


def capacity(count, limit, warn, critical):
    if not 0 < warn < critical < 100 or not 1 <= limit <= LIMIT:
        raise ValueError("Invalid asset capacity thresholds")
    if count > limit:
        raise ValueError(f"{count} paths exceed the validated limit of {limit}")
    fraction = count / limit * 100
    return {
        "limit": limit, "remaining": limit - count, "percent": round(fraction, 2),
        "status": "critical" if fraction >= critical else "warning" if fraction >= warn else "ok",
        "warn_percent": warn, "critical_percent": critical,
    }


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
                      allow_nan=False).encode("utf-8")


def release_identity(files, config=CONFIG):
    """Hash validated served bytes and configuration, excluding operational metadata."""
    return hashlib.sha256(canonical({
        "assets": files,
        "wrangler_config": hashlib.sha256(config.read_bytes()).hexdigest(),
    })).hexdigest()


def blob_references(paths, manifests, *, exact=True, fetch=None, include_compatibility_index=True):
    seen = set()
    visited = set()

    def visit(address, levels=0, *, include=True):
        if not isinstance(address, str) or not re.fullmatch(HASH, address):
            raise ValueError("Malformed content address")
        name = f"blobs/{address}.json"
        if name not in paths:
            if fetch is None:
                raise ValueError(f"Missing referenced blob: {name}")
            paths[name] = fetch(name)
        if include:
            seen.add(name)
        if (name, levels) in visited:
            return
        visited.add((name, levels))
        if levels:
            directory = load(paths[name])
            entries = directory.values() if isinstance(directory, dict) else directory
            for entry in entries:
                visit(entry, levels - 1)

    for data in manifests.values():
        for key in ("global", "coverage", "case"):
            visit(data[key])
        for config in data["search"].values():
            for key, depth in (("tag", 1), ("lex", 2), ("short", 2), ("grams", 2), ("counts", 1)):
                visit(config[key], depth)
        for address in data["profiles"].values():
            visit(address, 1)
        for layout in ("public_views", "retained_public_views", "retained_retained_public_views"):
            for address, encoding, *_ in data.get(layout, {}).values():
                if encoding not in (0, 1, 2):
                    raise ValueError("Invalid public view layout")
                visit(address, int(encoding != 0))
        for address in data.get("search_highlights", {}).values():
            visit(address)
        ranking = data["ranking"]
        visit(ranking["scopes"])
        for scope_key in ("retained_ranking_scopes", "retained_retained_ranking_scopes"):
            if scope_key in data:
                visit(data[scope_key])
        visit(ranking["selectors"], 1)
        for kind in ("clan", "player"):
            visit(ranking[kind]["aliases"])
            visit(ranking[kind]["cold"], 1)
            visit(ranking[kind]["hot"], 1)
        if index := data.get("compatibility_index"):
            visit(index, 1, include=include_compatibility_index)
    if exact and seen != {name for name in paths if name.startswith("blobs/")}:
        raise ValueError("Stage contains blobs not referenced by either retained manifest")
    return seen


def validate(stage, expected_ids, *, limit=LIMIT, warn=80, critical=90, environment="dev",
             blob_sizes=None):
    paths = {}
    sizes = {}
    hashes = {}
    for path in sorted(stage.rglob("*")):
        name = path.relative_to(stage).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {name}")
        if path.is_dir():
            continue
        if not path.is_file() or not (PUBLIC.fullmatch(name) or (environment == "pro" and name in EXTRA_ASSETS)):
            raise ValueError(f"Asset outside allowlist: {name}")
        data = path.read_bytes()
        if len(data) > ASSET_LIMIT:
            raise ValueError(f"Asset exceeds 25 MiB: {name}")
        # Only the anonymous public route of this environment may be embedded
        # in the frontend JavaScript; everything else stays audited.
        exception = PUBLIC_REQUEST.get(environment)
        audited = exception.sub(b'""', data) if (
            exception is not None and name.startswith("assets/") and name.endswith(".js")
        ) else data
        if FORBIDDEN.search(audited):
            raise ValueError(f"Possible private configuration or source map: {name}")
        content_hash = hashlib.sha256(data).hexdigest()
        if name.startswith("blobs/") and content_hash != path.stem:
            raise ValueError(f"Content-address mismatch: {name}")
        paths[name] = path
        hashes[name] = content_hash
        measured = (blob_sizes or {}).get(content_hash) if name.startswith("blobs/") else None
        # Reuse only the gzip estimate for identical bytes measured by the
        # current build. Security, capacity and integrity checks still read
        # every asset; blobs fetched from a live release are measured here.
        gzip_size = measured[1] if measured and measured[0] == len(data) else packed_bytes(data)
        sizes[name] = [len(data), gzip_size]
    required = {"index.html", "current.json", "robots.txt", "_headers", "_redirects"}
    if not required <= paths.keys() or not any(BUNDLE.fullmatch(name) for name in paths):
        raise ValueError("Incomplete static stage")
    if "frontend-assets.json" in paths and load(paths["frontend-assets.json"]) != sorted(
        name for name in paths if BUNDLE.fullmatch(name)
    ):
        raise ValueError("Invalid frontend asset inventory")
    if f'data-environment="{environment}"' not in paths["index.html"].read_text():
        raise ValueError("Frontend must be explicitly marked for the intended environment")
    manifests = {}
    for name in paths:
        if name.startswith("versions/"):
            manifest = load(paths[name])
            if manifest["snapshot_id"] != paths[name].stem or manifest["format_version"] != VERSION:
                raise ValueError("Invalid retained manifest")
            manifests[manifest["snapshot_id"]] = manifest
    if set(expected_ids) != set(manifests):
        raise ValueError("Unexpected retained snapshots")
    blob_references(paths, manifests)
    pointer = load(paths["current.json"])
    snapshot = pointer["snapshot_id"]
    if (snapshot not in manifests or pointer["format_version"] != VERSION
            or pointer["sha256"] != hashes[f"versions/{snapshot}.json"]):
        raise ValueError("Inconsistent current pointer")
    status = capacity(len(paths), limit, warn, critical)
    public_audit(stage)
    initial = {"index.html", "current.json", f"versions/{snapshot}.json", f"blobs/{manifests[snapshot]['global']}.json"}
    initial.update(re.findall(r'(?:src|href)="/(assets/[^"]+)"', paths["index.html"].read_text()))
    return {
        "snapshot_id": snapshot, "published_at_utc": manifests[snapshot]["published_at_utc"],
        "schema_version": VERSION, "retained": sorted(manifests),
        "paths": len(paths), "capacity": status,
        "largest": max(sizes, key=lambda n: sizes[n][0]),
        "largest_bytes": max(v[0] for v in sizes.values()),
        "raw": sum(v[0] for v in sizes.values()), "gzip_estimate": sum(v[1] for v in sizes.values()),
        "frontend": {k: v for k, v in sizes.items() if k == "index.html" or k.startswith("assets/")},
        "initial_gzip_estimate": sum(sizes[n][1] for n in initial),
        "initial_data_gzip_estimate": sum(sizes[n][1] for n in initial if n.endswith(".json")),
        "release_identity": release_identity(hashes),
        "manifest_sha256": pointer["sha256"],
    }


class LocalAssets:
    """Use a saved release as the compatibility source for offline validation."""

    def __init__(self, root):
        self.root = root

    def manifest(self, identifier):
        path = self.root / "versions" / f"{identifier}.json"
        if not path.is_file():
            return None
        manifest = load(path)
        if manifest["snapshot_id"] != identifier or manifest["format_version"] != VERSION:
            raise ValueError(f"Invalid retained manifest: {path.name}")
        return manifest

    def frontend_assets(self):
        names = sorted(f"assets/{path.name}" for path in (self.root / "assets").iterdir())
        if not all(BUNDLE.fullmatch(name) for name in names):
            raise ValueError("Unexpected local retained frontend bundle")
        return names

    def copy(self, name, stage):
        source = self.root / name
        target = stage / name
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Invalid local retained asset: {name}")
        if not target.exists():
            shutil.copyfile(source, target)
        elif target.read_bytes() != source.read_bytes():
            raise ValueError(f"Two frontend generations disagree about {name}")
        return target


def stage_release(current, previous, dist, output, gold_root, activate, retain_frontend, limits, *,
                  local_pro=False, live=None, catalog=None, environment=None):
    snapshots = [current, *([previous] if previous else [])]
    reports = [load(source / "report.json") for source in snapshots]
    if local_pro:
        catalog, environment = "pro_coc", "local-pro"
    else:
        catalog = catalog or "dev_coc"
        environment = environment or "dev"
    if any(report["catalog"] != catalog for report in reports):
        raise ValueError(f"Only verified {catalog} artifacts may enter this stage")
    ids = [r["snapshot_id"] for r in reports]
    if (activate or ids[0]) not in ids or not all(re.fullmatch(SNAPSHOT, key) for key in ids):
        raise ValueError("Requested snapshot is not in the retention set")
    if output.exists():
        raise FileExistsError(output)
    if live and retain_frontend:
        raise ValueError("Choose only one retained asset source")
    retained_source = live or (LocalAssets(retain_frontend) if retain_frontend else None)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".clan-{environment}-release-", dir=output.parent) as temp:
        site = Path(temp) / "site"
        data_stats = package(current, previous, site, gold_root)
        paths = {f"blobs/{path.name}": path for path in (site / "blobs").iterdir()}
        manifests = {}
        prior_indexes = set()
        for identifier in ids:
            path = site / "versions" / f"{identifier}.json"
            manifest = load(path)
            if retained_source and not local_pro and (prior := retained_source.manifest(identifier)) is not None:
                desired = blob_references(paths, {identifier: manifest}, exact=False)
                retained = blob_references(paths, {identifier: prior}, exact=False,
                                           fetch=lambda name: retained_source.copy(name, site),
                                           include_compatibility_index=False)
                if index := prior.get("compatibility_index"):
                    prior_indexes.add(f"blobs/{index}.json")
                if missing := retained - desired:
                    data = canonical(sorted(Path(name).stem for name in missing))
                    address = hashlib.sha256(data).hexdigest()
                    name = f"blobs/{address}.json"
                    if name not in paths:
                        paths[name] = site / name
                        paths[name].write_bytes(data)
                    manifest["compatibility_index"] = address
            manifests[identifier] = manifest
            path.write_bytes(canonical(manifest))
        if prior_indexes:
            reachable = blob_references(paths, manifests, exact=False)
            for name in prior_indexes - reachable:
                paths[name].unlink()
        active = activate or ids[0]
        manifest_bytes = (site / "versions" / f"{active}.json").read_bytes()
        (site / "current.json").write_bytes(canonical({
            "format_version": VERSION, "snapshot_id": active,
            "sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        }))
        (site / "assets").mkdir()
        frontend = LocalAssets(dist)
        for name in frontend.frontend_assets():
            frontend.copy(name, site)
        if retained_source:
            for name in retained_source.frontend_assets():
                retained_source.copy(name, site)
        (site / "frontend-assets.json").write_bytes(canonical(sorted(
            f"assets/{path.name}" for path in (site / "assets").iterdir()
        )))
        html = (dist / "index.html").read_text()
        if html.count("<html lang=\"en\">") != 1 or html.count("<head>") != 1:
            raise ValueError("Unexpected frontend entry HTML")
        html = html.replace('<html lang="en">', f'<html lang="en" data-environment="{environment}">', 1)
        write_site(site, html, environment, SITE)
        if environment == "pro" and not all((site / name).is_file() for name in EXTRA_ASSETS):
            raise ValueError("Incomplete PRO SEO assets")
        blob_sizes = {digest: sizes for report in reports for digest, sizes in report["files"].items()}
        checked = validate(site, ids, environment=environment, blob_sizes=blob_sizes, **limits)
        site.rename(output)
    return {**checked, "data_pair": data_stats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--activate")
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--retain-frontend", type=Path)
    parser.add_argument("--retain-live", type=Path, help="Captured active publication evidence")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gold-root", type=Path, default=Path("data/snapshots-dev"))
    parser.add_argument("--limit", type=int, default=LIMIT)
    parser.add_argument("--warn", type=float, default=80)
    parser.add_argument("--critical", type=float, default=90)
    parser.add_argument("--local-pro", action="store_true", help="Prepare a local PRO capacity package, never a deployed release")
    parser.add_argument("--catalog", default=None, help="Gold catalog guard (default: dev_coc, or pro_coc for --local-pro)")
    parser.add_argument("--environment", default=None, help="Release environment label (default: dev, or local-pro for --local-pro)")
    options = parser.parse_args()
    live = None
    if options.retain_live:
        if options.local_pro:
            parser.error("--retain-live is not used for local PRO capacity packages")
        from .ci.live_dev import LiveAssets
        live = LiveAssets(load(options.retain_live))
    result = stage_release(options.current, options.previous, options.dist, options.out, options.gold_root,
                            options.activate, options.retain_frontend,
                            {"limit": options.limit, "warn": options.warn, "critical": options.critical},
                            local_pro=options.local_pro, live=live,
                            catalog=options.catalog, environment=options.environment)
    print(json.dumps(result, indent=2))
