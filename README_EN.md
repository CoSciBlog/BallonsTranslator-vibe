<p align="center">
  <img
    width="256"
    alt="Spinning fox animation"
    src="https://github.com/user-attachments/assets/fe44e9a6-c7da-4bc5-8421-87fd6c38a0ba"
  />
</p>

<h1 align="center">BallonsTranslator</h1>

<p align="center">A desktop editor for translating comics, manga, and webtoons with text detection, OCR, inpainting, and translation.</p>

<p align="center">
  English | <a href="/doc/README_RU.md">Русский</a> | <a href="/doc/README_JA.md">日本語</a> | <a href="/doc/README_ES.md">Español</a> | <a href="/doc/README_FR.md">Français</a> | <a href="/doc/README_PT-BR.md">pt-BR</a> | <a href="/doc/README_KO.md">한국어</a> | <a href="/doc/README_ID.md">Indonesia</a> | <a href="/doc/README_VI.md">Tiếng Việt</a>
</p>

<p align="center">
  <a href="https://t.me/BallonTranslatorforum"><img src="https://img.shields.io/badge/Telegram-Discussion%20Group-26A5E4?style=flat-square&logo=telegram&logoColor=white" style="vertical-align: middle;" alt="Telegram Group"/></a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <span style="vertical-align: middle;"><b>QQ Group:</b> <code>719881337</code></span>
</p>

[Installation](#installation) · [Usage](#usage) · [Modules](#automation-modules) · [Changelog](doc/CHANGELOG_EN.md)

# Features

> [!IMPORTANT]
> If you publish a machine translation that has not been reviewed by an experienced translator, label it clearly as machine-translated.

* Automated translation
  - Run detection, OCR, text removal, and translation together or choose individual stages. Automatic typesetting estimates the original formatting and fits translated text to speech balloons.
  
* Image editing
  - Right-click page thumbnails for page actions. Under **Settings → General → Application**, choose the thumbnail size (32–128 px) or switch to a compact filename list.
  - Right-click a page and choose **Reset page data** to immediately clear its text boxes, OCR, translations, masks, inpainting, drawings, and generated results. **Ctrl+Z** restores the latest reset before you leave the current page view, including unsaved edits from the open page. The source image is preserved, and `.page_reset_backup_*` in the project retains a recovery snapshot.
  - Edit masks with the brush and rectangle tools on comic pages and tall webtoons.
  - Right-click selected text boxes and choose **OCR, translate and inpaint** or **inpaint**. With **Use Existing Mask**, the app extracts a text mask for any selected box that has no saved mask pixels.
  
* Text editing
  - Supports WYSIWYG rich-text editing and [text style presets](https://github.com/dmMaze/BallonsTranslator/pull/311), including a theme-aware preset context menu in both light and dark modes. Use **Text Transform → Text Case** to select **Normal**, **Uppercase**, or **Lowercase** directly. This changes the displayed capitalization without replacing the stored source or translation.
  - Use **Ink Brush** for directional dry-brush effects. Drag the letter and line spacing labels for a live preview.
  - Merge compatible neighbors with **Merge Selected Text Boxes** (`Ctrl+Alt+M`). **Settings → Post-merge** controls direction, gap, and overlap. Source text and translations retain page order, and one Undo restores the selection.
  - Use **Separate overlapping text boxes** to reposition selected boxes with an 8 px gap when space permits. Undo restores their positions.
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

* Local LLMs and memory
  - Open **Settings → Modules → Ollama** to list installed models, see their disk size and reasoning support, download a model by name, or delete a selected tag. To create an MTP variant, select a base marked **MTP**, enter a new model name and choose the number of draft tokens per step. The new tag reuses the base model’s embedded multi-token prediction weights.
  - Enable **Settings → Pipeline → Unload local models before LLM requests** to free RAM and VRAM between stages. BallonsTranslator reloads its models when needed.
  - For Ollama profiles, **Ollama Context Length** sets the context window (`0` uses the server default). **Detect** reads the selected model’s available thinking controls. For imported Inkling GGUFs, run **Detect** to recognize reasoning and correct stop sequences that can cut off the reply. **Auto** uses the model default when Ollama exposes no effort levels. The profile also shows a memory estimate when the model tag identifies its parameter count.

* Modules and page workflow
  - Choose the detector, OCR, inpainter, translator, and glossary under **Settings → Modules**. The gear beside each footer selector opens its settings. CTD supports GPU detection resolutions from 896 to 2496 px and fixed 1024 px input on CPU. LaMa Large offers mask closing, pinhole filling, dilation, and crop-context controls.
  - Press **F5** to choose modules and a page range. **Quick Run** (`Ctrl+F5`) reuses those choices. **Continue** processes unfinished pages. A new project starts with all pages selected. On translation errors, choose retry once, skip, or abort.
  - If Windows locks the project JSON during a pipeline save, the app retries up to three times at two-second intervals. If saving still fails, the run stops and you can use **Ctrl+S** after the file becomes writable.
  - **Upscale 2× first** permanently replaces eligible source images before the selected modules run. It starts without confirmation and skips images already upscaled. For a standalone project-wide pass, use **Tools → Upscale Entire Project 2x**.
  - **Ignore page** skips that page during detection, OCR, translation, and inpainting. Export includes its original image in the selected output format. Manual and batch pre-upscaling can still include ignored pages.

* Re-run inpainting
  - Use **Tools → Re-run Inpainting Current Page** (`Ctrl+Shift+I`) or **Re-run Inpainting All Pages**. The selected pipeline inpainter processes the complete saved mask, including brush strokes outside text boxes. Whole-page mode starts from the existing inpainted background, or from the original on the first pass. OCR and translations are preserved.
  - Under **Run (F5) → Inpainting**, **Re-inpainting mask expansion** follows the R tool’s **Dilate** radius by default. Choose 0–100 px to override it for the current pass. For a local rebuild from the original, turn off **Re-inpaint the whole page like the R tool**. Local rebuilds save the expanded mask. **Optimize masks during re-inpainting** optionally detects remaining text, repairs it, and adds it to the saved mask. The same settings apply to selected pages and batches. Manual re-inpainting saves the project automatically when it finishes.

* LLM translation and benchmarks
  - Profiles can translate a page’s text boxes together, include adjacent pages as context, and run a second review pass. If the review hits its output limit, it retries with only the current page and draft when that removes context. If that minimal review hits the limit, the pipeline uses the complete first translation and continues.
  - To refine machine drafts, enable a Google first pass in the profile or choose **Two-Step (Google/DeepL + Ollama)**. Refinement starts after all selected pages have saved drafts.
  - Duplicate or import/export profiles individually or as a collection. Exports omit API keys by default. For Ollama, **Download** fetches missing text or vision models. **Settings → Application** also supports full configuration backups and restores.
  - **Tools → Translation Benchmark** (`Ctrl+Shift+K`) compares profiles on the same pages. Detection, OCR, and inpainting can each run once per page. Compare the results in the preview or reopen them via **Benchmark Results**. Each run saves timings and per-profile JSON in a project-local `translation-benchmark-*` folder. The open project’s text and translations stay intact.

* Batch processing and history
  - Open **Tools → Batch Processing** (`Ctrl+Shift+B`) and select the parent folder of your projects. Choose stages, OCR fallback, LLM profile, glossary, and optional 2× upscaling. You can run upscaling alone, finish one project at a time, or prepare all projects before translation.
  - Enable **Re-run inpainting after the pipeline** to refresh the results after the selected stages. Project order applies it at the end of each project. Staged order applies it after the other stages across all projects. The same option in **Run (F5)** applies to the pages processed by Run, Continue, and Quick Run.
  - **Skip completed batch steps and pages** resumes a matching run using each project’s `.ballontranslator_batch_resume.json`. Disable it to repeat completed work. The progress window reports project and stage progress with an ETA.
  - **Tools → Pipeline History** (`Ctrl+Shift+H`) shows the stages, modules, profile, duration, and status of each run. History is saved in the corresponding project’s `pipeline_history.json`.

* Project glossaries
  - Open **Tools → Glossary Manager** (`Ctrl+Shift+G`) to review suggestions, protect terms, edit aliases, fill missing translations, and import or export entries. Configure automatic extraction and LLM matching under **Settings → Modules → Glossary**.
  - Confirmed terms in the project’s `glossary.json` take priority. Share terminology across chapters with a writable series glossary or attach read-only references. See the [glossary guide](docs/GLOSSARY.md) for formats, matching, and migration.

* <details>
  <summary><i>Context-aware LLM translation & Glossary</i></summary>

  **Translation history**

  - Set **LLM Context** to **+history** to show `LLMTranslator` examples from earlier completed pages. This can keep names, terminology, and tone more consistent. Continue and selected-range runs can also use eligible earlier pages.
  - **Token budget** defaults to 10,000 tokens. A larger budget retains more earlier pages and increases input size. Older pages drop out first when the budget is reached.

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
Run the installer from the parent directory where you want to keep the app.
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

Run the installer from the parent directory where you want to keep the app.
```bash
curl -fLO https://raw.githubusercontent.com/CoSciBlog/BallonsTranslator-vibe/1.5-vibe/scripts/install.sh && chmod +x install.sh && ./install.sh
```

If `curl` is not available, download the script with `wget -O ...` instead. The app launches automatically after installation; later, use `cd BallonsTranslator-vibe && ./launch.sh` to start it again.

The app checks core dependencies at startup. When you select a module that needs extra libraries, the app will prompt you to install the missing optional dependencies (you can also enable automatic installation in Settings).


# Usage

Start the app from a terminal to see timestamped logs if a module fails.
<img src="https://github.com/user-attachments/assets/ee92fbdc-718c-4e04-a876-0eff3ee2a989" alt="Launching BallonsTranslator from a terminal">

1. Choose a translator and the source and target languages in Settings.
2. Open the folder containing your comic pages.
3. Press **F5**, review the page range and modules, and click **Run**.

Under **Settings → Typesetting**, choose which font attributes to estimate from the source and which to take from **Global Font Format**.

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
python -m ballontranslator --headless --exec_dirs "chapter-01,chapter-02"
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

   * See the [Tuanzi OCR instructions (Chinese)](doc/团子OCR说明.md).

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
