---
name: unity-avatar-package-preflight
description: Inspect Unity project and VRChat avatar package declarations, locked versions and embedded packages on disk.
---

# Inspect avatar project packages

Use the Unity project directory containing `Packages/` and `ProjectSettings/`. From the toolbox root with Pillow installed, run the inspection and read the JSON result.

```sh
python workflows/run.py unity-avatar-package-preflight --input "/path/to/avatar-project"
```

The result describes the Unity version and package manifests. Actual import, avatar appearance and VRChat build validation require the project editor.
