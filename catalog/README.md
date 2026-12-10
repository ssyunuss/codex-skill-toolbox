# Catalog provenance

This snapshot lists 1,844 distinct skill guides from 54 publisher repositories. Each link addresses a specific `SKILL.md` at a 40-character Git revision. Tags describe the publisher's field and, where available, terms found in the guide's name or catalog description. A tag can help with discovery. It does not certify that a workflow ran successfully.

The snapshot joins the original toolbox's content inventory and search index by publisher and normalized content digest. The builder selects subject-focused repositories and a small set of named software engineering guides, uses the original file path within each source repository, and rejects fixture paths. It deduplicates both guide content and repeated names within a publisher. For accounting, the selection covers bookkeeping, invoices, reconciliation, payroll, statements, ledgers, budgets, cash flow and freelance work.

The exported fields are the guide name, repository slug, source link, tags and normalized SHA-256. Normalization decodes UTF-8, removes the BOM, converts CRLF to LF, trims outer whitespace and encodes UTF-8. Use this normalization before comparing a downloaded file to its catalog digest. The snapshot contains bibliographic metadata. Follow its source link to read the guide and the publisher's terms. Publisher popularity, current availability of remote repositories and task success rates have not been measured by this catalog.

## Rebuild from the source inventories

The search CLI uses the bundled JSON and Python's standard library. Maintainers with the original inventories can regenerate it using the optional `dulwich` package to inspect the local publisher checkouts read-only.

```sh
python tools/build_catalog.py --inventory CONTENT_INVENTORY.csv --index SEARCH_INDEX.json --publisher-reports PUBLISHER_REPORTS --verify-checkouts --output catalog/skills.json
python -B -m unittest discover -s tests -p test_catalog.py
```

`--publisher-reports` accepts optional commit and path evidence. With `--verify-checkouts`, the builder checks the upstream origin and compares the committed file contents to the indexed digest. Without a verified revision the builder can generate a default-branch link for local exploration. The published snapshot's tests require an immutable revision for every guide.
