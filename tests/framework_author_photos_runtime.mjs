import assert from "node:assert/strict";
import {loadAuthorPhotos, withOpenPhoto} from "../framework/src/components/author_photos.js";

const entry = {thumb_url: "https://upload.wikimedia.org/a.jpg", source_url: "https://commons.wikimedia.org/wiki/File:a.jpg", credit: "Ann", license: "CC BY 4.0", license_url: "https://creativecommons.org/licenses/by/4.0/"};
assert.equal(withOpenPhoto({photo: {thumb_url: "https://x/approved.jpg"}}, entry).photo.thumb_url, "https://x/approved.jpg");
assert.equal(withOpenPhoto({bio: "b"}, entry).photo.credit, "Ann");
assert.equal(withOpenPhoto({bio: "b"}, entry).bio, "b");
assert.equal(withOpenPhoto(undefined, undefined), undefined);
assert.deepEqual(Object.keys(withOpenPhoto(undefined, entry).photo).sort(), ["credit", "license", "license_url", "source_url", "thumb_url"]);

let calls = 0;
const fetcher = async () => { calls += 1; return {ok: true, json: async () => ({authors: {A1: entry}})}; };
const first = await loadAuthorPhotos(fetcher, (p) => p);
await loadAuthorPhotos(fetcher, (p) => p);
assert.equal(first.A1.credit, "Ann");
assert.equal(calls, 1);
console.log("author photos runtime ok");
