# Offline MCP catalogs

Search the official registry, community repositories, and Docker products with Python 3.11 or later.

```sh
python mcp_catalog.py search "Blender"
python mcp_catalog.py search "music" --source community --limit 10 --offset 10 --json
python mcp_catalog.py search "cloudflare-docs" --source docker --json
python lookup.py search "prepare a spreadsheet report" --json
```

Each result gives a public identifier, source, origin link, and topic labels. Docker results link to a product page and include the upstream GitHub repository when the source identifies one. The server reads these files locally. A listing records discovery at the snapshot date. Multiple products can share a repository, and the same project can appear in more than one source.

## Sources

The 8 December 2026 registry snapshot contains 84,196 public server records. Each official link resolves through the Registry API. [About the official MCP Registry](https://modelcontextprotocol.io/registry/about)

The community snapshot contains 5,022 public repository identifiers. The upstream list came from the **Server Implementations** section of `punkpeye/awesome-mcp-servers` at commit `c2594621fe84e5798ed468b2157f52e2e0dcfa4c`. The pinned README's SHA-256 is `48de8c020e93f549ac0cee2bddcc26e94c85412c2e08ba902e1759b062134278`. [Pinned community README](https://github.com/punkpeye/awesome-mcp-servers/blob/c2594621fe84e5798ed468b2157f52e2e0dcfa4c/README.md)

The full Docker MCP Catalog v3 was retrieved on 10 December 2026. Its 315 product IDs include every one of the 309 products retained in the 9 December local inventory. All 309 repository associations agreed, including the products with no repository. The original 9 December file and the 10 December download have different byte hashes. The manifest records both. The 265 published Docker products include 193 with a repository link and 72 with a product page alone. Those 193 listings reference 145 distinct repositories, 42 of which also occur in the published community snapshot. [Docker MCP Catalog documentation](https://docs.docker.com/ai/mcp-catalog-and-toolkit/catalog/) · [Docker catalog v3 JSON](https://desktop.docker.com/mcp/catalog/v3/catalog.json)

## Coverage

[The manifest](mcp-manifest.json) records source timestamps, counts and input/output checksums. [The compressed coverage ledger](mcp-coverage-ledger.json.gz) accounts for every withheld input by source. Each entry is a pair containing the lowercase SHA-256 of the exact upstream identifier encoded as UTF-8, followed by an outcome code. Within each source, the published and withheld identifier sets are disjoint. Their union reproduces the source's complete identity set. The manifest's `identity_set_sha256` hashes the sorted, newline-separated digests with no trailing newline.

The builder uses names, descriptions and source categories to identify a public function. It assigns the “other public services” label when a concrete use lies outside its topic vocabulary. It checks ambiguous capabilities more closely for publishers that work across sensitive and ordinary topics. Public health incidence reporting and software patch inventories have informational uses. Each input counts once. The manifest distinguishes private markers, sensitive scope, entries requiring more review, and descriptions too vague to classify. The distributed data contains identifiers and controlled topics. This is a metadata review; it does not establish a server's behavior at runtime.

To reproduce a snapshot, supply the two compressed inventories and the complete Docker v3 JSON matching the input hashes. The first two use `name`, `source`, `title`, `description`, `categories`, `repositoryUrl`, and `publisherNamespace`, with `recordCount`, `fetchedAt` and `source` in the containing object. The community input includes its historical `dockerCatalog` section. Use the recorded retrieval timestamp for the full Docker JSON.

```sh
python tools/build_mcp_catalog.py registry-index.json.gz repo-index.json.gz docker-catalog.json --docker-retrieved 2026-12-10T10:46:45Z --output catalog
python -m unittest discover -s tests -p test_mcp_catalog.py -v
```
