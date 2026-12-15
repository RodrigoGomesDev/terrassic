#!/usr/bin/env python3
"""Publishes a Terrassic version on Modrinth and CurseForge (step 4 of docs/VERSOES.md, done by the Codex until 12/2026).

Uploads the four jars of ~/Desktop/terrassic-builds (Fabric and Forge 1.20.1, Fabric and NeoForge 1.21.1) with the
changelog docs/changelog/X.Y.Z.md. Only the Python standard library.

The tokens never go through a chat or a file of the repository: they are read from the environment or asked for
with a hidden prompt. Run it in your own Terminal:
    python3 tools/publish/publish.py 1.11.3 --dry-run      # shows what would be sent, sends nothing
    python3 tools/publish/publish.py 1.11.3                 # asks for the tokens and publishes
    python3 tools/publish/publish.py 1.11.3 --only modrinth (or curseforge)

Tokens:
  MODRINTH_TOKEN      modrinth.com > Settings > PATs, scopes "Create versions" and "Read projects"
  CURSEFORGE_TOKEN    legacy.curseforge.com/account/api-tokens (the upload token of the author's account)
  CURSEFORGE_PROJECT  the numeric Project ID shown on the CurseForge page (About this project)

Modrinth: if the previous version of the same loader and Minecraft is there, its name, number pattern, type and
dependencies are copied with the new number (so it publishes as the Codex did); otherwise a standard version.
A version already published (same number, loader and Minecraft) is skipped, so running it again is safe.
"""
import argparse
import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.request
import uuid

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BUILDS = os.path.expanduser("~/Desktop/terrassic-builds")
SLUG = "terrassic"
UA = "terrassic-publish/1.0 (github.com/RodrigoGomesDev/terrassic)"
MODRINTH = "https://api.modrinth.com/v2"
CURSEFORGE = "https://minecraft.curseforge.com/api"
# Modrinth project ids of the required libraries
ARCHITECTURY, GECKOLIB, FABRIC_API = "lhGA9TYQ", "8BmcQJ2H", "P7dR8mSH"

TARGETS = [  # loader, Minecraft, Java, dependencies (Modrinth ids), CurseForge slugs
    ("fabric", "1.20.1", "Java 17", [ARCHITECTURY, GECKOLIB, FABRIC_API], ["architectury-api", "geckolib", "fabric-api"]),
    ("forge", "1.20.1", "Java 17", [ARCHITECTURY, GECKOLIB], ["architectury-api", "geckolib"]),
    ("fabric", "1.21.1", "Java 21", [ARCHITECTURY, GECKOLIB, FABRIC_API], ["architectury-api", "geckolib", "fabric-api"]),
    ("neoforge", "1.21.1", "Java 21", [ARCHITECTURY, GECKOLIB], ["architectury-api", "geckolib"]),
]
LOADER_NAME = {"fabric": "Fabric", "forge": "Forge", "neoforge": "NeoForge"}


def request(method, url, token=None, header="Authorization", body=None, ctype=None):
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("User-Agent", UA)
    if token:
        req.add_header(header, token)
    if ctype:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read()
            return json.loads(data) if data else None
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url} -> HTTP {e.code}: {e.read().decode(errors='replace')[:600]}")


def multipart(fields, files):
    """fields: name -> str; files: name -> (filename, bytes, content type)."""
    boundary = uuid.uuid4().hex
    out = bytearray()
    for name, value in fields.items():
        out += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n".encode()
        out += value.encode() + b"\r\n"
    for name, (filename, data, ctype) in files.items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode()
        out += data + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def jar(loader, mc, version):
    path = os.path.join(BUILDS, f"terrassic-{loader}-{mc}-{version}.jar")
    if not os.path.exists(path):
        raise SystemExit(f"missing build: {path}")
    return path


def changelog(version):
    path = os.path.join(ROOT, "docs", "changelog", f"{version}.md")
    if not os.path.exists(path):
        raise SystemExit(f"missing changelog: {path}")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    # the title line is the store's own version name
    return re.sub(r"\A# [^\n]*\n+", "", text).strip() + "\n"


def secret(env, prompt):
    value = os.environ.get(env)
    if value:
        return value.strip()
    value = getpass.getpass(prompt + ": ").strip()
    if not value:
        raise SystemExit(f"no {env}")
    return value


def previous_of(versions, loader, mc, version):
    """The newest published version of the same loader and Minecraft, older than this one."""
    def key(v):
        m = re.match(r"(\d+)\.(\d+)\.(\d+)", v["version_number"])
        return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)
    target = tuple(int(x) for x in version.split("."))
    same = [v for v in versions if loader in v["loaders"] and mc in v["game_versions"] and key(v) < target]
    return max(same, key=key) if same else None


def modrinth(version, text, dry):
    token = os.environ.get("MODRINTH_TOKEN") if dry else secret("MODRINTH_TOKEN", "Modrinth token (hidden)")
    if dry and not token:
        # the project is not public: without the token the API answers 404
        print("Modrinth: (dry run without token: previous versions not looked up, standard values shown)")
        project, versions = {"id": "?", "title": SLUG}, []
    else:
        project = request("GET", f"{MODRINTH}/project/{SLUG}", token)
        versions = request("GET", f"{MODRINTH}/project/{project['id']}/version", token) or []
    print(f"Modrinth: project {project['title']} ({project['id']}), {len(versions)} versions published")
    for loader, mc, _java, deps, _cf in TARGETS:
        path = jar(loader, mc, version)
        if any(loader in v["loaders"] and mc in v["game_versions"] and v["version_number"].startswith(version)
               for v in versions):
            print(f"  {loader} {mc}: {version} already published, skipped")
            continue
        old = previous_of(versions, loader, mc, version)
        if old:
            prev = re.match(r"\d+\.\d+\.\d+", old["version_number"]).group(0)
            number = old["version_number"].replace(prev, version, 1)
            name = old["name"].replace(prev, version) if prev in old["name"] else f"Terrassic {version} ({LOADER_NAME[loader]} {mc})"
            dependencies = [{"project_id": d["project_id"], "dependency_type": d["dependency_type"]}
                            for d in old["dependencies"] if d.get("project_id")]
            kind = old["version_type"]
        else:
            number = f"{version}+{mc}-{loader}"
            name = f"Terrassic {version} ({LOADER_NAME[loader]} {mc})"
            dependencies = [{"project_id": d, "dependency_type": "required"} for d in deps]
            kind = "release"
        data = {"project_id": project["id"], "version_number": number, "name": name, "changelog": text,
                "dependencies": dependencies, "game_versions": [mc], "version_type": kind, "loaders": [loader],
                "featured": True, "status": "listed", "file_parts": ["file"], "primary_file": "file"}
        print(f"  {loader} {mc}: '{name}' number {number}, {kind}, {len(dependencies)} dependencies, "
              f"{os.path.basename(path)} ({os.path.getsize(path) // 1024} KB)"
              + (f" [copied from {old['version_number']}]" if old else " [no previous version: standard]"))
        if dry:
            continue
        with open(path, "rb") as f:
            body, ctype = multipart({"data": json.dumps(data)},
                                    {"file": (os.path.basename(path), f.read(), "application/java-archive")})
        made = request("POST", f"{MODRINTH}/version", token, body=body, ctype=ctype)
        print(f"    published: https://modrinth.com/mod/{SLUG}/version/{made['id']}")


def curseforge(version, text, dry):
    if dry and not os.environ.get("CURSEFORGE_TOKEN"):
        print("CurseForge: (dry run without token: game version ids not looked up)")
        for loader, mc, java, _deps, cf in TARGETS:
            print(f"  {loader} {mc}: 'Terrassic {version} ({LOADER_NAME[loader]} {mc})', {java}, Client + Server, "
                  f"required {', '.join(cf)}, {os.path.basename(jar(loader, mc, version))}")
        return
    token = secret("CURSEFORGE_TOKEN", "CurseForge upload token (hidden)")
    project = os.environ.get("CURSEFORGE_PROJECT") or input("CurseForge Project ID: ").strip()
    if not project.isdigit():
        raise SystemExit("CurseForge: the Project ID is a number (About this project, on the CurseForge page)")
    types = request("GET", f"{CURSEFORGE}/game/version-types", token, header="X-Api-Token")
    all_versions = request("GET", f"{CURSEFORGE}/game/versions", token, header="X-Api-Token")
    type_slug = {t["id"]: t["slug"] for t in types}

    def gid(name, slug_test):
        for v in all_versions:
            if v["name"] == name and slug_test(type_slug.get(v["gameVersionTypeID"], "")):
                return v["id"]
        raise SystemExit(f"CurseForge: game version '{name}' not found")

    for loader, mc, java, _deps, cf in TARGETS:
        path = jar(loader, mc, version)
        ids = [gid(mc, lambda s: s.startswith("minecraft-1")), gid(LOADER_NAME[loader], lambda s: s == "modloader"),
               gid(java, lambda s: s == "java"), gid("Client", lambda s: s == "environment"),
               gid("Server", lambda s: s == "environment")]
        meta = {"changelog": text, "changelogType": "markdown", "displayName": f"Terrassic {version} ({LOADER_NAME[loader]} {mc})",
                "gameVersions": ids, "releaseType": "release",
                "relations": {"projects": [{"slug": s, "type": "requiredDependency"} for s in cf]}}
        print(f"CurseForge {loader} {mc}: '{meta['displayName']}', versions {ids}, {os.path.basename(path)}")
        if dry:
            continue
        with open(path, "rb") as f:
            body, ctype = multipart({"metadata": json.dumps(meta)},
                                    {"file": (os.path.basename(path), f.read(), "application/java-archive")})
        made = request("POST", f"{CURSEFORGE}/projects/{project}/upload-file", token, header="X-Api-Token",
                       body=body, ctype=ctype)
        print(f"    published: file id {made.get('id')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", choices=("modrinth", "curseforge"))
    args = ap.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+(-beta\.\d+)?", args.version):
        raise SystemExit("version like 1.11.3")
    text = changelog(args.version)
    for loader, mc, *_ in TARGETS:
        jar(loader, mc, args.version)
    if args.only != "curseforge":
        modrinth(args.version, text, args.dry_run)
    if args.only != "modrinth":
        curseforge(args.version, text, args.dry_run)
    if not args.dry_run:
        print("\nDone. Next: push main and mc/1.21.1, then the tags (docs/VERSOES.md, steps 6 and 7).")


if __name__ == "__main__":
    main()
