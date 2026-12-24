"""Color names, reference colors, clustering and assignment to products."""
from __future__ import annotations

import numpy as np

from .color_math import color_distance, hex_to_rgb, identity_distance
from .config import Config


def parse_color_refs(config: Config) -> dict[str, list[tuple[float, float, float]]]:
    """Parse the configured reference colors (a color may have several shades)."""
    return {
        name: [hex_to_rgb(hexcode) for hexcode in (value if isinstance(value, list) else [value])]
        for name, value in config.color_refs.items()
    }


def canonical_color(name: str, config: Config) -> str:
    families = config.color_families
    primary_colors = {c.lower() for c in families["primary"]}
    family_modifiers = {m.lower() for m in families["modifiers"]}
    synonyms = {k.lower(): v.lower() for k, v in families.get("synonyms", {}).items()}
    refs = parse_color_refs(config)

    text = str(name).strip().lower()
    text = synonyms.get(text, text)
    tokens = [synonyms.get(t, t) for t in text.split("-") if t]
    idx = next((i for i, t in enumerate(tokens) if t in primary_colors), None)
    if idx is None:
        idx = next((i for i, t in enumerate(tokens) if t in refs), None)
        if idx is None:
            return text
    prefix = []
    for token in reversed(tokens[:idx]):
        if token in family_modifiers:
            prefix.insert(0, token)
        else:
            break
    return "-".join(prefix + [tokens[idx]])


def color_ref(name: str, config: Config) -> list[tuple[float, float, float]] | None:
    """Reference colours for a colour name (a colour may have several shades)."""
    tokens = [t for t in name.split("-") if t]
    refs_map = parse_color_refs(config)
    # longest run of tokens that is a known color, so "cafe-au-lait" matches as a
    # whole; ties go to the leftmost run
    bases = None
    for size in range(len(tokens), 0, -1):
        for i in range(len(tokens) - size + 1):
            candidate = "-".join(tokens[i:i + size])
            if candidate in refs_map:
                bases = refs_map[candidate]
                break
        if bases is not None:
            break
    if bases is None:
        return None
    refs = []
    for base in bases:
        r, g, b = (float(x) for x in base)
        for token, rule in config.color_modifiers.items():
            if token in tokens:
                mix = hex_to_rgb(rule["mix"])
                amount = rule["amount"]
                r = r + (mix[0] - r) * amount
                g = g + (mix[1] - g) * amount
                b = b + (mix[2] - b) * amount
        refs.append((r, g, b))
    return refs


def _cluster_labels(
    rgbs: list[tuple[float, float, float]],
    threshold: float,
    config: Config,
) -> list[int]:
    """Greedy clustering of image colours: photos of the same bag share a label."""
    clusters: list[list[int]] = []
    means: list[np.ndarray] = []
    labels: list[int] = []
    for i, rgb in enumerate(rgbs):
        best, best_d = None, None
        for ci, mean in enumerate(means):
            d = identity_distance(rgb, tuple(float(x) for x in mean), config)
            if best_d is None or d < best_d:
                best, best_d = ci, d
        if best is not None and best_d <= threshold:
            clusters[best].append(i)
            means[best] = np.mean([rgbs[k] for k in clusters[best]], axis=0)
            labels.append(best)
        else:
            clusters.append([i])
            means.append(np.array(rgb))
            labels.append(len(clusters) - 1)
    return labels


def _assignment(cost: list[list[float]]) -> list[int]:
    """Minimum-cost assignment of rows to distinct columns (rows <= columns).

    Hungarian algorithm; returns the chosen column for every row.
    """
    n, m = len(cost), len(cost[0])
    inf = float("inf")
    u = [0.0] * (n + 1)
    v = [0.0] * (m + 1)
    p = [0] * (m + 1)
    way = [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [inf] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = inf
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    result = [-1] * n
    for j in range(1, m + 1):
        if p[j]:
            result[p[j] - 1] = j - 1
    return result


def assign_colors(
    rgbs: list[tuple[float, float, float]],
    allowed: list[tuple[str, tuple | None]],
    config: Config,
) -> list[str | None]:
    """Colour name for every image of one product.

    Photos that look alike (several shots of the same bag) are clustered first,
    then clusters are matched to *distinct* colours of the product's list, so two
    different bags never get the same name just because one match was sloppy.
    When there are more clusters than colours, extra clusters reuse the nearest
    colour.
    """
    refs = [(name, ref) for name, ref in allowed if ref is not None]
    if not refs:
        return [None] * len(rgbs)
    if len(refs) == 1:
        return [refs[0][0]] * len(rgbs)
    detection = config.color_detection
    cluster_distance = float(detection.get("cluster_distance", 10))
    assignment_penalty = float(detection.get("assignment_penalty", 18))
    labels = _cluster_labels(rgbs, cluster_distance, config)
    cluster_count = max(labels) + 1
    means = [
        tuple(
            float(x)
            for x in np.median([rgbs[i] for i in range(len(rgbs)) if labels[i] == ci], axis=0)
        )
        for ci in range(cluster_count)
    ]
    costs = [[color_distance(mean, ref, config) for _, ref in refs] for mean in means]
    # one dummy column per cluster: assigning a cluster to a dummy means "this
    # photo set has no colour that fits well enough", so an unused colour is not
    # forced onto a bag (e.g. three photos of one bag and a 6-colour product).
    matrix = [
        row + [assignment_penalty] * cluster_count for row in costs
    ]
    picked = _assignment(matrix)
    mapping: dict[int, str] = {}
    for ci, col in enumerate(picked):
        if 0 <= col < len(refs):
            mapping[ci] = refs[col][0]
        else:
            mapping[ci] = refs[min(range(len(refs)), key=lambda j: costs[ci][j])][0]
    return [mapping[label] for label in labels]
