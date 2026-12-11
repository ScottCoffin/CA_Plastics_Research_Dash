// GX-4: load the public GX-3 record and optional scoped detail.
import {REGION_SLUGS} from "./atlas.js";
import {ATLAS_REGIONS} from "./region_registry.js";
import {authorShardPath, fetchAuthorShard, loadGlobalAuthor, loadAuthorProfile as loadSharedAuthorProfile, mergeAuthor, parseAuthorRoute as parseSharedAuthorRoute, resolveGlobalAuthorBase as resolveSharedGlobalAuthorBase, GX3_BASE_URL} from "./shared/author_page.js";

export {authorShardPath, fetchAuthorShard, loadGlobalAuthor, mergeAuthor, GX3_BASE_URL};
export const loadAuthorProfile = (id, scope = "", options = {}) =>
  loadSharedAuthorProfile(id, scope, {registry: ATLAS_REGIONS, ...options});
export const parseAuthorRoute = (hash = "", search = "") => {
  const route = parseSharedAuthorRoute(hash, search);
  return {...route, scope: REGION_SLUGS.includes(route.scope) ? route.scope : ""};
};

export const resolveGlobalAuthorBase = (...args) => resolveSharedGlobalAuthorBase(...args);
