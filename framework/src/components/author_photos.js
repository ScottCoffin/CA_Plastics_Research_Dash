// Open-licence author photos (Wikimedia Commons) from site/data/global/author_photos.json.
// One shared request per page; any failure means "no photos", never an error.
import {globalDataUrl} from "./atlas.js";

let photosPromise = null;

export function loadAuthorPhotos(fetcher = fetch, url = globalDataUrl) {
  if (!photosPromise) {
    photosPromise = Promise.resolve()
      .then(() => fetcher(url("author_photos.json")))
      .then((response) => (response.ok ? response.json() : null))
      .then((doc) => (doc && doc.authors && typeof doc.authors === "object" ? doc.authors : {}))
      .catch(() => ({}));
  }
  return photosPromise;
}

// Owner-approved or shard photos win; the open Commons photo only fills an empty slot.
export function withOpenPhoto(profile, entry) {
  const base = profile && typeof profile === "object" ? profile : {};
  if (base.photo && base.photo.thumb_url) return profile;
  if (!entry || !entry.thumb_url) return profile;
  return {...base, photo: {thumb_url: entry.thumb_url, source_url: entry.source_url, credit: entry.credit, license: entry.license, license_url: entry.license_url}};
}
