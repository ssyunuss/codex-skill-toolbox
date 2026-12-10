---
name: wordpress-block-pattern-editor
description: Prepare editable Gutenberg block patterns for WordPress, inspect a project's block-theme capabilities and produce pattern-import JSON.
---

# Prepare an editable block pattern

Start with the original [product photography pattern](../../examples/wordpress/product-photo-pattern.json). It has a title, group, headings, paragraphs, a button and a matching anchor for its target. Edit the block markup and the JSON title to fit the requested content. Keep block delimiters paired, heading levels ordered and external link destinations explicit.

A local Node.js wrapper can inspect a project's theme structure. Prepare the two pinned WordPress upstream inspection scripts once. Run the example against the included block-theme fixture.

```shell
python tools/prepare_specialty.py wordpress
node skills/wordpress-block-pattern-editor/scripts/inspect-theme.mjs examples/wordpress/theme
```

The sample contains one version 3 theme with a templates directory. The JSON result reports project and theme capabilities and includes the local path you inspected. Review that path before sharing output. If a WordPress editor is available, import the edited pattern JSON on a test site, inspect its blocks and follow its button. Report which editor checks you ran. [WordPress pattern guidance](https://github.com/WordPress/agent-skills/tree/2410a9f553542c213f1605db8e02e70acae8e43a/skills/wp-patterns)
