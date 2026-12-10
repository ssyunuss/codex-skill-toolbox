---
name: yerel-beceri-cantasi
description: Find and combine local Codex skills, publisher guides, and available MCP tools for a requested deliverable. Kullanıcı sonucu tarif ettiğinde uygun becerileri ve araçları bul, birlikte kullan ve çıktıyı doğrula.
---

# Codex Skill Toolbox · Yerel beceri çantası

Use the user's requested outcome and acceptance conditions. When invoked by name alone, apply the toolbox to the active task. In an empty chat, ask what the user wants to make or solve.

1. Search using the original task in the user's language. Use the connected catalog MCP's `select_for_task` when available. Otherwise run the following command using the **absolute path to the `toolbox.py` beside this guide**. On Windows, `py -3.12` can replace `python`.

   ```text
   python "<toolbox directory>/toolbox.py" select "<requested outcome>" --limit 8 --json
   ```

2. Open the matching local guide at the returned path. For a catalog reference, follow the publisher link, check its scope and dependencies, and use the relevant guidance. Check the current tool list before relying on an MCP connection. Keep file contents and customer details local when searching public sources.
3. If the first page misses a requirement, repeat the search with the artifact's file type, the appropriate technical term, or its English equivalent. Use `--offset` to review more results. For a task with several outputs, search for each missing output, combine the relevant skills, and pass intermediate files to the next step. Retain constraints such as dimensions, language, audience and privacy throughout.
4. Choose by evidence from the requested task. For a print handoff, for example, check physical dimensions and reopen the print and cut files together. For tabular work, reconcile the values with the input. Run the chosen method, inspect the deliverable, and report what was verified and any remaining limitations.

**Türkçe kullanım.** Kullanıcı yalnızca `$yerel-beceri-cantasi` yazdığında sohbetteki açık görevi esas al. Görev yoksa hangi sonucu istediğini sor. Gereken becerileri görevden ve varsa dosyalardan çıkar. Sonuçlar yetersizse terimleri değiştir, diğer adayları incele ve gerekli uzmanlıkları birleştir. Son dosyayı açıp kullanıcının ölçütleriyle karşılaştır.
