# Skill catalog provenance

The complete input index contains **18,865 unique local guide revisions**. The public catalog describes guides using publisher links, identifiers and short topic tags. The release also ships locally runnable guides under [skills](../skills/).

[Coverage for this snapshot](coverage.json) accounts for each input revision exactly once. `published` counts indexed records with a public source. `distinct_source_urls` counts the different addresses those records point to. Two historical local revisions can point to the same upstream file. `bundled` counts first-party guides present in the release. The remaining entries are reported in aggregate under `withheld`.

The [complete identifier ledger](skill-coverage-ledger.json.gz) stores every original SHA-256 and its publication status, sorted by digest. These are the only per-record fields for withheld entries. Decompress this ordinary gzip JSON file to reconcile your own inventory without exposing guide names, paths or source links.

The [publisher supplement](publisher-supplement.json) covers a separate set of 12 publisher and registry receipts. Two files already appear in the primary index by normalized content digest. The supplement lists the ten additional candidates' publication outcome and distinguishes a fresh content match from a historical receipt. Search reads both collections. Primary-ledger totals exclude these additional candidates.

## Reading an entry

| Field | Meaning |
| --- | --- |
| `name`, `publisher` | Indexed guide identifier and its upstream repository or publisher domain |
| `url`, `reference` | Link to the source and the evidence supporting it |
| `sha256` | Digest of the normalized, indexed Markdown |
| `upstream_sha256` | Digest of the linked original or newer publisher Markdown when it differs from the local revision |
| `topics` | Search terms drawn from a controlled vocabulary and broad publisher subjects |

A `verified_git_guide` points to a Markdown file at a fixed Git commit. The builder matches the file's normalized bytes against a local Git object or an anonymously retrieved upstream document. It checks public visibility of the repository revision with a committed file. A `publisher_document` links to the publisher's verified document. A `publisher_package` links to a publisher archive whose guide was verified without executing or extracting its files. A `publisher_updated_document` is a live document on the original publisher domain whose guide name still matches and whose current digest differs.

For digest comparisons, decode UTF-8, remove the BOM, convert CRLF to LF, trim outer whitespace, encode UTF-8 and compute SHA-256. Opening a source or running its workflow can require an application, account or additional dependencies. The catalog verifies provenance. It does not measure success rates, popularity or the current availability of every external service.

## How the snapshot is built

1. Enumerate every revision in the input index. Locate its publisher evidence using the content inventories, checkout paths, historical intake receipts, and recorded metadata-normalization relationships.
2. Check the indexed file's digest. Review publication eligibility using the declared purpose, source, path and Markdown. For a linked upstream revision with different bytes, check the upstream content as well. Exclusions from independent review apply to alternate local revisions of the same source target.
3. Verify the upstream reference. Include confirmed public guides across publishers and subjects. Record unresolved or unsuitable revisions by aggregate reason. The released JSON contains metadata and public source addresses.
4. Discover installed guides separately at runtime. Search retains matching alternatives, while selection prefers a readable local copy when a relevant namesake exists.

## Building from the original inventories

The search CLI uses the bundled JSON and Python's standard library. The catalog maintenance command needs `dulwich`, the historical source inventories and publisher checkouts, plus network access to verify upstream availability.

```sh
python tools/build_catalog.py --inventory CONTENT_INVENTORY.csv --additional-inventory EXTENDED_INVENTORY.csv --index SEARCH_INDEX.json --evidence-dir EVIDENCE_DIRECTORY --bundle-root skills --output catalog
python -B -m unittest discover -s tests -p test_catalog.py
```

The build writes [skills.json](skills.json), [coverage.json](coverage.json) and the [identifier ledger](skill-coverage-ledger.json.gz). Public hosts can move or update their content, so a later build can produce different coverage.
