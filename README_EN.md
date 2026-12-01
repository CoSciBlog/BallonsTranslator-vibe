<p align="center">
  <img
    width="256"
    alt="Spinning fox animation"
    src="https://github.com/user-attachments/assets/fe44e9a6-c7da-4bc5-8421-87fd6c38a0ba"
  />
</p>

<h1 align="center">BallonsTranslator</h1>

<p align="center">Yet another computer-aided comic/manga translation tool powered by deep learning.</p>

<p align="center">
  English | <a href="/doc/README_RU.md">Русский</a> | <a href="/doc/README_JA.md">日本語</a> | <a href="/doc/README_ES.md">Español</a> | <a href="/doc/README_FR.md">Français</a> | <a href="/doc/README_PT-BR.md">pt-BR</a> | <a href="/doc/README_KO.md">한국어</a> | <a href="/doc/README_ID.md">Indonesia</a> | <a href="/doc/README_VI.md">Tiếng Việt</a>
</p>

<p align="center">
  <a href="https://t.me/BallonTranslatorforum"><img src="https://img.shields.io/badge/Telegram-Discussion%20Group-26A5E4?style=flat-square&logo=telegram&logoColor=white" style="vertical-align: middle;" alt="Telegram Group"/></a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <span style="vertical-align: middle;"><b>QQ Group:</b> <code>719881337</code></span>
</p>

# Features
> [!IMPORTANT]
> **If you're sharing the translated result publicly and no experienced human translator participated in a throughout translating or proofreading, please mark it as machine translation somewhere clear to see.**

* Fully automated translation
  - Support automatic text-detection, recognition, removal, and translation. Overall performance is dependent upon these modules.
  - Typesetting is based on the formatting estimation of the original text.
  - Works decently with manga and comics.
  - Improved manga->English, English->Chinese typesetting (based on the extraction of balloon regions.).
  
* Image editing
  - Page thumbnails are enabled by default for projects of every page count. Toggle **Settings → General → Application → Show page thumbnails** to switch immediately between image previews and a compact filename list. The preference is remembered, and previews load at thumbnail resolution in the background. Choose **Page thumbnail size** from 32, 48 (default), 64, 96, or 128 px; changes apply immediately and are remembered.
  - Image upscaling finishes without a success popup; errors during upscaling or activation still display a message.
  - Right-click a page and choose **Reset page data** to immediately clear its text boxes, OCR, translations, masks, inpainting, drawings, and generated results. **Ctrl+Z** restores the latest reset before you leave the current page view, including unsaved edits from the open page. The source image is preserved, and `.page_reset_backup_*` in the project retains a recovery snapshot.
  - Support mask editing & inpainting (something like spot healing brush tool in PS)
  - Adapted to images with extreme aspect ratio such as webtoons
  
* Text editing
  - Supports WYSIWYG rich-text editing and [text style presets](https://github.com/dmMaze/BallonsTranslator/pull/311), including a theme-aware preset context menu in both light and dark modes. Use **Text Transform → Text Case** to select **Normal**, **Uppercase**, or **Lowercase** directly. This changes the displayed capitalization without replacing the stored source or translation.
  - The upstream `v1.5.21` text-engine updates are integrated: **Ink Brush** adds directional dry-brush erosion, letter and line spacing preview live while their labels are dragged, dropped sidebar text participates in Undo/Redo immediately, and transform/rectangle handles remain available after panel edits.
  - Select text boxes and use **Merge Selected Text Boxes** in the sidebar or canvas context menu, or press **Ctrl+Alt+M**, to merge only compatible neighboring groups using **Settings → Post-merge** direction, gap, and overlap rules. Separate groups remain separate, isolated boxes stay untouched, and a neighbor chain cannot merge the entire selection. Each resulting region uses the union of its visible original boxes and retains source/translation page order with one blank line between boxes. One Undo restores the complete original selection.
  - Use **Separate overlapping text boxes** in the canvas context menu to jointly reposition selected boxes in available page space with an 8 px gap. Earlier boxes may move when that makes room for the rest; unselected boxes remain fixed, Undo restores positions, and boxes stay unchanged when no valid placement exists.
  - The left sidebar also provides direct access to **Re-run Inpainting Current Page**, **Glossary Manager**, and **Pipeline History**, matching the corresponding Tools-menu actions and safeguards.
  - The gear buttons beside the footer module selectors open the corresponding full Settings page for Text Detector, OCR, Inpaint, or Translator. LLM profile editing remains available through the adjacent edit button.
  - Post-pipeline text-box merging has its own **Settings → Post-merge** page, where its direction selector is arranged below the explanatory text to remain within the settings window.
  - Supports a rich set of [text effects](https://github.com/dmMaze/BallonsTranslator/pull/1296) and [text transforms](https://github.com/dmMaze/BallonsTranslator/pull/1238)
  - The compact font-format toolbar keeps the foreground color picker beside the font selector. Stroke color is configured with the rest of the Stroke controls under **Text Effect**, avoiding duplicate controls for the same effect.
  - Hover over the text-format controls for tooltips covering alignment, writing direction, spacing, ligatures, Ruby/Furigana, effects, and transforms. Numeric controls explain dragging, typed input, and cancellation; English and German tooltips are available.
  - Use **Tools → Apply Current Text Style to All Pages...** to copy the displayed Global Font Format—including effects and transforms—to every text box in the project. The confirmed operation preserves text and geometry, saves a backup, and replaces per-character style overrides.
  - Supports find and replace across all text, source text, or translations, and Word document import/export
  - Enable **Remove translation line breaks** under **Settings → Typesetting** to replace translator-authored line breaks in new or repeated translations and let each text box wrap the result automatically. Replacing a translation clears stale rich-text paragraphs so old wrapping cannot return. **Remove Existing Line Breaks...** performs the same cleanup on already stored project translations after confirmation and saves a backup.
  - Auto layout uses the detected speech bubble as the preferred box boundary and expands the box when the final rendered text would otherwise be clipped. Boxes that fit remain inside the page. **Auto layout without stored line breaks** preserves visual wrapping while keeping the saved project translation continuous; uppercase output remains available through **Letter Case → Uppercase**.
  - **Settings → Post-merge** can combine nearby regions automatically after a successful pipeline or immediately on the current page. Direction, maximum gaps, and required overlap are configurable, and every box in a local merge group must remain compatible so a neighbor chain cannot absorb an entire page. The advanced **Tools → Region Merge Tool** remains available for label-specific rules and whole-project runs.

* User interface localization
  - Complete English and German UI catalogs; choose **Deutsch** from **View → Display Language**.
  - Translator source and target languages use localized display names without changing the identifiers stored in projects and configuration.

* Window placement
  - The main window remembers its normal size, screen position, and maximized state when the application closes. If a saved monitor is no longer connected, the window is moved onto the primary screen.
  - The pipeline progress display uses its own native title bar, so it can be moved independently while detection, OCR, inpainting, or translation is running. Stopping remains available through its dedicated **Stop** button.

* Configurable output images
  - Result images and inpainted intermediate images default to WebP at quality 88. Choose PNG, JPEG, WebP, or JPEG XL with separate quality settings in **Settings → General → Application**. WebP masks use lossless encoding to preserve exact pixel values.
  - Opening a project checks `mask`, `inpainted`, and `result` against the configured formats. The newest image for each filename is kept in the active folder. A successful conversion removes its temporary `.image_format_backup_*` folder. If an error occurs, the folder is kept for recovery.

* Low-memory LLM handoff
  - Enable **Unload local models before LLM requests** under **Settings → Pipeline** to release loaded detector, OCR, translator, and inpainter models before an LLM or Ollama request. This makes more RAM and VRAM available to the LLM; released modules load again automatically when needed.
  - The option serializes LLM pipeline stages with local translation to prevent an in-use model from being unloaded. It releases models owned by BallonsTranslator, but cannot unload a model managed by an external Ollama server.
  - Local Ollama profiles expose **Ollama Context Length**. A value above `0` uses Ollama's native `/api/chat` request with `options.num_ctx`; `0` keeps the server default. A compact estimate card shows the approximate combined RAM/VRAM range and active context length when the parameter count can be inferred from a model tag such as `27b-q4_K_M`. The adjacent **Detect** action reads `/api/show` and limits Thinking Level to the selected model's exact boolean or named reasoning controls and reports its default. If automatic thinking finishes with unusable empty content, the request is retried once with thinking disabled; explicit thinking selections are preserved. Actual allocation depends on the model architecture, quantization, GPU offloading, and parallel requests.

* Safer settings scrolling
  - Scrolling the mouse wheel over combo boxes or numeric fields in **Settings** now scrolls the surrounding page without changing the selected value. Values remain editable by clicking, typing, or using the keyboard.

* Integrated module settings and page workflow
  - **Settings → Modules** now includes dedicated **Text Detector**, **OCR**, **Inpaint**, **Translator**, and **Glossary** pages. These pages edit the same selected-module parameters used by the pipeline, without loading models merely by opening Settings.
  - Select `ysg_ctd` to combine YSG text boxes with CTD glyph masks and independent detector settings. CTBD now preserves glyphs at detection-box edges and bubble borders while avoiding false joins on tall pages, and CTD mask refinement uses the upstream vectorized implementation.
  - On Windows and macOS, **Settings → General → Typesetting** can select the Qt font backend; changing it exposes a restart action. Vertical text alignment and whitespace around tate-chu-yoko include the upstream `v1.5.20` corrections.
  - ComicTextDetector offers stride-compatible detection resolutions from 896 through 2496 px, plus confidence, NMS, and optional GPU FP16 controls. Higher GPU resolutions improve small-text detection at increased processing-time and VRAM cost; detailed tooltips explain every CTD setting and the fixed 1024 px CPU/ONNX behavior.
  - OCR and inpainting modules expose their supported quality, batching, resolution, generation, confidence, method, and precision controls with localized explanations. LaMa Large additionally offers mask closing, bounded pinhole filling, dilation size/shape, and crop-context controls, including re-inpainting. Closing defaults to a conservative 7 px ellipse with one pass; repaired gaps are saved while temporary outer dilation is not accumulated across repeated runs.
  - Each text-capable LLM profile can optionally translate all selected pages with Google Translate first and then refine the saved drafts with that profile. Auto-detection, request delay, and safe draft fallback are profile-specific; LLM refinement starts only after the complete Google stage has finished.
  - Select **Two-Step (Google/DeepL + Ollama)** to translate every selected project page with Google Translate, DeepL Free, or DeepL Pro first. Only after all machine drafts are complete and saved does the selected local Ollama text profile review and refine them page by page. The translator supports a configurable first-step delay and an optional safe fallback to the machine draft if Ollama fails. Select **google** for direct Google translation without an LLM pass.
  - LLM profiles can be duplicated with all settings, imported/exported individually or as one JSON collection, and **Auto** is the default source-language choice for compatible translators. Exports omit API keys by default; including credentials requires an explicit choice. Local Ollama profiles provide a **Download** action that checks installed text/vision models and pulls only missing selections in the background.
  - **Settings → Application** can export or import the complete application and module configuration. Credential-free backups preserve matching local credentials when imported; every import is validated, preceded by a timestamped configuration backup, and takes full effect after restart. Project data and Codex sign-in credentials are not included.
  - Enable **Review and optimize translation with LLM** in a profile’s Text settings to run a second LLM pass over each draft. The review compares the draft with the source and available page context, glossary, memory, and image, then improves natural wording, accuracy, pronouns, speaker/addressee references, gendered wording, and formality. It adds one LLM request per translated page and is disabled by default.
  - LLM translation sends all non-empty text regions from the current page together in one structured request so dialogue can be interpreted in page context. Enable **Use previous and next page as context** in the selected profile’s Text settings to additionally provide the immediately adjacent pages' source text as read-only story context. Neighboring text is never translated or saved as part of the current page; the option is disabled by default and uses additional input tokens.
  - Open **Tools → Translation Benchmark...** (`Ctrl+Shift+K`) to choose text detection, OCR, inpainting, and translation independently. Each enabled shared stage has its own module selector; disabling detection or OCR reuses the existing project text blocks. Detection, OCR, and optional inpainting each run exactly once per selected page before any LLM profile starts; the resulting text and image snapshot is then shared read-only while every profile receives independent text-block copies. When translation is enabled, two or more text-capable LLM profiles therefore compare an identical prepared basis. The compact progress line is paired with an exact completed/total step counter in the status line. As soon as a profile finishes, **Page preview** can switch between its result, the other profiles, and all benchmarked pages without changing the open project. After the dialog closes, the **Benchmark Results** button in the left toolbar lists every completed profile and model for read-only live comparison. Every run is saved in a timestamped `translation-benchmark-*` folder with selected stages, per-stage timings, a manifest, and a separate JSON file per profile; combined JSON/CSV export remains available without API keys. The benchmark never replaces the open project's text, images, translations, glossary, or translation history.
  - Use the regular sidebar Run button (`F5`) to review or change pipeline options. The adjacent lightning-marked quick-run button (`Ctrl+F5`) immediately reuses the saved options and last page range.
  - The Run dialog can re-run only inpainting from saved masks, merge compatible nearby text boxes after a successful pipeline, and use the glossary built for the current project during LLM translation. Opening a different project resets the range to all pages so an old project range cannot silently omit pages.
  - Enable **Upscale 2× first** in the Run dialog to upscale eligible pages before the enabled modules start. **Run** and **Quick Run** use the selected page range, and **Continue** uses unfinished pages across the project. Already-upscaled pages and originals with an existing factor-suffixed copy skip this step. Pipeline upscaling starts without a confirmation prompt and permanently replaces the source images it processes. The checkbox tooltip explains this. The option is unavailable when re-running inpainting from saved masks.
  - Use **Ignore page** in the thumbnail context menu to skip a page during text detection, OCR, inpainting, and translation. Result export includes the original images of ignored pages in the configured format. Ignored pages also participate in manual upscaling and batch pre-upscaling, keeping their ignored status after file renaming. Use **Tools → Upscale Entire Project 2x** to replace confirmed source images with 2× upscaled copies. Upscaled files carry their effective factor (`001_x2.png`, then `001_x4.png` after another 2× pass), while project page references and metadata are updated with the rename.
  - **On translation error** in the Run dialog can retry a failed page once, skip it, or abort the remaining pipeline. Skip remains the compatibility default.

* Batch processing
  - Open the direct **Batch Processing** title-bar entry or use **Tools → Batch Processing** (`Ctrl+Shift+B`), then select a parent folder to process its image-bearing direct child folders sequentially. Detector, primary/fallback OCR, inpainter, translator, text-capable LLM profile, glossary scope, and optional pre-upscaling are selectable per run. The selected LLM profile is used for every project and recorded in pipeline history. Enable only **Upscale images 2x** to run an upscaling-only batch without any detection, OCR, inpainting, or translation tasks. When combined with pipeline stages, every selected project is upscaled before those stages start in any project.
  - During a batch, the compact movable progress window shows a separate project progress bar above the detector, OCR, inpainting, and translation bars. Status and ETA appear directly beside each stage label. The project bar reports completed and remaining project counts, including completion restored from a matching Resume checkpoint.
  - **Completed work → Skip completed batch steps and pages** is enabled by default. Each project keeps its own `.ballontranslator_batch_resume.json`; restarting a matching run reads those project-local checkpoints plus page completion from the saved project and skips completed phases, pre-upscaling tasks, complete pipelines, and individual completed pages. Disable the option to deliberately process everything again. Single-project runs offer the same page-level behavior through **Continue** in the Run dialog.
  - Completed projects are skipped silently while completed-work skipping is enabled; one completion message is shown after the entire batch. Reusable LLM history is cleared after each project. If an LLM reaches its output limit, the current page is retried first without project history and then without the glossary. If even the current-input-only request reaches the limit, unattended Batch Processing logs and leaves that page incomplete, clears the reusable context, and continues without an intermediate popup. A later Resume run retries the incomplete page.
  - The full-width parent-folder field accepts typed or pasted paths, including quoted Windows paths. Confirm the entry or start the batch to discover its project folders; **Select folder...** remains available below the field.
  - After pre-upscaling, the page list and canvas reload the saved project before processing continues, keeping page navigation in sync with renamed source images.
  - Choose complete-project order or run detector/OCR/inpaint for every project first, unload local models, and then translate every project while keeping the LLM available. On successful completion the app can do nothing, close, hibernate, shut down, or restart Windows.
  - An optional re-inpainting step runs the selected inpainter again from the original pages using every pixel of the saved masks, including manual mask extensions beyond detected text regions. Nearby mask strokes are grouped into local context crops, while distant regions are processed separately so upscaled pages retain their native detail instead of being reduced as one full-page model request. The same operation is available for the current page or all pages under **Tools** (`Ctrl+Shift+I` for the current page).
  - In **Run (F5) → Inpainting**, enable **Optimize masks during re-inpainting** to detect remaining text after the first pass, repair it on the fresh result, and add it to the complete saved mask. **Re-inpainting mask expansion** restores the 1.4-vibe elliptical Dilate control (0–100 px radius, default 0); try a small radius for missed glyph edges. Successful runs save the expanded/combined mask, so another run with a positive radius expands it again; set it back to 0 to reuse the repaired mask. Both settings apply to current-page, selected-page, all-page, and batch re-inpainting while preserving OCR and translations. Optimization is off by default and prepares the selected detector only when enabled.

* Pipeline history
  - **Tools → Pipeline History** (`Ctrl+Shift+H`) shows start time, duration, status, stages, modules, and the LLM profile/model used for translation. Its columns start with balanced widths and can be resized freely by dragging their header dividers.
  - Normal runs, continue/render operations, re-inpainting, and batch phases are atomically stored in the respective project's `pipeline_history.json`. Batch Processing no longer creates history in the selected parent folder.

* Project glossary backend
  - Each project owns a versioned, Unicode-safe `glossary.json` with atomic autosave, migration from 1.4-vibe, duplicate detection, import/export, and a UI-independent service API.
  - Confirmed project entries are selected by Unicode-aware source matching and supplied to LLM translation under configurable entry and token budgets. Aliases are matched without rewriting source text.
  - Optional rule-based extraction records conservative OCR/translation candidates as reviewable suggestions. Exact OCR blocks retain their aligned translation even when the target contains sentence punctuation or expands into more words; untranslated candidates remain suggestions instead of being auto-confirmed. It never overwrites non-empty confirmed, protected, or rejected entries. The feature is controlled by `project_glossary_enabled`, `project_glossary_auto_extract`, and `project_glossary_postcheck` in module configuration.
  - Open **Tools → Glossary Manager** (`Ctrl+Shift+G`) for searchable entry editing, aliases/categories, review and protection, JSON import/export, sources, conflict resolution, and **Fill missing translations** recovery from unambiguous translated project text boxes. Glossary behavior is configured under **Settings → Modules → Glossary**.
  - Projects can combine their glossary with a shared writable `series_glossary.json` and read-only reference glossaries. Confirmed project decisions have highest priority and confirmed entries can be copied into the series for later chapters.
  - See [Glossary system](docs/GLOSSARY.md) for the JSON schema, 1.4-vibe migration, source priority, service API, and future batch integration.

* <details>
  <summary><i>Context-aware LLM translation & Glossary</i></summary>

  **Translation history**

  - Set **LLM Context** to **+history** to show `LLMTranslator` examples from earlier completed pages. This can keep names, terminology, and tone more consistent. Continue and selected-range runs can also use eligible earlier pages.
  - **Token budget** controls how much earlier translated text is included. Newer pages are kept first. The current page, instructions, glossary, and generated reply need additional space. The default is `10000`.
  - A larger budget gives the model more story context and drops old pages less often, but sends more input and may take longer. Local models may also need substantially more RAM/VRAM. Mainstream providers with large context windows, such as DeepSeek, can often use a higher limit. About 70% of the model's context limit is a reasonable upper bound (`90000` for a 128K model).
  - The history budget also affects prompt caching. While history grows within the budget, consecutive requests keep the same beginning; OpenAI and DeepSeek can reuse these input tokens at a discount and may respond faster. Dropping old pages changes the beginning and resets the cache. A larger budget means fewer resets but sends more history, so it is not guaranteed to cost less.

  The table below is a rough manga-page example using DeepSeek, where cached input tokens cost 10% of regular input tokens. Actual results vary by project, model, and provider.

  | Token budget | Estimated history kept (pages) | Estimated total cost vs. no history |
  |---:|---:|---:|
  | `2048` | 3–4 | 1.65× |
  | `4096` | 6–9 | 1.79× |
  | `8192` | 12–19 | 2.10× |
  | `16384` | 23–38 | 2.66× |

  **Reusable glossaries**

  - Set **Glossary File** in the Run dialog to a UTF-8 `.json`, `.txt`, or `.tsv` file. The file is read-only and can be reused across projects.
  - **Matching** sends only entries whose source terms occur on the relevant page. **All** sends every entry and may use considerably more tokens.
  - Supported formats include:

    ```text
    # Sakura-style text
    source->translation # optional note

    # Tab-separated text
    source<TAB>translation<TAB>optional note
    ```

    ```json
    [
      {"src": "source", "dst": "translation", "info": "optional note"}
    ]
    ```

  - Matching is case-insensitive and literal. Conflicting entries, malformed files, unsupported formats, and missing files stop the translation before an LLM request is sent.
  - Prior-page context and glossary injection affect only `LLMTranslator`; other translators ignore these settings.
  - The standalone **Glossary File** remains supported. Confirmed entries from the current project's `glossary.json` take priority when both sources contain the same term.

  </details>

* <details>
  <summary><i>LLM translation with visual context, page summaries, and a project summary</i></summary>

  **Vision**

  When enabled, models with vision support can use images as context for translation.

  **Summaries and memory**

  Each page summary briefly records details relevant to translation, including characters and relationships, the setting, key events, speaker clues, and unresolved references. Memory is a condensed record of the whole project built from accumulated page summaries. When older summaries no longer fit within the context budget, or when the last page finishes processing, the program sends a separate text-only request to merge those summaries into the existing memory. Subsequent translations reuse this condensed record as stable context.

  </details>

# Installation

## On Windows

**Method A (One-Click Local Environment Setup, requires PowerShell)**:
The script installs `BallonsTranslator` in the directory where you run it:
```powershell
irm https://raw.githubusercontent.com/CoSciBlog/BallonsTranslator-vibe/1.5-vibe/scripts/install.ps1 | iex
```
Or run the following command in the Command Prompt (`cmd.exe`):
```cmd
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/CoSciBlog/BallonsTranslator-vibe/1.5-vibe/scripts/install.ps1 | iex"
```


**Method B (Download Pre-configured Package)**:
Fork builds are published on the [BallonsTranslator-vibe GitHub Releases page](https://github.com/CoSciBlog/BallonsTranslator-vibe/releases) when available. Download `Ballonstranslator_win_minium.zip`, extract it, and double-click `launch_win.bat`; if the fork has not published a package yet, use Method A instead.

When `launch_win.bat` is run from a source checkout, it bootstraps uv into `.runtime/uv`, lets uv install the pinned Python version from `.python-version` into `.runtime/python`, and creates an isolated `.venv`. The uv cache also stays under `.runtime`. Neither a global Python nor a global uv installation is used. Existing virtual environments are never deleted automatically; an incomplete or mismatched `.venv` is preserved and reported with repair instructions.

These methods do not support Windows 7; Windows 7 users must install [Python 3.8](https://www.python.org/downloads/release/python-3810/) manually and run from source.

If you see errors involving `msvcp140.dll`, `c10.dll`, or `[WinError 1114]`, install or update the [Microsoft Visual C++ Redistributable x64](https://aka.ms/vc14/vc_redist.x64.exe) (Visual Studio 2015-2022; [official download notes](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)).

## macOS / Linux

The script installs `BallonsTranslator` in the directory where you run it:
```bash
curl -fLO https://raw.githubusercontent.com/CoSciBlog/BallonsTranslator-vibe/1.5-vibe/scripts/install.sh && chmod +x install.sh && ./install.sh
```

If `curl` is not available, download the script with `wget -O ...` instead. The app launches automatically after installation; later, use `cd BallonsTranslator && ./launch.sh` to start it again.

The app checks core dependencies at startup. When you select a module that needs extra libraries, the app will prompt you to install the missing optional dependencies (you can also enable automatic installation in Settings).


# Usage

**It is recommended to run the program in a terminal in case it crashed and left no information, see the following gif.** Terminal log lines begin with the local time in `HH:MM:SS` format, so long-running requests and pauses can be compared directly.
<img src="https://github.com/user-attachments/assets/ee92fbdc-718c-4e04-a876-0eff3ee2a989">
- The first time you run the application, please select the translator and set the source and target languages by clicking the settings icon.
- Open a folder containing images of a comic (manga/manhua/manhwa) that need translation by clicking the folder icon.
- Click the `Run` button and wait for the process to complete.

The font formats such as font size and color are determined by the program automatically in this process, you can predetermine those formats by change corresponding options from "decide by program" to "use global setting" in the config panel->Typesetting. (global settings are those formats shown by the right font format panel when you are not editing any textblock in the scene)
<img src="https://github.com/user-attachments/assets/fb8a8b2c-54e4-4579-8319-42a172296c80">

## Image Editing

### Inpaint Tool
<img src="https://github.com/user-attachments/assets/de0bc35d-6651-4f2f-985c-cfe9bfafb124">
<p align = "center">
Image Editing Mode, Inpainting Tool
</p>

### rect tool
<img src="https://github.com/user-attachments/assets/6c47f46f-ffd3-41fd-b667-5442be304c79">
<p align = "center">
Rect Tool
</p>

To 'erase' unwanted inpainted results, use the inpainting tool or rect tool with your **right button** pressed.
The result depends on how accurately the algorithm ("method 1" and "method 2" in the gif) extracts the text mask. It could perform worse on complex text & background.

## Text editing
<img src="https://github.com/user-attachments/assets/0f688abe-41f7-416a-85c8-e0dd6968fd00">
<p align = "center">
Text Editing Mode
</p>

<img src="https://github.com/user-attachments/assets/6d31c8a5-b909-4339-8036-7fc3ba2f014c" div align=center>
<p align=center>
Batch Text Formatting & Auto Layout
</p>

<img src="https://github.com/user-attachments/assets/1b76c164-1454-4aa7-b60c-9fbdb0968350" div align=center>
<p align=center>
OCR & Translate Selected Area
</p>

## Shortcuts
* ```A```/```D``` or ```pageUp```/```Down``` to turn the page
* ```Ctrl+Z```, ```Ctrl+Shift+Z``` to undo/redo most operations. (note the undo stack will be cleared after you turn the page)
* ```T``` to text-editting mode (or the "T" button on the bottom toolbar).
* ```W``` to activate text block creating mode, then drag the mouse on the canvas with the right button clicked to add a new text block. (see the text editing gif)
* ```P``` to image-editting mode.
* In the image editing mode, use the slider on the right bottom to control the original image transparency.
* Disable or enable any automatic modules via titlebar->run, run with all modules disabled will re-letter and re-render all text according to corresponding settings.
* Set parameters of automatic modules in the config panel.
* ```Ctrl++```/```Ctrl+-``` (Also ```Ctrl+Shift+=```) to resize image.
* ```Ctrl+G```/```Ctrl+F``` to search globally/in current page.
* On the text canvas, `1`-`9` activate the first nine text styles in displayed order and apply them to selected text blocks; `0` uses the tenth.
* For text editing: bold - ```Ctrl+B```, underline - ```Ctrl+U```, Italics - ```Ctrl+I```
* Set text shadow and transparency in the text style panel -> Effect.
* ```Alt+Arrow Keys``` or ```Alt+WASD``` (```pageDown``` or ```pageUp``` while in text editing mode) to switch between text blocks.

<img src="https://github.com/user-attachments/assets/084a250d-6a31-4344-94c0-2a5f4ba64b96">

## Headless mode (Run without GUI)
``` python
python -m ballontranslator --headless --exec_dirs "[DIR_1],[DIR_2]..."
```
Note the configuration (source language, target language, inpaint model, etc) will load from config/config.json.
If the rendered font size is not right, specify logical DPI manually via ```--ldpi ```, typical values are 96 and 72.


# Automation modules
This project is heavily dependent upon [manga-image-translator](https://github.com/zyddnys/manga-image-translator), online service and model training is not cheap, please consider to donate the project:
- Ko-fi: <https://ko-fi.com/voilelabs>
- Patreon: <https://www.patreon.com/voilelabs>
- Afdian: <https://afdian.net/@voilelabs>

[Sugoi translator](https://sugoitranslator.com/) is created by [mingshiba](https://www.patreon.com/mingshiba).
  
## Text detection
 * Support English and Japanese text detection, training code and more details can be found at [comic-text-detector](https://github.com/dmMaze/comic-text-detector)
 * Support using text detection from [Starriver Cloud (Tuanzi Manga OCR)](https://cloud.stariver.org.cn/). Username and password need to be filled in, and automatic login will be performed each time the program is launched.

   * For detailed instructions, see **Tuanzi OCR Instructions**: ([Chinese](doc/团子OCR说明.md) & [Brazilian Portuguese](doc/Manual_TuanziOCR_pt-BR.md) only)

 * `YSGDetector` models are trained by [lhj5426](https://github.com/lhj5426), these models would filter out onomatopoeia in CGs/Manga, download checkpoints from [YSGYoloDetector](https://huggingface.co/YSGforMTL/YSGYoloDetector) and put into `data/models`.
 * Select `ysg_ctd` to combine YSG text boxes with CTD glyph masks. Lines missed by CTD keep their box masks; CTD inference failure falls back to YSG masks. Its settings are independent of `ysgyolo` and `ctd`, and selecting it prepares both models.
 * `koharu-layout-highres` uses [Koharu Layout HighRes](https://huggingface.co/mayocream/koharu-layout-highres) for text detection and cleanup masks.


## OCR
 * All mit* models are from manga-image-translator, support English, Japanese and Korean recognition and text color extraction.
 * [manga_ocr](https://github.com/kha-white/manga-ocr) is from [kha-white](https://github.com/kha-white), text recognition for Japanese, with the main focus being Japanese manga.
 * [PaddleOCRVLManga](https://huggingface.co/jzhang533/PaddleOCR-VL-For-Manga) finetuned on Japanese manga
 * [Hayai OCR v2.7 Supernova](https://huggingface.co/JustANormalTinkerer/hayai-ocr-v2.7-supernova): select `hayai_ocr_v2_7_supernova` for Japanese, Chinese, Korean, and English text crops.
 * Support using OCR from [Starriver Cloud (Tuanzi Manga OCR)](https://cloud.stariver.org.cn/). Username and password need to be filled in, and automatic login will be performed each time the program is launched.
   * The current implementation uses OCR on each textblock individually, resulting in slower speed and no significant improvement in accuracy. It is not recommended. If needed, please use the Tuanzi Detector instead.
   * When using the Tuanzi Detector for text detection, it is recommended to set OCR to none_ocr to directly read the text, saving time and reducing the number of requests.
   * Detailed Tuanzi OCR instructions are currently available in [Chinese](doc/团子OCR说明.md).
* Added as an "optional" PaddleOCR module. In Debug mode you will see a message stating that it is not there. You can simply install it by following the instructions described there. If you don’t want to install the package yourself, just uncomment (remove the `#`) the lines with paddlepaddle(gpu) and paddleocr. Bet everything at your own peril andrisk. For me (bropines) and two testers, everything was installed fine, you may have an error. Write about it in issue and tag me.
* Added [OneOCR](https://github.com/b1tg/win11-oneocr). Local WINDOWS model taken from SnippingTOOL or Win.PHOTOS applications. To use it, you need to place the model and DLL files in the 'data/models/one-ocr' folder. Before running, it is better to throw the files at once. Read how to find and get DLL and model files here: https://github.com/dmMaze/BallonsTranslator/discussions/859#discussioncomment-12876757 . Thanks AuroraWright for the project [OneOCR](https://github.com/AuroraWright/oneocr)
 * OCR setting: Font recognition. Download the [Font Recognition Model (YuzuMarker.FontDetection)](https://github.com/JeffersonQin/YuzuMarker.FontDetection) and place it in the data\models\YuzuMarker.FontDetection directory.
  The three required files are: `data\models\YuzuMarker.FontDetection\font_dataset`, `data\models\YuzuMarker.FontDetection\name=4x-epoch=18-step=368676.ckpt`, and `data\font_demo_cache.bin`
  Font names with a recognition confidence rate greater than 60% will be saved in the `_detected_font_name` field of the JSON file. Currently, no visual display is provided. When exporting LabelPlus txt using the script [scripts/BTjson_to_LPtxt.pyw], you can optionally include font and font size information for importing into other software (such as Photoshop/InDesign) for text embedding.

## Inpainting
  * AOT is from [manga-image-translator](https://github.com/zyddnys/manga-image-translator).
  * All lama* are finetuned using [LaMa](https://github.com/advimman/lama)
  * PatchMatch is an algorithm from [PyPatchMatch](https://github.com/vacancy/PyPatchMatch), this program uses a [modified version](https://github.com/dmMaze/PyPatchMatchInpaint) by me.

## Translators
* See [How to add a new translator](doc/how_to_add_new_translator.md) for the translator module extension guide.

## FAQ & Misc
* If your computer has an Nvidia GPU or Apple silicon, the program will enable hardware acceleration.
* Accelarate performance if you have a [NVIDIA's CUDA](https://pytorch.org/docs/stable/notes/cuda.html) or [AMD's ROCm](https://pytorch.org/docs/stable/notes/hip.html) device as most modules uses [PyTorch](https://pytorch.org/get-started/locally/).
* Fonts are from your system's fonts.
* Thanks to [bropines](https://github.com/bropines) for the Russian localization.
* The initial German UI catalog for this fork was generated locally with [TranslateGemma](https://ai.google.dev/gemma/docs/translation) and validated for Qt placeholders and catalog completeness.
* Added Export to photoshop JSX script by [bropines](https://github.com/bropines). </br> To read the instructions, improve the code and just poke around to see how it works, you can go to `scripts/export to photoshop` -> `install_manual.md`.
* The project-local Python and virtual-environment bootstrap uses [uv](https://github.com/astral-sh/uv), distributed under the Apache-2.0 or MIT license.
* Additional fork attribution and license notes are collected in [CREDITS.md](CREDITS.md).
