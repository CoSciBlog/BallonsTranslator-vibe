# Credits and license notes

BallonsTranslator-vibe is based on [BallonsTranslator](https://github.com/dmMaze/BallonsTranslator), created and maintained by dmMaze and its contributors. This fork remains licensed under the GNU General Public License v3.0 or later; see [LICENSE](LICENSE).

The application builds on open-source projects and model providers credited in the main README files and in the dependency metadata. In particular:

- Comic translation components originate from [manga-image-translator](https://github.com/zyddnys/manga-image-translator) and the upstream projects linked from the README.
- Local model serving and model management use [Ollama’s public HTTP API](https://github.com/ollama/ollama). Named MTP variants reuse the installed model’s weights through Ollama’s [draft token parameter](https://docs.ollama.com/modelfile). The Inkling reasoning and stop-sequence handling was verified with the [AtomicChat GGUF](https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF) derived from [Thinking Machines Lab’s Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini).
- Project-local Python environments are bootstrapped with [uv](https://github.com/astral-sh/uv), which is available under the Apache-2.0 and MIT licenses.

Copyright and license notices shipped with third-party dependencies remain the responsibility of their respective authors. New fork code must not remove or replace those notices.

The primary project documentation is maintained in English. Community-maintained translated guides retain their original language and attribution where provided.

Recovery from translation review output limits and temporary Windows file locks during pipeline saves, and scheduling a final re-inpainting pass after the enabled pipeline stages, are original work in this fork.

The selected text-box inpainting fallback is original work in this fork and reuses the bundled rectangle tool’s mask extraction.

The undoable page-data reset, transactional project/output backup, background IO integration, restored sidebar thumbnails, and saved thumbnail visibility and size controls are original code in this fork and add no third-party code or dependencies. Thumbnail decoding uses the existing Qt image reader.

Selected text-box grouping reuses the region merger and its geometry/label rules from the GPL-licensed 1.4-vibe branch, retaining the existing X-AnyLabeling port attribution in `utils/merger.py`. The grouped undo integration and safeguards across directional passes add no third-party code or dependency.

The batch pre-upscaling page-list synchronization fix, editable parent-folder input, inclusion of ignored pages during upscaling, error-only upscaling completion messages, and English/German text-format tooltips are original maintenance work in this fork and add no third-party code or dependencies.

The Run pipeline's optional upscaling step reuses the existing OpenCV upscaler. The pipeline integration, existing-file checks, and replacement warning in the checkbox tooltip are original work in this fork.

The WebP image defaults and lossless WebP masks use the existing OpenCV image encoder.

Project image format migration reuses the existing Pillow and OpenCV image codecs. Temporary rollback backups use Python's standard filesystem utilities.

Result export for ignored pages reuses the existing image encoder and background save worker.

Re-inpainting mask normalization, elliptical expansion, and residual-text repair are adapted from this fork's GPL-licensed 1.4-vibe implementation. The rectangle tool and whole-page re-inpainting share OpenCV mask expansion and use the existing inpainter modules. The fork handles manual re-inpainting completion through the existing project save and error-reporting code.

The optional main-window placement persistence, responsive Typesetting and Post-merge settings layouts, non-clipping speech-bubble-aware auto layout, translation line-break normalization, bounded local text-box merge integration, undoable selected-region merge, joint overlap separation, complete saved-mask re-inpainting, workflow controls and shortcuts, direct footer-to-settings navigation, extended detector/OCR/inpaint controls and parameter guidance, project-wide text-style application, non-destructive Normal/Uppercase/Lowercase text-case selector, Ollama reasoning-capability presentation and empty-content recovery, theme-aware text-style popup integration, glossary translation recovery, and staged project-wide Google/DeepL-to-LLM orchestration are maintained as original code in this fork. The Ollama and two-step integrations use the providers' existing HTTP interfaces and introduce no bundled third-party code or new dependency.

The isolated LLM translation benchmark, its once-per-page shared detection/OCR/inpainting snapshot, independently selectable stages, compact progress presentation, transient dialog and model-selectable left-sidebar editor previews, and its atomic manifest plus per-profile result files are original code in this fork. The accompanying benchmark-results icons are original vector assets in this fork. They reuse the existing Qt text engine, module registries, and project serialization facilities and add no third-party code, dependency, model, or service.

The fork-specific release feed, update links, cached-release validation, and LLM-profile recovery backups are original maintenance code in this fork. GitHub release metadata and source archives are retrieved only from the public `CoSciBlog/BallonsTranslator-vibe` repository; no new dependency or third-party asset is included.

The local-time terminal log prefix is original maintenance code in this fork and uses only Python's standard logging and datetime facilities; it adds no third-party code or dependency.

The LLM-profile JSON transfer, complete settings backup/import workflow, credential-preserving validation, and background Ollama model download controls are original code in this fork. Ollama downloads use its existing public HTTP API; no model, Ollama source code, service, third-party asset, or additional dependency is bundled.

The upstream `v1.5.20` and `v1.5.21` changes remain credited to dmMaze and their original contributors: lanseningfeng (`ysg_ctd` and Ink Brush), Kaomsos (configurable Qt font backends), SangGuKim (vertical text and tate-chu-yoko corrections), bropines (CTBD mask and tall-page fixes), FIM43-Redeye (CTD mask-refinement optimization), Mosoa0 (sidebar drop synchronization, transform controls, and live spacing previews), and Rerica0302 (Korean localization). These GPL-compatible upstream changes add no new bundled dependency; their model and project references remain documented in the README and source metadata.

The upstream `v1.5.22` and `v1.5.23` changes remain credited to dmMaze and their original contributors, including Rerica0302 (Korean localization) and Minicom365 (ezTrans fixes). The optional [Koharu Layout HighRes](https://huggingface.co/mayocream/koharu-layout-highres) and [Hayai OCR v2.7 Supernova](https://huggingface.co/JustANormalTinkerer/hayai-ocr-v2.7-supernova) models are not bundled; their sources and setup remain linked from the README and module metadata. The merged code and vector controls retain the repository's GPL licensing.
