"""Global co-occurrence graphs: institutions (BQ-V.1 slice 1) and authors (BQ-V.1 slice 2).

Input: the ignored raw global store (``data/raw/openalex_global/pages``).

Institutions: each work's distinct institutions (over all authorships) are its node set. Two
institutions share an edge for every work on which both appear; the edge weight is that count.
Works with more than ``MAX_INSTITUTIONS_PER_WORK`` institutions still count toward node works, but
add no edges.

Authors: the same pipeline on the pollution-core backbone, i.e. works whose title or abstract match
the pollution-core v0 terms (config/pollution_core_v0.yml). Nodes are OpenAlex authors; edges join
authors who share a backbone work, weight = shared works. Works with more than
``MAX_AUTHORS_PER_WORK`` authors add no edges. Author display names are public OpenAlex names
(owner decision 2026-11-25). Emails, raw affiliation strings, ORCIDs and abstracts are read from
the raw pages in memory only and are never written.

Each graph is restricted to its largest connected component, then to the node cap with the most
works. Communities are seeded Louvain (networkx). Positions are ForceAtlas2 (networkx, with the
same settings as ``atlas.build.network``), run per community and the communities packed on a
sunflower spiral, so the layout is cheap enough for 20k nodes.

Determinism: nodes are sorted by (works desc, id); edges by node index; all seeds are fixed.
"""

from __future__ import annotations

import gzip
import json
import math
import random
import re
import struct
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

from atlas.analytics.denominators import load_pollution_core
from atlas.build.network import forceatlas2_positions
from atlas.ingest.global_delta import active_work, load_tombstones, tombstone_path_for
from atlas.ingest.global_partition import NoRawStoreError, raw_page_paths
from atlas.review_highlight import term_pattern

SCHEMA_VERSION = "bqv-v1"
GRAPH_NAME = "institutions"
PHONE_GRAPH_NAME = "institutions_phone"
AUTHOR_GRAPH_NAME = "authors"
AUTHOR_PHONE_GRAPH_NAME = "authors_phone"
SCREENING_STATUS = "unscreened_query_hit"
NODE_CAP = 20_000
PHONE_NODE_CAP = 5_000
AUTHOR_NODE_CAP = 20_000
AUTHOR_PHONE_NODE_CAP = 5_000
MAX_INSTITUTIONS_PER_WORK = 50
MAX_AUTHORS_PER_WORK = 25
SEED = 42
GRAVITY = 1.0
LAYOUT_ITERATIONS = 150
LAYOUT_SCALING_RATIO = 10.0
DESKTOP_EDGE_BUDGET = 60_000
PHONE_EDGE_BUDGET = 15_000
DESKTOP_START_K = 8
PHONE_START_K = 3
POSITION_DECIMALS = 4
NODE_FIELDS = ("id", "display_name", "ror", "country_code", "type", "works", "community")
AUTHOR_NODE_FIELDS = ("id", "display_name", "country_code", "works", "community")
EDGE_FIELDS = ("source", "target", "weight")
FORBIDDEN_KEYS = frozenset(
    {"email", "emails", "affiliations", "raw_affiliation_strings", "orcid", "observed_orcids"}
)
FILE_NAMES = {
    GRAPH_NAME: "institutions.json",
    PHONE_GRAPH_NAME: "institutions_phone.json",
    "layout": "layout_institutions.bin",
    AUTHOR_GRAPH_NAME: "authors.json",
    AUTHOR_PHONE_GRAPH_NAME: "authors_phone.json",
    "authors_layout": "layout_authors.bin",
    "manifest": "graphs_manifest.json",
}
WHAT_THIS_IS = (
    "Institution co-occurrence graph from the unscreened global OpenAlex query hits (plastic "
    "query version in this manifest). A node is an institution; an edge joins two institutions "
    "that appear on the same work, and its weight is the number of such works. It is not a "
    "screened corpus and not a measure of collaboration quality. It holds no person-level data: "
    "no author names, author IDs or ORCIDs. Works with more than 50 institutions count toward "
    "node works but add no edges. Only the largest connected component is kept, then the 20,000 "
    "institutions with the most works (and the edges among them). The phone file is the first "
    "5,000 of those nodes."
)
AUTHOR_WHAT_THIS_IS = (
    "Co-authorship graph of OpenAlex authors on the pollution-core backbone: unscreened global "
    "query hits whose title or abstract contain a pollution-core v0 term (A3 section 5.3). A node "
    "is an author; an edge joins two authors who share a backbone work, and its weight is the "
    "number of such works. It is not a screened corpus and not a measure of research quality. "
    "Names are public OpenAlex author names (owner decision 2026-11-25). No emails, raw "
    "affiliation strings, ORCIDs or abstracts are written. Works with more than 25 authors count "
    "toward node works but add no edges. Only the largest connected component is kept, then the "
    "20,000 authors with the most backbone works (and the edges among them). The phone file is "
    "the first 5,000 of those nodes."
)
EDGE_RULE = (
    f"Edges come from works with 2 to {MAX_INSTITUTIONS_PER_WORK} distinct institutions; weight is "
    "the number of shared works. Works above the cap add to node works only."
)
AUTHOR_EDGE_RULE = (
    f"Edges come from backbone works with 2 to {MAX_AUTHORS_PER_WORK} distinct authors; weight is "
    "the number of shared works. Works above the cap add to node works only."
)
BACKBONE_RULE = (
    "A work is on the backbone when a pollution-core v0 term matches its title or abstract: whole "
    "word, case-insensitive, plural allowed (atlas.review_highlight.term_pattern). This is a local "
    "check on the raw pages, not OpenAlex's stemmed search, so it can differ slightly from it."
)
NAME_RULE = (
    "display_name is the public OpenAlex author name from the latest page holding the author. "
    "country_code is the most frequent institution country over the author's backbone "
    "authorships (each authorship counts each country once; ties: lowest code); null when none."
)
COMPONENT_RULE = (
    "Largest connected component of the edge graph (ties: the component with the smallest "
    "institution id), then the top nodes by works (ties by id) within it."
)
THINNING_RULE = (
    "Per node keep its k strongest edges (ties: the other node's works, then id) and keep the "
    "union. If over budget, drop weight-1 edges (last index first) that leave both ends with an "
    "edge. If still over budget, lower k by one and repeat. Desktop: budget 60,000 edges, k "
    "starts at 8. Phone: budget 15,000, k starts at 3, applied to the phone subset alone. Every "
    "node keeps its strongest edge. Communities and layout use the thinned desktop graph."
)
COMMUNITY_METHOD = (
    "Louvain (networkx) on the weighted kept graph, seed 42; community 0 is the largest."
)
LAYOUT_METHOD = (
    "ForceAtlas2 (networkx, scaling ratio 10, strong gravity 0.05, node mass 1 + weighted degree) "
    "run separately inside each Louvain community for the stated iterations, starting from seeded "
    "random points; each community is scaled by the square root of its size and the communities "
    "are placed on a sunflower spiral (largest at the centre); the whole layout is scaled to "
    "[-1, 1]. Edges between communities do not shape the layout."
)
AUTHOR_LAYOUT_METHOD = (
    "Community-aware layout. (1) Communities are placed from the community graph: a weighted "
    "spring layout (networkx, seed 42; one node per Louvain community, edge weight = log(1 + "
    "summed author-pair weight between two communities)) with a fixed hub at the centre that "
    "pulls each community in proportion to the log of its size, so linked communities are near "
    "each other, large ones are central and small or isolated ones drift outward. Each community "
    "gets a circular footprint of radius 1.3 * sqrt(size); footprints are packed largest first, "
    "each at the free spot nearest its spring position, so none overlap. (2) Inside a community, "
    "ForceAtlas2 (networkx, log-linear attraction, gravity 1 without strong gravity, scaling "
    "ratio 2, node mass 1 + weighted degree) runs from seeded random points for the stated "
    "iterations (more for large communities) and is fitted into the footprint without forcing it "
    "into a disc. (3) An author with links to other communities is shifted toward the side where "
    "those partner communities lie, in proportion to the share of the author's link weight that "
    "leaves the community. The whole layout is scaled to [-1, 1]. Distances between communities "
    "are a force-directed approximation, not a measure of link strength."
)
LAYOUT_FORMAT = (
    "little-endian float32 pairs (x, y) in node order; node i occupies bytes 8*i to 8*i+7. "
    "The phone graph uses the first phone-cap entries."
)


@dataclass(frozen=True)
class RawSummary:
    pages: int
    works: int
    works_with_institutions: int
    institutions_seen: int
    query_version: str
    query_hash: str
    generated_at: str


@dataclass(frozen=True)
class AuthorRef:
    """One authorship on a backbone work: author short id, public name, institution countries."""

    author_id: str
    name: str | None
    countries: tuple[str, ...]


@dataclass(frozen=True)
class BackboneRead:
    """Backbone works with author references, plus works matching the terms and works seen."""

    works: dict[str, tuple[AuthorRef, ...]]
    matching: int
    seen: int


@dataclass(frozen=True)
class GraphBuild:
    """Serialised output: file bytes keyed by ``FILE_NAMES`` keys, plus the parsed manifest."""

    files: dict[str, bytes]
    manifest: dict[str, Any]


def _short_id(value: object) -> str | None:
    """'https://openalex.org/I123' -> 'I123'; anything else empty or non-text -> None."""
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip().rstrip("/").rsplit("/", 1)[-1] or None


def _read_header(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        header = json.loads(handle.readline())
    if not isinstance(header, dict) or header.get("record_type") != "page_header":
        raise ValueError(f"{path}: first line is not a page_header record")
    return header


def _iter_works(path: Path) -> Iterator[Mapping[str, Any]]:
    tombstones = load_tombstones(tombstone_path_for(path.parent.parent))
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        handle.readline()
        for line in handle:
            if line.strip():
                work = json.loads(line)
                active = active_work(work, tombstones)
                if active is not None:
                    yield active


def _ordered_pages(raw_dir: str | Path) -> tuple[list[tuple[dict[str, Any], Path]], str, str]:
    """Page headers in fetch-time order, and the single query version and hash they share."""
    paths = raw_page_paths(raw_dir)
    if not paths:
        raise NoRawStoreError(f"no raw pages under {raw_dir}")
    headers = sorted(
        ((_read_header(path), path) for path in paths),
        key=lambda item: (str(item[0].get("fetched_utc") or ""), item[1].name),
    )
    versions = {(str(h.get("query_version")), str(h.get("query_hash"))) for h, _ in headers}
    if len(versions) != 1:
        raise ValueError(f"raw pages mix query versions: {sorted(versions)}")
    query_version, query_hash = next(iter(versions))
    return headers, query_version, query_hash


def read_raw_works(
    raw_dir: str | Path,
) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[Any, ...]], RawSummary]:
    """Distinct institutions per work (latest page wins) and institution attributes.

    Returns ``(work_id -> sorted institution ids, institution id -> (name, ror, country, type),
    summary)``. Pages are read in fetch-time order, so a later page replaces an earlier copy of
    the same work.
    """
    headers, query_version, query_hash = _ordered_pages(raw_dir)
    paths = [path for _, path in headers]

    works_insts: dict[str, tuple[str, ...]] = {}
    info: dict[str, tuple[Any, ...]] = {}
    for _, path in headers:
        for work in _iter_works(path):
            work_id = _short_id(work.get("id"))
            if work_id is None:
                continue
            ids: set[str] = set()
            for authorship in work.get("authorships") or []:
                for inst in (authorship or {}).get("institutions") or []:
                    inst_id = _short_id((inst or {}).get("id"))
                    if inst_id is None:
                        continue
                    ids.add(inst_id)
                    info[inst_id] = (
                        inst.get("display_name"),
                        inst.get("ror"),
                        inst.get("country_code"),
                        inst.get("type"),
                    )
            works_insts[work_id] = tuple(sorted(ids))
    with_inst = {w: ids for w, ids in works_insts.items() if ids}
    summary = RawSummary(
        pages=len(paths),
        works=len(works_insts),
        works_with_institutions=len(with_inst),
        institutions_seen=len(info),
        query_version=query_version,
        query_hash=query_hash,
        generated_at=str(max(str(h.get("fetched_utc") or "") for h, _ in headers)),
    )
    return with_inst, info, summary


def co_occurrence(
    works_insts: Mapping[str, Sequence[str]],
    max_institutions: int = MAX_INSTITUTIONS_PER_WORK,
) -> tuple[Counter[str], Counter[tuple[str, str]]]:
    """Works per institution, and shared-work counts per institution pair (a < b)."""
    works: Counter[str] = Counter()
    edges: Counter[tuple[str, str]] = Counter()
    for ids in works_insts.values():
        works.update(ids)
        if 2 <= len(ids) <= max_institutions:
            edges.update(combinations(sorted(ids), 2))
    return works, edges


def _abstract_text(inverted: object) -> str:
    """Abstract words from an OpenAlex inverted index; used in memory for matching only."""
    if not isinstance(inverted, Mapping):
        return ""
    words: dict[int, str] = {}
    for token, positions in inverted.items():
        if not isinstance(positions, list):
            continue
        for position in positions:
            if isinstance(position, int):
                words[position] = str(token)
    return " ".join(words[index] for index in sorted(words))


def backbone_pattern(core_terms: Sequence[str]) -> re.Pattern[str]:
    """One case-insensitive pattern for the pollution-core terms (review_highlight term rules)."""
    parts = [term_pattern(term).pattern for term in core_terms if term.strip()]
    if not parts:
        raise ValueError("no pollution-core terms to match")
    return re.compile("|".join(f"(?:{part})" for part in parts), re.IGNORECASE)


def _text_or_none(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _author_refs(work: Mapping[str, Any]) -> tuple[AuthorRef, ...]:
    """One reference per authorship with an author id; only the country codes are kept."""
    refs: list[AuthorRef] = []
    for authorship in work.get("authorships") or []:
        authorship = authorship or {}
        author = authorship.get("author") or {}
        author_id = _short_id(author.get("id"))
        if author_id is None:
            continue
        codes = {
            _text_or_none((inst or {}).get("country_code"))
            for inst in authorship.get("institutions") or []
        }
        refs.append(
            AuthorRef(
                author_id=author_id,
                name=_text_or_none(author.get("display_name")),
                countries=tuple(sorted(code for code in codes if code)),
            )
        )
    return tuple(refs)


def read_backbone(raw_dir: str | Path, core_terms: Sequence[str]) -> BackboneRead:
    """Backbone works (title or abstract match) with author references; latest page wins.

    Raw text is matched in memory and never returned. Works without an author id are not in
    ``works`` but still count as matching.
    """
    headers, _, _ = _ordered_pages(raw_dir)
    pattern = backbone_pattern(core_terms)
    works: dict[str, tuple[AuthorRef, ...]] = {}
    matching: set[str] = set()
    seen: set[str] = set()
    for _, path in headers:
        for work in _iter_works(path):
            work_id = _short_id(work.get("id"))
            if work_id is None:
                continue
            seen.add(work_id)
            text = (
                f"{work.get('title') or ''} {_abstract_text(work.get('abstract_inverted_index'))}"
            )
            if not pattern.search(text):
                matching.discard(work_id)
                works.pop(work_id, None)
                continue
            matching.add(work_id)
            refs = _author_refs(work)
            if refs:
                works[work_id] = refs
            else:
                works.pop(work_id, None)
    return BackboneRead(works=works, matching=len(matching), seen=len(seen))


@dataclass(frozen=True)
class AuthorTables:
    works: Counter[str]
    edges: Counter[tuple[str, str]]
    names: dict[str, str]
    countries: dict[str, Counter[str]]
    edge_works: int
    hyper_works: int


def author_tables(
    backbone: Mapping[str, Sequence[AuthorRef]],
    max_authors: int = MAX_AUTHORS_PER_WORK,
) -> AuthorTables:
    """Backbone works per author, shared-work counts per author pair, names and countries.

    Works with more than ``max_authors`` distinct authors count toward node works but add no edges.
    """
    works: Counter[str] = Counter()
    edges: Counter[tuple[str, str]] = Counter()
    names: dict[str, str] = {}
    countries: dict[str, Counter[str]] = defaultdict(Counter)
    edge_works = 0
    hyper_works = 0
    for refs in backbone.values():
        ids = sorted({ref.author_id for ref in refs})
        works.update(ids)
        for ref in refs:
            if ref.name:
                names[ref.author_id] = ref.name
            countries[ref.author_id].update(ref.countries)
        if len(ids) > max_authors:
            hyper_works += 1
        elif len(ids) >= 2:
            edge_works += 1
            edges.update(combinations(ids, 2))
    return AuthorTables(
        works=works,
        edges=edges,
        names=names,
        countries=dict(countries),
        edge_works=edge_works,
        hyper_works=hyper_works,
    )


def primary_country(counter: Mapping[str, int] | None) -> str | None:
    """Most frequent country (ties: lowest code); None when there is none."""
    if not counter:
        return None
    return min(counter, key=lambda code: (-counter[code], code))


def _component_nodes(nodes: Sequence[str], edges: Mapping[tuple[str, str], int]) -> set[str]:
    import networkx as nx  # lazy, as in atlas.build.network

    graph = nx.Graph()
    graph.add_nodes_from(sorted(nodes))
    graph.add_edges_from(edges)
    components = sorted(
        (sorted(c) for c in nx.connected_components(graph)), key=lambda c: (-len(c), c[0])
    )
    return set(components[0]) if components else set()


def _unit_fit(points: Mapping[int, tuple[float, float]]) -> dict[int, tuple[float, float]]:
    xs = [x for x, _ in points.values()]
    ys = [y for _, y in points.values()]
    cx = (max(xs) + min(xs)) / 2
    cy = (max(ys) + min(ys)) / 2
    half = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 or 1.0
    return {k: ((x - cx) / half, (y - cy) / half) for k, (x, y) in points.items()}


def community_layout(
    size: int,
    edges: Sequence[tuple[int, int, float]],
    communities: Sequence[Sequence[int]],
    *,
    iterations: int,
) -> list[tuple[float, float]]:
    """Positions for nodes ``0..size-1``: ForceAtlas2 inside each community, then packed.

    ``communities`` lists node indices, largest community first (community k = index k).
    """
    import networkx as nx  # lazy, as in atlas.build.network

    graph = nx.Graph()
    graph.add_nodes_from(range(size))
    graph.add_weighted_edges_from(edges)
    rng = random.Random(SEED)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    largest = max((len(c) for c in communities), default=1)
    spacing = 2.0 * math.sqrt(largest)
    positions: dict[int, tuple[float, float]] = {}
    for k, members in enumerate(communities):
        nodes = sorted(members)
        if len(nodes) == 1:
            local = {nodes[0]: (0.0, 0.0)}
        else:
            sub = graph.subgraph(nodes).copy()
            start = {n: (rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)) for n in nodes}
            local = forceatlas2_positions(sub, start, iterations=iterations)
        scale = math.sqrt(len(nodes))
        radius = spacing * math.sqrt(k)
        cx, cy = radius * math.cos(k * golden), radius * math.sin(k * golden)
        for node, (x, y) in local.items():
            positions[node] = (cx + scale * x, cy + scale * y)
    fitted = _unit_fit(positions)
    return [fitted[i] for i in range(size)]


def place_communities(
    sizes: Sequence[int],
    links: Mapping[tuple[int, int], float],
    *,
    pad: float = 1.3,
) -> tuple[list[tuple[float, float]], list[float]]:
    """Centres and footprint radii for communities from the community graph.

    ``links`` maps community pairs (a < b) to summed weights. A seeded weighted spring layout
    puts linked communities near each other, with a fixed hub pulling large communities in; circles
    of radius ``pad * sqrt(size)`` are then packed largest first, each at the free spot nearest
    its spring position, so no footprints overlap.
    """
    import networkx as nx  # lazy, as in atlas.build.network
    import numpy as np

    count = len(sizes)
    radii = np.asarray([pad * math.sqrt(max(1, n)) for n in sizes], dtype=float)
    if count == 0:
        return [], []
    if count == 1:
        return [(0.0, 0.0)], [float(radii[0])]
    cg = nx.Graph()
    cg.add_nodes_from(range(count))
    cg.add_weighted_edges_from((a, b, math.log1p(w)) for (a, b), w in sorted(links.items()))
    # A fixed hub at the origin pulls communities in proportion to log(size): large, well-linked
    # communities end up central, tiny and isolated ones are left to drift outward.
    hub = count
    cg.add_node(hub)
    cg.add_weighted_edges_from(
        (i, hub, GRAVITY * math.log(n)) for i, n in enumerate(sizes) if n > 1
    )
    spring = nx.spring_layout(
        cg,
        weight="weight",
        seed=SEED,
        iterations=300,
        k=2.0 / math.sqrt(count),
        pos={hub: (0.0, 0.0)},
        fixed=[hub],
    )
    pos = np.asarray([spring[i] for i in range(count)], dtype=float)  # hub sits at the origin
    # Scale so the 90th-percentile distance from the hub matches the radius of a disc holding all
    # circles; far outliers (isolated communities) are clipped to 1.6 times that radius.
    area = float(np.sum(math.pi * radii**2))
    disc = math.sqrt(area / math.pi)
    dist = np.hypot(pos[:, 0], pos[:, 1])
    unit = float(np.percentile(dist, 90)) or 1.0
    pos = pos * (disc / unit)
    dist = np.hypot(pos[:, 0], pos[:, 1])
    pos = pos * np.minimum(1.0, 1.6 * disc / np.maximum(dist, 1e-12))[:, None]
    # Greedy packing, largest first: each circle takes the free spot nearest its spring position
    # (outward spiral search), so big communities keep the middle and small ones fill around them.
    order = sorted(range(count), key=lambda i: (-sizes[i], i))
    placed = np.zeros((count, 2))
    done = np.zeros(count, dtype=bool)
    for i in order:
        target = pos[i]
        spot = target
        others, others_r = placed[done], radii[done] + radii[i]
        offset = np.hypot(others[:, 0] - target[0], others[:, 1] - target[1])
        for ring in range(100_000):
            rho = 0.5 * radii[i] * ring
            if not others.size:
                break
            near = np.abs(offset - rho) < others_r  # only circles that can touch this ring
            if not near.any():
                spot = target + rho * np.array([math.cos(0.7 * ring), math.sin(0.7 * ring)])
                break
            points = max(1, math.ceil(2.0 * math.pi * rho / radii[i]))
            theta = 2.0 * math.pi * np.arange(points) / points + 0.7 * ring
            cand = target + rho * np.stack([np.cos(theta), np.sin(theta)], axis=1)
            gap = (
                np.hypot(
                    cand[:, None, 0] - others[near][None, :, 0],
                    cand[:, None, 1] - others[near][None, :, 1],
                )
                - others_r[near][None, :]
            )
            free = np.flatnonzero(gap.min(axis=1) >= 0.0)
            if free.size:
                spot = cand[free[0]]
                break
        placed[i] = spot
        done[i] = True
    pos = placed
    return [(float(x), float(y)) for x, y in pos], [float(r) for r in radii]


def _local_layout(
    sub: Any, start: Mapping[int, tuple[float, float]], iterations: int
) -> dict[int, tuple[float, float]]:
    """ForceAtlas2 (log-linear, no strong gravity) inside one community, centred, max radius 1."""
    import networkx as nx
    import numpy as np

    mass = {n: 1.0 + float(w) for n, w in sub.degree(weight="weight")}
    raw = nx.forceatlas2_layout(
        sub,
        pos={n: np.asarray(p, dtype=float) for n, p in start.items()},
        max_iter=iterations,
        jitter_tolerance=1.0,
        scaling_ratio=2.0,
        gravity=1.0,
        strong_gravity=False,
        linlog=True,
        node_mass=mass,
        weight="weight",
    )
    nodes = list(sub.nodes)
    xy = np.asarray([raw[n] for n in nodes], dtype=float)
    if not np.isfinite(xy).all():
        raise ValueError("ForceAtlas2 produced non-finite positions")
    xy = xy - xy.mean(axis=0)
    reach = float(np.sqrt((xy**2).sum(axis=1)).max()) or 1.0
    return {n: (float(x / reach), float(y / reach)) for n, (x, y) in zip(nodes, xy, strict=True)}


def aware_community_layout(
    size: int,
    edges: Sequence[tuple[int, int, float]],
    communities: Sequence[Sequence[int]],
    *,
    iterations: int,
) -> list[tuple[float, float]]:
    """Community-aware positions (see ``AUTHOR_LAYOUT_METHOD``) for nodes ``0..size-1``."""
    import networkx as nx  # lazy, as in atlas.build.network

    graph = nx.Graph()
    graph.add_nodes_from(range(size))
    graph.add_weighted_edges_from(edges)
    comm_of = {n: k for k, members in enumerate(communities) for n in members}
    links: dict[tuple[int, int], float] = defaultdict(float)
    for a, b, w in edges:
        ka, kb = comm_of[a], comm_of[b]
        if ka != kb:
            links[(min(ka, kb), max(ka, kb))] += w
    centres, radii = place_communities([len(c) for c in communities], links)
    rng = random.Random(SEED)
    positions: dict[int, tuple[float, float]] = {}
    for k, members in enumerate(communities):
        nodes = sorted(members)
        cx, cy = centres[k]
        if len(nodes) == 1:
            positions[nodes[0]] = (cx, cy)
            continue
        sub = graph.subgraph(nodes).copy()
        start = {n: (rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)) for n in nodes}
        its = iterations + min(3 * iterations, len(nodes) // 10)
        local = _local_layout(sub, start, its)
        for n in nodes:
            positions[n] = (cx + radii[k] * local[n][0], cy + radii[k] * local[n][1])
    pulled = dict(positions)
    for node in range(size):
        k = comm_of[node]
        inside = outside = vx = vy = 0.0
        for nbr, data in graph[node].items():
            w = float(data.get("weight", 1.0))
            j = comm_of[nbr]
            if j == k:
                inside += w
                continue
            dx, dy = centres[j][0] - centres[k][0], centres[j][1] - centres[k][1]
            norm = math.hypot(dx, dy) or 1.0
            vx += w * dx / norm
            vy += w * dy / norm
            outside += w
        norm = math.hypot(vx, vy)
        if outside <= 0 or norm <= 0:
            continue
        share = outside / (outside + inside)
        cx, cy = centres[k]
        reach = radii[k]
        x = positions[node][0] + 0.6 * share * reach * vx / norm
        y = positions[node][1] + 0.6 * share * reach * vy / norm
        dist = math.hypot(x - cx, y - cy)
        if dist > reach:
            x, y = cx + (x - cx) * reach / dist, cy + (y - cy) * reach / dist
        pulled[node] = (x, y)
    fitted = _unit_fit(pulled)
    return [fitted[i] for i in range(size)]


def thin_edges(
    edges: Sequence[tuple[int, int, int]],
    node_count: int,
    *,
    budget: int,
    start_k: int,
) -> tuple[list[tuple[int, int, int]], dict[str, Any]]:
    """Deterministic thinning to at most ``budget`` edges (node indices, a < b, weights).

    For each node its ``k`` strongest edges are kept (ties: the other node's index, which is
    works-descending then id), and the union is kept. If the union is over budget, weight-1
    edges are dropped (last index first), but never one whose endpoint would lose its last edge.
    If still over budget, ``k`` drops by one and the rule runs again. Every node with an edge
    keeps at least its strongest edge.
    """
    if start_k < 1:
        raise ValueError("start_k must be at least 1")
    weight = {(a, b): w for a, b, w in edges}
    total = sum(weight.values())
    incident: list[list[tuple[int, int]]] = [[] for _ in range(node_count)]
    for a, b, w in edges:
        incident[a].append((-w, b))
        incident[b].append((-w, a))
    for ranked in incident:
        ranked.sort()
    kept: set[tuple[int, int]] = set()
    dropped = 0
    k = start_k
    for k in range(start_k, 0, -1):
        kept = set()
        for node in range(node_count):
            for _, other in incident[node][:k]:
                kept.add((min(node, other), max(node, other)))
        dropped = 0
        if len(kept) > budget:
            degree: Counter[int] = Counter()
            for a, b in kept:
                degree[a] += 1
                degree[b] += 1
            for a, b in sorted(kept, reverse=True):
                if len(kept) <= budget:
                    break
                if weight[(a, b)] == 1 and degree[a] > 1 and degree[b] > 1:
                    kept.discard((a, b))
                    degree[a] -= 1
                    degree[b] -= 1
                    dropped += 1
        if len(kept) <= budget:
            break
    if len(kept) > budget:
        raise ValueError(f"cannot reach edge budget {budget} with k >= 1 ({len(kept)} edges)")
    rows = sorted((a, b, weight[(a, b)]) for a, b in kept)
    retained = sum(w for _, _, w in rows)
    info = {
        "budget": budget,
        "start_k": start_k,
        "k_used": k,
        "edges_before": len(edges),
        "edges_after": len(rows),
        "weight_one_dropped": dropped,
        "weight_retained_share": round(retained / total, 4) if total else 0.0,
        "components_after": _component_count(node_count, rows),
    }
    return rows, info


def _component_count(node_count: int, edges: Sequence[tuple[int, int, int]]) -> int:
    """Connected components among nodes that have at least one edge."""
    import networkx as nx  # lazy, as in atlas.build.network

    graph = nx.Graph()
    graph.add_nodes_from(range(node_count))
    graph.add_edges_from((a, b) for a, b, _ in edges)
    return sum(1 for c in nx.connected_components(graph) if len(c) > 1)


def _cap_and_layout(
    works: Mapping[str, int],
    edges: Mapping[tuple[str, str], int],
    *,
    node_cap: int,
    edge_budget: int,
    start_k: int,
    layout_iterations: int,
    community_aware: bool = False,
) -> dict[str, Any]:
    """Component, node cap, thinning, communities and positions for a weighted pair graph."""
    import networkx as nx  # lazy, as in atlas.build.network

    component = _component_nodes(list(works), edges)
    kept_ids = sorted(component, key=lambda i: (-works[i], i))[:node_cap]
    index = {inst: i for i, inst in enumerate(kept_ids)}
    kept_edges = sorted(
        (min(index[a], index[b]), max(index[a], index[b]), w)
        for (a, b), w in edges.items()
        if a in index and b in index
    )
    thinned, thinning = thin_edges(kept_edges, len(kept_ids), budget=edge_budget, start_k=start_k)
    graph = nx.Graph()
    graph.add_nodes_from(range(len(kept_ids)))
    graph.add_weighted_edges_from(thinned)
    if kept_ids:
        louvain = nx.algorithms.community.louvain_communities(graph, weight="weight", seed=SEED)
        ordered = sorted((sorted(c) for c in louvain), key=lambda c: (-len(c), c[0]))
        lay = aware_community_layout if community_aware else community_layout
        positions = lay(len(kept_ids), thinned, ordered, iterations=layout_iterations)
    else:
        ordered, positions = [], []
    community_of = {node: k for k, members in enumerate(ordered) for node in members}
    return {
        "ids": kept_ids,
        "works": [works[i] for i in kept_ids],
        "edges_unthinned": kept_edges,
        "edges": thinned,
        "thinning": thinning,
        "community": [community_of[i] for i in range(len(kept_ids))],
        "communities": len(ordered),
        "positions": positions,
        "component_nodes": len(component),
        "edge_pairs_total": len(edges),
    }


def build_institution_graph(
    works_insts: Mapping[str, Sequence[str]],
    *,
    node_cap: int = NODE_CAP,
    max_institutions: int = MAX_INSTITUTIONS_PER_WORK,
    layout_iterations: int = LAYOUT_ITERATIONS,
    edge_budget: int = DESKTOP_EDGE_BUDGET,
    start_k: int = DESKTOP_START_K,
) -> dict[str, Any]:
    """Kept nodes (canonical order), thinned edges, communities and positions."""
    works, edges = co_occurrence(works_insts, max_institutions)
    return _cap_and_layout(
        works,
        edges,
        node_cap=node_cap,
        edge_budget=edge_budget,
        start_k=start_k,
        layout_iterations=layout_iterations,
    )


def build_author_graph(
    backbone: Mapping[str, Sequence[AuthorRef]],
    *,
    node_cap: int = AUTHOR_NODE_CAP,
    max_authors: int = MAX_AUTHORS_PER_WORK,
    layout_iterations: int = LAYOUT_ITERATIONS,
    edge_budget: int = DESKTOP_EDGE_BUDGET,
    start_k: int = DESKTOP_START_K,
) -> dict[str, Any]:
    """Author nodes with names and primary countries, thinned edges, communities and positions."""
    tables = author_tables(backbone, max_authors)
    built = _cap_and_layout(
        tables.works,
        tables.edges,
        node_cap=node_cap,
        edge_budget=edge_budget,
        start_k=start_k,
        layout_iterations=layout_iterations,
        community_aware=True,
    )
    built["names"] = [tables.names.get(i) for i in built["ids"]]
    built["countries"] = [primary_country(tables.countries.get(i)) for i in built["ids"]]
    built["authors_seen"] = len(tables.works)
    built["backbone_works"] = len(backbone)
    built["edge_works"] = tables.edge_works
    built["hyper_works"] = tables.hyper_works
    return built


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return (text + "\n").encode("utf-8")


def _graph_payload(
    name: str,
    built: Mapping[str, Any],
    info: Mapping[str, tuple[Any, ...]],
    count: int,
    edges: Sequence[tuple[int, int, int]],
) -> dict[str, Any]:
    """Compact JSON for the first ``count`` nodes (canonical order) and the given edges."""
    node_rows = []
    for i in range(count):
        inst_id = built["ids"][i]
        name_, ror, country, kind = info[inst_id]
        node_rows.append(
            [inst_id, name_, ror, country, kind, built["works"][i], built["community"][i]]
        )
    edge_rows = [[a, b, w] for a, b, w in edges if a < count and b < count]
    return {
        "schema_version": SCHEMA_VERSION,
        "graph": name,
        "nodes": {"fields": list(NODE_FIELDS), "rows": node_rows},
        "edges": {"fields": list(EDGE_FIELDS), "rows": edge_rows},
        "communities": built["communities"],
    }


def _author_payload(
    name: str,
    built: Mapping[str, Any],
    count: int,
    edges: Sequence[tuple[int, int, int]],
) -> dict[str, Any]:
    """Compact author JSON: id, public name, primary country, works, community per node."""
    node_rows = [
        [
            built["ids"][i],
            built["names"][i],
            built["countries"][i],
            built["works"][i],
            built["community"][i],
        ]
        for i in range(count)
    ]
    edge_rows = [[a, b, w] for a, b, w in edges if a < count and b < count]
    return {
        "schema_version": SCHEMA_VERSION,
        "graph": name,
        "nodes": {"fields": list(AUTHOR_NODE_FIELDS), "rows": node_rows},
        "edges": {"fields": list(EDGE_FIELDS), "rows": edge_rows},
        "communities": built["communities"],
    }


def _phone_view(
    built: Mapping[str, Any],
    phone_cap: int,
    phone_budget: int,
    phone_start_k: int,
) -> tuple[int, list[tuple[int, int, int]], dict[str, Any]]:
    """First ``phone_cap`` nodes and their edges thinned to the phone budget."""
    count = len(built["ids"])
    phone_count = min(phone_cap, count)
    pairs = [e for e in built["edges_unthinned"] if e[0] < phone_count and e[1] < phone_count]
    edges, thinning = thin_edges(pairs, phone_count, budget=phone_budget, start_k=phone_start_k)
    return phone_count, edges, thinning


def _pack_positions(positions: Sequence[tuple[float, float]]) -> bytes:
    flat: list[float] = []
    for x, y in positions:
        flat.append(round(x, POSITION_DECIMALS))
        flat.append(round(y, POSITION_DECIMALS))
    return struct.pack(f"<{len(flat)}f", *flat)


def build_graphs(
    raw_dir: str | Path,
    *,
    node_cap: int = NODE_CAP,
    phone_cap: int = PHONE_NODE_CAP,
    max_institutions: int = MAX_INSTITUTIONS_PER_WORK,
    layout_iterations: int = LAYOUT_ITERATIONS,
    edge_budget: int = DESKTOP_EDGE_BUDGET,
    start_k: int = DESKTOP_START_K,
    phone_edge_budget: int = PHONE_EDGE_BUDGET,
    phone_start_k: int = PHONE_START_K,
    author_node_cap: int = AUTHOR_NODE_CAP,
    author_phone_cap: int = AUTHOR_PHONE_NODE_CAP,
    max_authors: int = MAX_AUTHORS_PER_WORK,
    author_edge_budget: int = DESKTOP_EDGE_BUDGET,
    author_start_k: int = DESKTOP_START_K,
    author_phone_edge_budget: int = PHONE_EDGE_BUDGET,
    author_phone_start_k: int = PHONE_START_K,
    pollution_core: Mapping[str, Any] | None = None,
) -> GraphBuild:
    """Build every file of the global graph set (institutions and authors) from the raw store."""
    works_insts, info, summary = read_raw_works(raw_dir)
    if not works_insts:
        raise ValueError("no works with institutions in the raw store")
    built = build_institution_graph(
        works_insts,
        node_cap=node_cap,
        max_institutions=max_institutions,
        layout_iterations=layout_iterations,
        edge_budget=edge_budget,
        start_k=start_k,
    )
    count = len(built["ids"])
    phone_count, phone_edges, phone_thinning = _phone_view(
        built, phone_cap, phone_edge_budget, phone_start_k
    )
    full = _graph_payload(GRAPH_NAME, built, info, count, built["edges"])
    phone = _graph_payload(PHONE_GRAPH_NAME, built, info, phone_count, phone_edges)
    layout = _pack_positions(built["positions"])

    core = pollution_core if pollution_core is not None else load_pollution_core()
    backbone = read_backbone(raw_dir, list(core["core_terms"]))
    author = build_author_graph(
        backbone.works,
        node_cap=author_node_cap,
        max_authors=max_authors,
        layout_iterations=layout_iterations,
        edge_budget=author_edge_budget,
        start_k=author_start_k,
    )
    author_count = len(author["ids"])
    author_phone_count, author_phone_edges, author_phone_thinning = _phone_view(
        author, author_phone_cap, author_phone_edge_budget, author_phone_start_k
    )
    author_full = _author_payload(AUTHOR_GRAPH_NAME, author, author_count, author["edges"])
    author_phone = _author_payload(
        AUTHOR_PHONE_GRAPH_NAME, author, author_phone_count, author_phone_edges
    )
    author_layout = _pack_positions(author["positions"])

    files = {
        GRAPH_NAME: _json_bytes(full),
        PHONE_GRAPH_NAME: _json_bytes(phone),
        "layout": layout,
        AUTHOR_GRAPH_NAME: _json_bytes(author_full),
        AUTHOR_PHONE_GRAPH_NAME: _json_bytes(author_phone),
        "authors_layout": author_layout,
    }
    sizes = {key: len(value) for key, value in files.items()}
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": summary.generated_at,
        "query_version": summary.query_version,
        "query_hash": summary.query_hash,
        "screening_status": SCREENING_STATUS,
        "what_this_is_and_is_not": WHAT_THIS_IS,
        "source": {
            "raw_pages": summary.pages,
            "works_distinct": summary.works,
            "works_with_institutions": summary.works_with_institutions,
            "institutions_seen": summary.institutions_seen,
            "component_institutions": built["component_nodes"],
            "institution_pairs_with_edges": built["edge_pairs_total"],
        },
        "caps": {
            "node_cap": node_cap,
            "phone_node_cap": phone_cap,
            "max_institutions_per_work_for_edges": max_institutions,
            "edge_rule": EDGE_RULE,
            "component_rule": COMPONENT_RULE,
            "edge_budget": edge_budget,
            "phone_edge_budget": phone_edge_budget,
            "thinning_rule": THINNING_RULE,
        },
        "seed": SEED,
        "graphs": {
            GRAPH_NAME: {
                "file": FILE_NAMES[GRAPH_NAME],
                "bytes": sizes[GRAPH_NAME],
                "nodes": count,
                "edges": len(built["edges"]),
                "thinning": built["thinning"],
                "communities": built["communities"],
                "community_method": COMMUNITY_METHOD,
                "layout_file": FILE_NAMES["layout"],
                "layout_bytes": sizes["layout"],
                "layout_method": LAYOUT_METHOD,
                "layout_iterations": layout_iterations,
                "layout_format": LAYOUT_FORMAT,
            },
            PHONE_GRAPH_NAME: {
                "file": FILE_NAMES[PHONE_GRAPH_NAME],
                "bytes": sizes[PHONE_GRAPH_NAME],
                "nodes": phone_count,
                "edges": len(phone_edges),
                "thinning": phone_thinning,
                "communities": built["communities"],
                "layout_file": FILE_NAMES["layout"],
                "layout_entries": f"the first {phone_count} entries of the layout file",
            },
            AUTHOR_GRAPH_NAME: {
                "file": FILE_NAMES[AUTHOR_GRAPH_NAME],
                "bytes": sizes[AUTHOR_GRAPH_NAME],
                "nodes": author_count,
                "edges": len(author["edges"]),
                "thinning": author["thinning"],
                "communities": author["communities"],
                "community_method": COMMUNITY_METHOD,
                "layout_file": FILE_NAMES["authors_layout"],
                "layout_bytes": sizes["authors_layout"],
                "layout_method": AUTHOR_LAYOUT_METHOD,
                "layout_iterations": layout_iterations,
                "layout_format": LAYOUT_FORMAT,
            },
            AUTHOR_PHONE_GRAPH_NAME: {
                "file": FILE_NAMES[AUTHOR_PHONE_GRAPH_NAME],
                "bytes": sizes[AUTHOR_PHONE_GRAPH_NAME],
                "nodes": author_phone_count,
                "edges": len(author_phone_edges),
                "thinning": author_phone_thinning,
                "communities": author["communities"],
                "layout_file": FILE_NAMES["authors_layout"],
                "layout_entries": f"the first {author_phone_count} entries of the layout file",
            },
        },
        "author_graph": {
            "what_this_is_and_is_not": AUTHOR_WHAT_THIS_IS,
            "pollution_core_version": str(core["version"]),
            "backbone": {
                "rule": BACKBONE_RULE,
                "core_terms": len(core["core_terms"]),
                "works_matching": backbone.matching,
                "works_distinct": backbone.seen,
                "backbone_works_with_authors": author["backbone_works"],
                "authors_seen": author["authors_seen"],
                "works_with_edges": author["edge_works"],
                "hyper_authorship_works_without_edges": author["hyper_works"],
                "component_authors": author["component_nodes"],
                "author_pairs_with_edges": author["edge_pairs_total"],
            },
            "caps": {
                "node_cap": author_node_cap,
                "phone_node_cap": author_phone_cap,
                "max_authors_per_work_for_edges": max_authors,
                "edge_rule": AUTHOR_EDGE_RULE,
                "component_rule": COMPONENT_RULE,
                "edge_budget": author_edge_budget,
                "phone_edge_budget": author_phone_edge_budget,
                "thinning_rule": THINNING_RULE,
                "name_rule": NAME_RULE,
                "names_are_public": "names are public OpenAlex author names",
            },
        },
    }
    files["manifest"] = _json_bytes(manifest)
    return GraphBuild(files=files, manifest=manifest)


def _forbidden_key_hits(value: object) -> set[str]:
    """Forbidden field names found as keys anywhere in a parsed JSON value."""
    hits: set[str] = set()
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                hits.add(str(key))
            hits |= _forbidden_key_hits(item)
    elif isinstance(value, list):
        for item in value:
            hits |= _forbidden_key_hits(item)
    return hits


def check_outputs(out_dir: str | Path) -> list[str]:
    """Schema, cap and size problems in the committed files (empty list when all pass)."""
    out = Path(out_dir)
    problems: list[str] = []
    paths = {key: out / name for key, name in FILE_NAMES.items()}
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        return [f"missing: {', '.join(missing)}"]
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    if manifest.get("schema_version") != SCHEMA_VERSION:
        problems.append("manifest schema_version is not bqv-v1")
    if manifest.get("screening_status") != SCREENING_STATUS:
        problems.append("manifest screening_status is not unscreened_query_hit")
    layout_sizes = {"layout": paths["layout"].stat().st_size}
    layout_sizes["authors_layout"] = paths["authors_layout"].stat().st_size
    graph_specs = (
        (GRAPH_NAME, NODE_CAP, NODE_FIELDS, "layout"),
        (PHONE_GRAPH_NAME, PHONE_NODE_CAP, NODE_FIELDS, "layout"),
        (AUTHOR_GRAPH_NAME, AUTHOR_NODE_CAP, AUTHOR_NODE_FIELDS, "authors_layout"),
        (AUTHOR_PHONE_GRAPH_NAME, AUTHOR_PHONE_NODE_CAP, AUTHOR_NODE_FIELDS, "authors_layout"),
    )
    for graph_key, cap, fields, _ in graph_specs:
        payload = json.loads(paths[graph_key].read_text(encoding="utf-8"))
        rows = payload["nodes"]["rows"]
        entry = manifest["graphs"][graph_key]
        if payload.get("schema_version") != SCHEMA_VERSION or payload["nodes"]["fields"] != list(
            fields
        ):
            problems.append(f"{graph_key}: schema mismatch")
        if len(rows) > cap or len(rows) != entry["nodes"]:
            problems.append(f"{graph_key}: node count {len(rows)} breaks cap {cap} or manifest")
        if paths[graph_key].stat().st_size != entry["bytes"]:
            problems.append(f"{graph_key}: manifest bytes are stale")
        for a, b, _ in payload["edges"]["rows"]:
            if not (0 <= a < len(rows) and 0 <= b < len(rows)) or a >= b:
                problems.append(f"{graph_key}: edge {a}-{b} out of range or unordered")
                break
        if graph_key in (AUTHOR_GRAPH_NAME, AUTHOR_PHONE_GRAPH_NAME):
            forbidden = sorted(_forbidden_key_hits(payload))
            if forbidden:
                problems.append(f"{graph_key}: forbidden fields {forbidden}")
    full = manifest["graphs"][GRAPH_NAME]
    if (
        layout_sizes["layout"] != 8 * full["nodes"]
        or full["layout_bytes"] != layout_sizes["layout"]
    ):
        problems.append("layout file length does not match 8 bytes per node")
    author_full = manifest["graphs"][AUTHOR_GRAPH_NAME]
    if (
        layout_sizes["authors_layout"] != 8 * author_full["nodes"]
        or author_full["layout_bytes"] != layout_sizes["authors_layout"]
    ):
        problems.append("authors layout file length does not match 8 bytes per node")
    return problems
