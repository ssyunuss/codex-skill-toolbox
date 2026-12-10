---
name: localization-file-patching
description: Apply BPS or IPS game language-resource patches to a verified data-file version and produce a patched copy with an exact rollback backup.
---

# Apply an existing localization patch

Use a trusted publisher's patch and user-selected language data. Match the supported version by the publisher's SHA-256 values when supplied. The pinned Floating IPS Windows CLI runs locally. From the toolbox root, generate the synthetic menu and apply its patch into a new directory.

```shell
python tools/prepare_specialty.py localization
python examples/localization/make_demo.py menu-demo
python skills/localization-file-patching/scripts/patch_file.py apply --source menu-demo/menu.txt --patch menu-demo/menu.ips --output menu-result --source-sha256 30807f392ff69f14cb06539e2adb39ed1f60f619918c82af4fa738d15d7d3908 --target-sha256 37bb80c38447bf167dbcb8fa5a26cdc7c7b1890c5e88da5858f1937620ef12f8
```

Open `menu-result/localized.bin` as UTF-8. It contains “Menu: OYNA”. The directory includes `original.bin` and a hash receipt. BPS embeds source and target CRC32; IPS does not. Read the result in the relevant resource viewer. On an explicit request to replace the target file, use `install --delivery menu-result --file menu-demo/menu.txt`; `restore` with those arguments restores the checked original. Use the matching source and target hashes for each real patch. The example demonstrates a resource file, without a game installation. [Floating IPS v198](https://github.com/Sir-Walrus/Flips/releases/tag/v198)
