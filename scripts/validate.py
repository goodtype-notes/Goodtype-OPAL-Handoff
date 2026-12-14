"""Validate the manifest and the link-handoff declaration shipped by this pack (Python 3.12+).

The rules mirror Goodtype's `link-handoff-v0` host check. The host stays the authority.
"""
import json
from pathlib import Path, PureWindowsPath
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
STRING_KEY = r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
PARAM = r"[A-Za-z0-9_-]{1,48}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keys(value, required, optional=""):
    required, optional = set(required.split()), set(optional.split())
    require(isinstance(value, dict) and required <= value.keys() <= required | optional,
            f"Expected keys {sorted(required)} with optional {sorted(optional)}: {value!r}")


def unique_pairs(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON object key")
    return result


def load(path, limit=MIB):
    require(path.is_file() and not path.is_symlink() and not path.is_junction(), f"Invalid file: {path}")
    data = path.read_bytes()
    require(len(data) <= limit, f"File exceeds byte limit: {path}")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_pairs)


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def identifier(value):
    require(matches(value, ID) and len(value) <= 48, f"Invalid identifier: {value!r}")
    return value


def string_key(value):
    require(matches(value, STRING_KEY) and len(value) <= 48, f"Invalid string key: {value!r}")
    return value


def open_url(value):
    require(isinstance(value, str) and len(value) <= 512 and value.startswith("https://"),
            "Open URL must be https and at most 512 characters")
    require(not any(c.isspace() or not c.isprintable() or c == "\\" for c in value), "Invalid open URL characters")
    parts = urlsplit(value)
    require(parts.hostname and "@" not in parts.netloc and parts.port is None, "Open URL needs a plain host")


def declaration(d, label):
    keys(d, "route folder version file group label", "groupTitle title details subgroup followers open")
    params = set()

    def param(value):
        require(matches(value, PARAM) and value not in params, f"Invalid or repeated parameter: {value!r}")
        params.add(value)

    identifier(d["route"])
    require(matches(d["folder"], r"[A-Za-z0-9 _-]{1,48}"), "Invalid Downloads folder name")
    keys(d["version"], "param value")
    param(d["version"]["param"])
    require(isinstance(d["version"]["value"], str) and 0 < len(d["version"]["value"]) <= 200, "Invalid version value")
    keys(d["file"], "param pattern")
    require(d["file"]["pattern"] == "hex16-pdf", "Only hex16-pdf files are supported")
    param(d["file"]["param"])
    for name in ("group", "groupTitle", "title"):
        if name in d:
            keys(d[name], "param maxLength")
            param(d[name]["param"])
            require(type(d[name]["maxLength"]) is int and 1 <= d[name]["maxLength"] <= 200, f"Invalid {name} length")
    label(d["label"])
    details = d.get("details", [])
    require(isinstance(details, list) and len(details) <= 4, "At most four details")
    enums = set()
    for detail in details:
        if "enum" in detail:
            keys(detail, "param enum")
            param(detail["param"])
            values = detail["enum"]
            require(isinstance(values, dict) and 1 <= len(values) <= 16, "Enums need 1–16 values")
            for value, key in values.items():
                identifier(value)
                label(key)
            enums.add(detail["param"])
        else:
            keys(detail, "param integer label")
            param(detail["param"])
            low, high = detail["integer"]
            require(all(type(v) is int for v in (low, high)) and 0 <= low <= high <= 1_000_000, "Invalid integer range")
            label(detail["label"])
    subgroups = {}
    if "subgroup" in d:
        keys(d["subgroup"], "param")
        require(d["subgroup"]["param"] in enums, "Subgroup must name a declared enum detail")
        subgroups = next(detail["enum"] for detail in details if detail.get("param") == d["subgroup"]["param"])
    followers = d.get("followers", [])
    require(isinstance(followers, list) and len(followers) <= 4, "At most four followers")
    leaders = set()
    for follower in followers:
        keys(follower, "subgroup follows label combinedLabel")
        require(follower["subgroup"] in subgroups and follower["follows"] in subgroups
                and follower["subgroup"] != follower["follows"], "Followers must name two declared subgroup values")
        require(follower["subgroup"] not in leaders, f"Repeated follower: {follower['subgroup']}")
        leaders.add(follower["subgroup"])
        label(follower["label"])
        label(follower["combinedLabel"])
    require(not any(f["follows"] in leaders for f in followers), "A followed subgroup cannot follow another")
    if "open" in d:
        keys(d["open"], "url label")
        open_url(d["open"]["url"])
        label(d["open"]["label"])


def payload_path(root, relative):
    require(matches(relative, r"content/handoffs/[a-zA-Z0-9_-]+\.json"), f"Invalid handoff path: {relative}")
    parts = relative.split("/")
    require(not any(PureWindowsPath(part).is_reserved() for part in parts), f"Invalid Windows package path: {relative}")
    path = root
    for part in parts:
        path = path / part
        require(not path.is_symlink() and not path.is_junction(), f"Unexpected link: {path}")
    return path


def validate(root=ROOT, *, report=True):
    manifest_path = root / "goodtype-addon.json"
    m = load(manifest_path, 64 * 1024)
    keys(m, "manifestVersion id version apiVersion target transport requires contents strings settings permissions commands")
    addon_id = identifier(m["id"])
    require(type(m["manifestVersion"]) is int and m["manifestVersion"] == 1, "Expected manifest version 1")
    require(matches(m["version"], r"[0-9]+\.[0-9]+\.[0-9]+") and len(m["version"]) <= 32, "Invalid release version")
    require(m["apiVersion"] == "goodtype-api 0.1" and m["target"] == "x86_64-pc-windows-msvc"
            and m["transport"] == "content", "Wrong API, target or transport")
    followers = ["link-handoff-v0", "handoff-followers-v0"]
    require(m["requires"] in (["link-handoff-v0"], followers),
            "Handoff packs require link-handoff-v0, optionally followed by handoff-followers-v0")
    require(m["permissions"] == ["handoff-folder"], "Handoff packs need exactly the handoff-folder permission")
    require(m["commands"] == m["settings"] == [], "Expected no commands or settings")
    strings = m["strings"]
    keys(strings, "en de")
    for catalog in strings.values():
        require(isinstance(catalog, dict) and "name" in catalog and len(catalog) <= 128, "Invalid localization table")
        for key, text in catalog.items():
            string_key(key)
            require(matches(text, r"[^<>{}\x00-\x1f\x7f-\x9f]{1,256}"), f"Invalid plain-text translation for {key}")
    require(strings["en"].keys() == strings["de"].keys(), "Locale keys differ")

    def label(key):
        require(string_key(key) in strings["en"], f"Missing localized string: {key}")

    contents = m["contents"]
    require(isinstance(contents, dict) and contents.keys() == {"handoffs"}, "This pack ships only handoffs")
    files = contents["handoffs"]
    require(isinstance(files, list) and len(files) == 1, "Exactly one handoff declaration")
    inventory = {"goodtype-addon.json": manifest_path}
    for relative in files:
        path = payload_path(root, relative)
        inventory[relative] = path
        try:
            handoff = load(path)
            declaration(handoff, label)
            require(("followers" in handoff) == (m["requires"] == followers),
                    "Declare followers exactly when requiring handoff-followers-v0")
        except (ValueError, AttributeError, KeyError, TypeError) as exc:
            raise ValueError(f"{relative}: {exc}") from exc
    require({p.relative_to(root).as_posix() for p in (root / "content").rglob("*") if not p.is_dir()}
            == set(inventory) - {"goodtype-addon.json"}, "Content inventory differs from the manifest")
    if report:
        print(f"{addon_id} {m['version']} valid: {len(files)} handoff")
    return m, inventory


if __name__ == "__main__":
    try:
        validate()
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(str(exc))
