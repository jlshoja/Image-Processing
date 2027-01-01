"""Profile-driven image policy (Stage C / C5).

The image role, filename template, input labels and named image policy come
from a ``profile-bundle.v1`` file in ``profiles/<profile_id>.json`` (only the
``catalog.images`` subset is consumed here; see
``StageA_Audit/STAGE_C_C1_PROFILE_SCHEMA.md`` section 4.5).  A fresh store
profile never inherits Luxbaz defaults: an unknown/missing field is a
configuration error raised before anything is processed.

Named policies:
- ``main-gallery-count-v1`` / ``legacy``: the current Luxbaz behaviour
  (Persian color labels, product database, exactly one ``Main`` and at most
  one ``Gallery_01`` under the count policy).  Unchanged by C5.
- ``generic-gallery-v1``: product/gallery images named by the profile
  template; no color name and no Luxbaz ``Main`` rule.  An optional
  ``binding_selector`` (e.g. ``["model"]``) binds each image to that
  variation combination instead of the whole product.
- ``variation-image-v1``: every image must carry a value for each attribute
  in ``binding_selector`` (any attributes, e.g. color+size or
  model+capacity) and is bound to that variation combination.

Input filename grammar for the generic policies: the stem is a sequence of
labels separated by spaces, ``-`` or ``_``.  A label is either an attribute
value from ``attribute_values`` (input label -> canonical value/token), a
``view_labels`` entry (label -> role/view), or a bare number (the image
index).  Anything else is reported as an unrecognized label; nothing is
guessed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

IMAGE_POLICIES = (
    "main-gallery-count-v1",
    "legacy",
    "generic-gallery-v1",
    "variation-image-v1",
)
LUXBAZ_PROFILE_ID = "luxbaz_handbag"
_PROFILE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

_TOP_KEYS = {"profile_id", "schema_version", "profile_revision", "store",
             "catalog", "sources", "policies"}
_CATALOG_KEYS = {"schema", "categories", "attributes", "sku", "product",
                 "variation", "images", "output", "metadata"}
_IMAGE_KEYS = {"policy", "roles", "filename_template", "view_labels",
               "binding_selector", "attribute_values", "default_role",
               "required", "encoding", "alt_title_templates",
               "manifest_schema", "replace_semantics"}
_ROLE_KEYS = {"role", "min", "max", "per_binding_max"}
_VIEW_LABEL_KEYS = {"label", "role", "view"}


def _fail(message: str) -> None:
    raise SystemExit(
        "خطا در تنظیمات فروشگاه؛ هیچ عکسی پردازش نشد. تنظیمات را درست "
        f"کنید و دوباره اجرا کنید. (image profile error: {message}; "
        "nothing was processed)"
    )


def normalize_label(value: str) -> str:
    """Case/separator-insensitive label key (Persian digits folded)."""
    s = str(value).translate(_DIGITS).casefold()
    s = re.sub(r"[\s\-_–—\u200c\u200d]+", " ", s)
    return s.strip()


def _token(value: str) -> str:
    return re.sub(r"\s+", "_", str(value).strip())


@dataclass(frozen=True)
class RoleRule:
    role: str
    minimum: int = 0
    maximum: int | None = None
    per_binding_max: int | None = None


@dataclass(frozen=True)
class ParsedProfileFilename:
    role: str = ""
    view: str = ""
    index: str = ""
    attributes: dict = field(default_factory=dict)   # attr -> canonical value
    tokens: dict = field(default_factory=dict)       # attr -> filename token
    problem: str = ""


@dataclass(frozen=True)
class ImageProfile:
    profile_id: str
    schema_version: str
    profile_revision: int
    policy: str
    filename_template: str
    roles: tuple[RoleRule, ...] = ()
    view_labels: tuple[dict, ...] = ()
    binding_selector: tuple[str, ...] = ()
    attribute_values: dict = field(default_factory=dict)
    default_role: str = "gallery"
    encoding: dict = field(default_factory=dict)
    alt_template: str = ""
    title_template: str = ""

    @property
    def is_luxbaz(self) -> bool:
        return self.profile_id == LUXBAZ_PROFILE_ID

    @property
    def is_generic(self) -> bool:
        return self.policy in ("generic-gallery-v1", "variation-image-v1")

    def role_rule(self, role: str) -> RoleRule | None:
        return next((r for r in self.roles if r.role == role), None)

    # --- input filename parsing -------------------------------------------
    def _candidates(self):
        """(normalized label, kind, payload) longest-first for greedy match."""
        out = []
        for attr in self.binding_selector:
            for label, spec in (self.attribute_values.get(attr) or {}).items():
                if isinstance(spec, dict):
                    value = str(spec.get("value", label))
                    token = str(spec.get("token") or _token(value))
                else:
                    value, token = str(spec), _token(str(spec))
                out.append((normalize_label(label), "attr", (attr, value, token)))
        for entry in self.view_labels:
            out.append((normalize_label(entry["label"]), "view",
                        (str(entry.get("role") or self.default_role),
                         str(entry.get("view") or ""))))
        out.sort(key=lambda item: -len(item[0]))
        return [c for c in out if c[0]]

    def parse_filename(self, stem: str) -> ParsedProfileFilename:
        text = normalize_label(stem)
        attributes: dict[str, str] = {}
        tokens: dict[str, str] = {}
        role = view = index = ""
        candidates = self._candidates()
        while text:
            matched = False
            for label, kind, payload in candidates:
                if text == label or text.startswith(label + " "):
                    if kind == "attr":
                        attr, value, token = payload
                        if attr in attributes:
                            return ParsedProfileFilename(
                                problem=f"multiple {attr} labels in filename")
                        attributes[attr], tokens[attr] = value, token
                    else:
                        if view or (role and role != payload[0]):
                            return ParsedProfileFilename(
                                problem="multiple image-view labels in filename")
                        role, view = payload
                    text = text[len(label):].strip()
                    matched = True
                    break
            if matched:
                continue
            number = re.match(r"^(\d+)(?:\s+|$)", text)
            if number and not index:
                index = number.group(1)
                text = text[number.end():].strip()
                continue
            leftover = text.split(" ")[0]
            return ParsedProfileFilename(
                problem=f"unrecognized label: {leftover}")
        missing = [a for a in self.binding_selector if a not in attributes]
        if self.policy == "variation-image-v1" and missing:
            return ParsedProfileFilename(
                problem="missing variation label(s): " + ", ".join(missing))
        if self.binding_selector and attributes and missing:
            return ParsedProfileFilename(
                problem="incomplete variation label(s): " + ", ".join(missing))
        return ParsedProfileFilename(
            role=role or self.default_role, view=view, index=index,
            attributes=attributes, tokens=tokens)

    # --- output naming ------------------------------------------------------
    def render_template(self, template: str, values: dict) -> str:
        def replace(match: re.Match) -> str:
            return str(values.get(match.group(1), ""))
        # Optional segment, e.g. {sku}_{color}[_{view}]: dropped whole
        # when its placeholder is empty, kept (without brackets) otherwise.
        def bracket(match: re.Match) -> str:
            inner = match.group(1)
            names = _PLACEHOLDER_RE.findall(inner)
            if names and all(not str(values.get(n, "")) for n in names):
                return ""
            return _PLACEHOLDER_RE.sub(replace, inner)
        rendered = re.sub(r"\[([^\[\]]*)\]", bracket, template)
        rendered = _PLACEHOLDER_RE.sub(replace, rendered)
        rendered = re.sub(r"_{2,}", "_", rendered)
        return rendered.strip("_- ")

    def output_stem(self, sku: str, parsed: ParsedProfileFilename) -> str:
        values = {"sku": sku, "role": _token(parsed.role),
                  "view": _token(parsed.view),
                  "index": f"{int(parsed.index):02d}" if parsed.index else ""}
        values.update(parsed.tokens)
        template = self.filename_template
        if template.lower().endswith(".webp"):
            template = template[: -len(".webp")]
        return self.render_template(template, values)

    def binding(self, sku: str, parsed: ParsedProfileFilename) -> dict:
        """Manifest binding: product, gallery or variation combination."""
        if parsed.attributes:
            kind = "variation"
        elif parsed.role == "gallery":
            kind = "gallery"
        else:
            kind = "product"
        return {"type": kind, "sku": sku,
                "attributes": dict(parsed.attributes)}

    def alt_title(self, sku: str, parsed: ParsedProfileFilename) -> dict:
        values = {"sku": sku, "role": parsed.role, "view": parsed.view,
                  "index": parsed.index}
        values.update(parsed.attributes)
        out = {}
        if self.alt_template:
            out["alt_text"] = self.render_template(self.alt_template, values)
        if self.title_template:
            out["title"] = self.render_template(self.title_template, values)
        return out

    # --- role-count policy --------------------------------------------------
    def role_violations(self, entries: list[dict]) -> list[str]:
        """``entries``: effective {role, attributes} list for one product."""
        problems = []
        for rule in self.roles:
            mine = [e for e in entries if e.get("role") == rule.role]
            if len(mine) < rule.minimum:
                problems.append(
                    f"role {rule.role}: {len(mine)} image(s), "
                    f"at least {rule.minimum} required")
            if rule.maximum is not None and len(mine) > rule.maximum:
                problems.append(
                    f"role {rule.role}: {len(mine)} image(s), "
                    f"at most {rule.maximum} allowed")
            if rule.per_binding_max is not None:
                counts: dict[tuple, int] = {}
                for entry in mine:
                    key = tuple(sorted((entry.get("attributes") or {}).items()))
                    counts[key] = counts.get(key, 0) + 1
                for key, count in sorted(counts.items()):
                    if count > rule.per_binding_max:
                        label = ", ".join(f"{k}={v}" for k, v in key) or "product"
                        problems.append(
                            f"role {rule.role} for {label}: {count} image(s), "
                            f"at most {rule.per_binding_max} allowed")
        return problems


# Which bound photo becomes the one variation image when several views
# of the same binding exist (front + side of one colour): Front wins,
# then the unlabelled/Gallery_01 base photo, then Side/Back/Top; the
# rest are gallery photos, never an ambiguity hold.
VARIATION_VIEW_PRIORITY = {
    "Front": 0, "": 1, "Gallery_01": 1, "Main": 1,
    "Side": 2, "Back": 3, "Top": 4, "Top_01": 5, "Top_02": 6,
}


def resolve_variation_roles(entries: list[dict]) -> list[str]:
    """Effective role per entry, demoting extra variation photos.

    ``entries`` are ``{role, view, attributes}`` dicts for one product.
    Within one binding (same attribute tuple) exactly one photo keeps
    the ``variation`` role -- the best view (Front before Side), first
    in list order on a tie -- and the rest become ``gallery``.
    """
    roles = [str(e.get("role") or "") for e in entries]
    groups: dict[tuple, list[int]] = {}
    for i, entry in enumerate(entries):
        if roles[i] != "variation":
            continue
        key = tuple(sorted((entry.get("attributes") or {}).items()))
        if key:
            groups.setdefault(key, []).append(i)
    for indexes in groups.values():
        if len(indexes) < 2:
            continue
        chosen = min(
            indexes,
            key=lambda i: (VARIATION_VIEW_PRIORITY.get(
                str(entries[i].get("view") or ""), 7), i))
        for i in indexes:
            if i != chosen:
                roles[i] = "gallery"
    return roles


def luxbaz_profile() -> ImageProfile:
    """Built-in reference profile: exactly the current Luxbaz behaviour."""
    return ImageProfile(
        profile_id=LUXBAZ_PROFILE_ID,
        schema_version="profile-bundle.v1",
        profile_revision=1,
        policy="main-gallery-count-v1",
        filename_template="{sku}_{color}[_{view}].webp",
        roles=(RoleRule("featured", 1, 1), RoleRule("gallery", 0, 1),
               RoleRule("variation", 0, None)),
        binding_selector=("color",),
        default_role="variation",
    )


def _check_keys(mapping: dict, allowed: set, where: str) -> None:
    unknown = sorted(set(mapping) - allowed)
    if unknown:
        _fail(f"unknown field(s) in {where}: {', '.join(unknown)}")


def profile_from_bundle(bundle: dict, *, source: str = "profile") -> ImageProfile:
    if not isinstance(bundle, dict):
        _fail(f"{source} is not a JSON object")
    _check_keys(bundle, _TOP_KEYS, source)
    profile_id = str(bundle.get("profile_id") or "")
    if not _PROFILE_ID_RE.match(profile_id):
        _fail(f"invalid profile_id {profile_id!r} in {source}")
    schema = str(bundle.get("schema_version") or "")
    if schema != "profile-bundle.v1":
        _fail(f"unsupported schema_version {schema!r} in {source} "
              "(expected profile-bundle.v1)")
    catalog = bundle.get("catalog") or {}
    if not isinstance(catalog, dict):
        _fail(f"catalog in {source} is not an object")
    _check_keys(catalog, _CATALOG_KEYS, f"{source} catalog")
    images = catalog.get("images")
    if not isinstance(images, dict) or not images:
        _fail(f"{source} has no catalog.images section")
    _check_keys(images, _IMAGE_KEYS, f"{source} catalog.images")

    policy = str(images.get("policy") or "")
    if policy not in IMAGE_POLICIES:
        _fail(f"unknown images.policy {policy!r} in {source} "
              f"(allowed: {', '.join(IMAGE_POLICIES)})")
    template = str(images.get("filename_template") or "")
    if not template:
        _fail(f"{source} catalog.images.filename_template is required")
    raw_selector = images.get("binding_selector") or ()
    if isinstance(raw_selector, str):
        raw_selector = (raw_selector,)
    selector = tuple(str(a) for a in raw_selector)
    if policy == "variation-image-v1" and not selector:
        _fail(f"{source}: variation-image-v1 requires binding_selector")
    allowed_placeholders = {"sku", "role", "view", "index", *selector}
    if profile_id == LUXBAZ_PROFILE_ID:
        allowed_placeholders.add("color")
    unknown = sorted(set(_PLACEHOLDER_RE.findall(template))
                     - allowed_placeholders)
    if unknown:
        _fail(f"{source}: filename_template placeholder(s) not in "
              f"binding_selector: {', '.join(unknown)}")

    raw_required = images.get("required") or ()
    if isinstance(raw_required, str):
        raw_required = (raw_required,)
    required = {str(r) for r in raw_required}
    roles = []
    raw_roles = images.get("roles") or ()
    if isinstance(raw_roles, dict):
        raw_roles = (raw_roles,)
    for entry in raw_roles:
        if not isinstance(entry, dict) or not entry.get("role"):
            _fail(f"{source}: each images.roles entry needs a role")
        _check_keys(entry, _ROLE_KEYS, f"{source} images.roles")
        role = str(entry["role"])
        minimum = int(entry.get("min") or 0)
        if role in required:
            minimum = max(minimum, 1)
        maximum = entry.get("max")
        per_binding = entry.get("per_binding_max")
        roles.append(RoleRule(
            role, minimum,
            None if maximum is None else int(maximum),
            None if per_binding is None else int(per_binding)))
    for role in sorted(required - {r.role for r in roles}):
        roles.append(RoleRule(role, 1, None))

    view_labels = []
    raw_view_labels = images.get("view_labels") or ()
    if isinstance(raw_view_labels, dict):
        raw_view_labels = (raw_view_labels,)
    for entry in raw_view_labels:
        if not isinstance(entry, dict) or not entry.get("label"):
            _fail(f"{source}: each images.view_labels entry needs a label")
        _check_keys(entry, _VIEW_LABEL_KEYS, f"{source} images.view_labels")
        view_labels.append(dict(entry))

    attribute_values = images.get("attribute_values") or {}
    if not isinstance(attribute_values, dict):
        _fail(f"{source}: images.attribute_values must be an object")
    for attr in selector:
        if policy in ("variation-image-v1", "generic-gallery-v1") \
                and not attribute_values.get(attr):
            _fail(f"{source}: attribute_values[{attr!r}] is required so "
                  "input labels can be matched without guessing")

    alt_title = images.get("alt_title_templates") or {}
    return ImageProfile(
        profile_id=profile_id,
        schema_version=schema,
        profile_revision=int(bundle.get("profile_revision") or 1),
        policy=policy,
        filename_template=template,
        roles=tuple(roles),
        view_labels=tuple(view_labels),
        binding_selector=selector,
        attribute_values=attribute_values,
        default_role=str(images.get("default_role") or
                         ("variation" if policy == "variation-image-v1"
                          else "gallery")),
        encoding=dict(images.get("encoding") or {}),
        alt_template=str(alt_title.get("alt") or ""),
        title_template=str(alt_title.get("title") or ""),
    )


def load_image_profile(base_dir: Path, profile_id: str,
                       path: str | Path | None = None) -> ImageProfile:
    """Load ``profiles/<profile_id>.json`` under ``base_dir``.

    The Luxbaz reference profile falls back to the built-in definition so
    existing installations without a profiles folder keep working exactly
    as before.  Any other profile must exist on disk.
    """
    if not _PROFILE_ID_RE.match(str(profile_id)):
        _fail(f"invalid profile_id {profile_id!r}")
    profile_path = (Path(path) if path else
                    Path(base_dir) / "profiles" / f"{profile_id}.json")
    if not profile_path.is_absolute():
        profile_path = Path(base_dir) / profile_path
    if not profile_path.exists():
        if profile_id == LUXBAZ_PROFILE_ID and not path:
            return luxbaz_profile()
        _fail(f"profile file not found: {profile_path}")
    try:
        bundle = json.loads(profile_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _fail(f"cannot read profile {profile_path}: {exc}")
    profile = profile_from_bundle(bundle, source=str(profile_path.name))
    if profile.profile_id != profile_id:
        _fail(f"profile_id mismatch: requested {profile_id!r}, "
              f"file declares {profile.profile_id!r}")
    return profile


__all__ = [
    "IMAGE_POLICIES", "LUXBAZ_PROFILE_ID", "ImageProfile",
    "ParsedProfileFilename", "RoleRule", "load_image_profile",
    "luxbaz_profile", "normalize_label", "profile_from_bundle",
    "resolve_variation_roles",
]
