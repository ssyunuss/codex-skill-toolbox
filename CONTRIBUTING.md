# Contributing

For a catalog correction, include the guide name, its public upstream URL, and the proposed change to its topics or source. For a new runnable skill, add a `skills/<name>/SKILL.md` guide with its input, output, command and dependencies. Include a small original example under `examples/` that another person can run and check.

Use repository-relative paths in guides and keep optional dependencies with the skill that needs them. Share only files you are entitled to publish. Reference third-party guides by their publisher links.

The installer takes its file list from `bundle-files.txt`. After staging a new or renamed runtime file, regenerate the list and run the checks from the repository root.

```sh
python tools/make_bundle.py
python tools/make_bundle.py --check
python -m unittest discover -s tests
```

For changes to the optional MCP server, install `mcp/requirements.txt` in a virtual environment and try the changed operation through an MCP client. Describe the input and the result in your contribution.
