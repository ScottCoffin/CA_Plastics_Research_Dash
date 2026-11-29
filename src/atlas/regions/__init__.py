"""Region registry, predicates and hosting policy."""

from atlas.regions.hosting import HostingTier, hosting_tier
from atlas.regions.registry import (
    DEFAULT_REGISTRY_PATH,
    Predicate,
    Region,
    Registry,
    get_region,
    load_registry,
    parse_registry,
    regions,
)

__all__ = [
    "DEFAULT_REGISTRY_PATH",
    "HostingTier",
    "Predicate",
    "Region",
    "Registry",
    "get_region",
    "hosting_tier",
    "load_registry",
    "parse_registry",
    "regions",
]
