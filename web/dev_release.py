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


def blob_references(paths, manifests, *, exact=True, fetch=None):
    seen = set()
    visited = set()

    def visit(address, levels=0):
        if not isinstance(address, str) or not re.fullmatch(HASH, address):
            raise ValueError("Malformed content address")
        name = f"blobs/{address}.json"
        if name not in paths:
            if fetch is None:
                raise ValueError(f"Missing referenced blob: {name}")
            paths[name] = fetch(name)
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
        for address in data.get("compatibility_blobs", []):
            visit(address)
    if exact and seen != {name for name in paths if name.startswith("blobs/")}:
        raise ValueError("Stage contains blobs not referenced by either retained manifest")
    return seen


def validate(stage, expected_ids, *, limit=LIMIT, warn=80, critical=90, environment="dev"):
    paths = {}
    sizes = {}
    hashes = {}
    for path in sorted(stage.rglob("*")):
        name = path.relative_to(stage).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {name}")
        if path.is_dir():
            continue
        if not path.is_file() or not PUBLIC.fullmatch(name):
            raise ValueError(f"Asset outside allowlist: {name}")
        data = path.read_bytes()
        if len(data) > ASSET_LIMIT:
            raise ValueError(f"Asset exceeds 25 MiB: {name}")
        if FORBIDDEN.search(data):
            raise ValueError(f"Possible private configuration or source map: {name}")
        content_hash = hashlib.sha256(data).hexdigest()
        if name.startswith("blobs/") and content_hash != path.stem:
            raise ValueError(f"Content-address mismatch: {name}")
        paths[name] = path
        hashes[name] = content_hash
        sizes[name] = [len(data), packed_bytes(data)]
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


def copy_layout_blobs(source_blobs, destination_blobs, views):
    """Copy one retained layout's directory and leaf blobs from a prior stage."""
    seen = set()

    def copy(address, levels=0):
        if not re.fullmatch(HASH, address):
            raise ValueError("Invalid retained layout address")
        name = f"{address}.json"
        destination = destination_blobs / name
        if not destination.exists():
            shutil.copyfile(source_blobs / name, destination)
        if address in seen:
            return
        seen.add(address)
        if levels:
            directory = load(source_blobs / name)
            entries = directory.values() if isinstance(directory, dict) else directory
            for entry in entries:
                copy(entry, levels - 1)

    for address, encoding, *_ in views.values():
        if encoding not in (0, 1, 2):
            raise ValueError("Invalid retained layout encoding")
        copy(address, int(encoding != 0))
    return seen


def stage_release(current, previous, dist, output, gold_root, activate, retain_frontend, limits, *,
                  local_pro=False, live=None):
    snapshots = [current, *([previous] if previous else [])]
    reports = [load(source / "report.json") for source in snapshots]
    catalog, environment = ("pro_coc", "local-pro") if local_pro else ("dev_coc", "dev")
    if any(report["catalog"] != catalog for report in reports):
        raise ValueError(f"Only verified {catalog} artifacts may enter this stage")
    ids = [r["snapshot_id"] for r in reports]
    if (activate or ids[0]) not in ids or not all(re.fullmatch(SNAPSHOT, key) for key in ids):
        raise ValueError("Requested snapshot is not in the DEV retention set")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".clan-dev-release-", dir=output.parent) as temp:
        site = Path(temp) / "site"
        data_stats = package(current, previous, site, gold_root)
        if retain_frontend and not local_pro:
            obsolete = set()
            for identifier in ids:
                path = site / "versions" / f"{identifier}.json"
                prior_path = retain_frontend / "versions" / path.name
                manifest = load(path)
                if not prior_path.is_file() or "retained_public_views" not in manifest:
                    continue
                prior = load(prior_path)
                old_views = manifest["retained_public_views"]
                prior_views = prior["public_views"]
                if ({key: value for key, value in old_views.items() if key != "peers"} !=
                        {key: value for key, value in prior_views.items() if key != "peers"} or
                        any(manifest.get(key) != prior.get(key) for key in ("global", "coverage", "search", "case", "profiles")) or
                        {key: value for key, value in manifest["ranking"].items() if key != "scopes"} !=
                        {key: value for key, value in prior["ranking"].items() if key != "scopes"}):
                    raise ValueError(f"Retained Phase 5 data differs for {identifier}")
                if old_views["peers"] != prior_views["peers"]:
                    # The prior SQL floating-point reduction can emit different
                    # last bits across runs. Keep the actual deployed bytes for
                    # browsers holding that manifest.
                    old_peer, old_encoding = old_views["peers"]
                    prior_peer, prior_encoding = prior_views["peers"]
                    if old_encoding != 1 or prior_encoding != 1 or not re.fullmatch(HASH, prior_peer):
                        raise ValueError("Unexpected retained peers layout")
                    obsolete.update([old_peer, *load(site / "blobs" / f"{old_peer}.json")])
                    peer_index = retain_frontend / "blobs" / f"{prior_peer}.json"
                    for peer_hash in [prior_peer, *load(peer_index)]:
                        if not re.fullmatch(HASH, peer_hash):
                            raise ValueError("Invalid retained peers leaf")
                        name = f"{peer_hash}.json"
                        destination = site / "blobs" / name
                        if not destination.exists():
                            shutil.copyfile(retain_frontend / "blobs" / name, destination)
                    manifest["retained_public_views"] = prior_views
                address = prior["ranking"]["scopes"]
                if address != manifest["ranking"]["scopes"]:
                    if not re.fullmatch(HASH, address):
                        raise ValueError("Invalid retained ranking scope")
                    name = f"{address}.json"
                    destination = site / "blobs" / name
                    if not destination.exists():
                        shutil.copyfile(retain_frontend / "blobs" / name, destination)
                    manifest["retained_ranking_scopes"] = address
                if "retained_public_views" in prior:
                    copy_layout_blobs(retain_frontend / "blobs", site / "blobs", prior["retained_public_views"])
                    manifest["retained_retained_public_views"] = prior["retained_public_views"]
                prior_scope = prior.get("retained_ranking_scopes")
                if prior_scope and prior_scope != manifest["ranking"]["scopes"]:
                    if not re.fullmatch(HASH, prior_scope):
                        raise ValueError("Invalid retained ranking scope")
                    name = f"{prior_scope}.json"
                    destination = site / "blobs" / name
                    if not destination.exists():
                        shutil.copyfile(retain_frontend / "blobs" / name, destination)
                    manifest["retained_retained_ranking_scopes"] = prior_scope
                path.write_bytes(canonical(manifest))
            if obsolete:
                manifests = {identifier: load(site / "versions" / f"{identifier}.json") for identifier in ids}
                paths = {f"blobs/{path.name}": path for path in (site / "blobs").iterdir()}
                reachable = blob_references(paths, manifests, exact=False)
                for address in obsolete:
                    name = f"blobs/{address}.json"
                    if name not in reachable:
                        paths[name].unlink()
        paths = {f"blobs/{path.name}": path for path in (site / "blobs").iterdir()}
        for identifier in ids:
            path = site / "versions" / f"{identifier}.json"
            manifest = load(path)
            if live and (prior := live.manifest(identifier)) is not None:
                desired = blob_references(paths, {identifier: manifest}, exact=False)
                retained = blob_references(paths, {identifier: prior}, exact=False,
                                           fetch=lambda name: live.copy(name, site))
                if missing := retained - desired:
                    manifest["compatibility_blobs"] = sorted(Path(name).stem for name in missing)
            path.write_bytes(canonical(manifest))
        active = activate or ids[0]
        manifest_bytes = (site / "versions" / f"{active}.json").read_bytes()
        (site / "current.json").write_bytes(canonical({
            "format_version": VERSION, "snapshot_id": active,
            "sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        }))
        (site / "assets").mkdir()
        sources = [*([retain_frontend] if retain_frontend else []), dist]
        for source in sources:
            for path in (source / "assets").iterdir():
                relative = f"assets/{path.name}"
                if path.is_symlink() or not path.is_file() or not BUNDLE.fullmatch(relative):
                    raise ValueError(f"Unexpected frontend bundle: {relative}")
                destination = site / relative
                if destination.exists() and destination.read_bytes() != path.read_bytes():
                    raise ValueError(f"Two frontend generations disagree about {relative}")
                shutil.copyfile(path, destination)
        if live:
            for name in live.frontend_assets():
                live.copy(name, site)
        (site / "frontend-assets.json").write_bytes(canonical(sorted(
            f"assets/{path.name}" for path in (site / "assets").iterdir()
        )))
        html = (dist / "index.html").read_text()
        if html.count("<html lang=\"en\">") != 1 or html.count("<head>") != 1:
            raise ValueError("Unexpected frontend entry HTML")
        html = (html.replace('<html lang="en">', f'<html lang="en" data-environment="{environment}">', 1)
                .replace('<head>', '<head>\n    <meta name="robots" content="noindex,nofollow,noarchive">', 1))
        (site / "index.html").write_text(html, encoding="utf-8")
        for name in ("_headers", "_redirects", "robots.txt"):
            shutil.copyfile(SITE / name, site / name)
        checked = validate(site, ids, environment=environment, **limits)
        site.rename(output)
    return {**checked, "data_pair": data_stats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--activate")
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--retain-frontend", type=Path)
    parser.add_argument("--retain-live", type=Path, help="Captured active DEV publication evidence")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gold-root", type=Path, default=Path("data/snapshots-dev"))
    parser.add_argument("--limit", type=int, default=LIMIT)
    parser.add_argument("--warn", type=float, default=80)
    parser.add_argument("--critical", type=float, default=90)
    parser.add_argument("--local-pro", action="store_true", help="Prepare a local PRO capacity package, never a DEV release")
    options = parser.parse_args()
    live = None
    if options.retain_live:
        if options.local_pro:
            parser.error("--retain-live is DEV-only")
        from .ci.live_dev import LiveAssets
        live = LiveAssets(load(options.retain_live))
    result = stage_release(options.current, options.previous, options.dist, options.out, options.gold_root,
                            options.activate, options.retain_frontend,
                            {"limit": options.limit, "warn": options.warn, "critical": options.critical},
                            local_pro=options.local_pro, live=live)
    print(json.dumps(result, indent=2))
