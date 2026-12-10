---
name: yerel-beceri-cantasi
description: Find and combine local Codex skills, publisher guides, and available MCP tools for a requested deliverable. Kullanıcı sonucu tarif ettiğinde uygun becerileri ve araçları bul, birlikte kullan ve çıktıyı doğrula.
---

# Codex Skill Toolbox · Yerel beceri çantası

Use the user's requested outcome and acceptance conditions. When invoked by name alone, apply the toolbox to the active task. In an empty chat, ask what the user wants to make or solve.

1. Search using the original task. Use the connected catalog MCP's `search_all` or run the following command with the **absolute path to the `lookup.py` beside this guide**. It searches skills, the official MCP Registry snapshot, community repositories and the Docker MCP Catalog locally. On Windows, `py -3.12` can replace `python`.

   ```text
   python "<toolbox directory>/lookup.py" search "<requested outcome>" --limit 8 --json
   ```

2. Open the matching local guide at the returned path. For a catalog reference, inspect the source and dependencies. A directory entry describes a possible tool. Check the current client's tool list and make a real call before relying on an MCP connection. Keep file contents and customer details local when searching public sources.
3. If the first page misses a requirement, repeat the search with the artifact's file type or appropriate technical term. Use each source's `next_offset` to review more results. For several deliverables, use `lookup.py batch tasks.json results` with an entry per deliverable and its dependencies. Combine the relevant skills and pass intermediate files to the next step. Retain the user's constraints throughout.
4. Choose by evidence from the requested task. For a print handoff, for example, check physical dimensions and reopen the print and cut files together. For tabular work, reconcile the values with the input. Run the chosen method, inspect the deliverable, and report what was verified and any remaining limitations.

Kullanıcı yalnızca `$yerel-beceri-cantasi` yazdığında sohbetteki açık görevi esas al. Görev yoksa hangi sonucu istediğini sor. Gereken becerileri görevden ve varsa dosyalardan çıkar. Sonuçlar yetersizse terimleri değiştir, diğer adayları incele ve gerekli uzmanlıkları birleştir. Son dosyayı açıp kullanıcının ölçütleriyle karşılaştır.
