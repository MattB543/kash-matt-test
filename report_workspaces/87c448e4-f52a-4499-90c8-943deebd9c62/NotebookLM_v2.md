# **Modular KnowledgeOps Platform — MVP Blueprint**
## **1\) Product thesis (why this wins)**
People don’t just “summarize a doc.” They *accumulate context* across links, files, citations, claims, podcasts, and conversations—then remix, verify, and share. Your wedge is a **modular base layer** that:
* captures/organizes context once (documents, citations, audio, claims),
* runs **pluggable AI flows** (open/closed, free/paid),
* makes work **socially compounding** (fork, attribute, remix),
* and builds **trust** (verification \+ explainability) into the reading experience.
NotebookLM shows appetite for this, but it’s closed, monolithic, and half-baked for power users. Your advantage: **extensibility \+ social reuse \+ trust**.
---
## **2\) Who it’s for (initial personas)**
* **Investigative/Academic researchers:** citation-heavy work, provenance sensitive.
* **Analyst/operator teams (policy, finance, security, product):** compare sources, track claims, ship reports.
* **Developers/agents builders:** publish flows/modules, monetize, BYO-API-keys.
* **Creators/curators (podcast/newsletters):** turn research into audio, posts, and shareable “knowledge maps.”
Anchor early design to these.
---
## **3\) Core jobs-to-be-done**
1. **Keep context**: import links/files/audio, keep them navigable, annotatable, and shareable.
2. **Trust the text**: verify citations, extract & reconcile claims, surface conflicts.
3. **Accelerate understanding**: progressive summaries, pop-outs, “rabbit holes,” and targeted related-source discovery.
4. **Compare & synthesize**: contrast sections across multiple docs and their citations.
5. **Remix & distribute**: fork analyses, publish read-only reports, generate audio/podcast versions.
6. **Extend & monetize**: run community modules (open/closed) with rev share and BYO keys.
---
## **4\) Non-negotiable principles**
* **Open boundaries, strong spine:** a stable base layer \+ open interfaces; modules can be OSS or closed.
* **Transparent provenance:** every claim/sentence can show sources and verification state.
* **Interruptible & controllable:** flows pause/resume, budgeted tokens, and user-governed cost knobs.
* **Social by default, private by choice:** simple public links/forks with granular permissions.
* **Portable artifacts:** work exports cleanly; no data hostage.
---
## **5\) System overview (mental model)**
**Base Layer (the “spine”)**
* **Corpus**: normalized items (docs/links/audio) \+ metadata.
* **Citations/Claims graph**: edges between texts, references, and extracted claims.
* **Annotation layer**: highlights, notes, verdicts, and module outputs.
* **Flows runtime**: runs modules as steps; supports interrupt/resume, budgets, and caching.
* **Sharing & forks**: immutable snapshots with lineage \+ attribution.
**Modules (the “muscle”)**
* Verification, claim extraction, related-sources discovery (e.g., Exa-like), text cleanup, semantic consistency, audio creation, expert-mode summaries, etc.
* **Open or closed**, free or paid, **rev share** supported, **BYO API keys** allowed.
* Optionally expose capabilities via an **MCP-like** interface so modules are composable.
**Social Layer (the “network”)**
* Public read-only reports, **forkable analyses**, **knowledge maps** you can import/merge.
* Reputation/ratings for modules and public artifacts.
---
## **6\) Content model & formats (practical decisions that impact value)**
* **Primary content**: Markdown (human-friendly) \+ **frontmatter** for metadata.
* **Annotation & graph**: a portable **sidecar** (e.g., JSON) storing highlights, claims, citation links, module outputs, and verdicts. Keeps Markdown clean and exportable.
* **Citations**: canonical fields (source URL/DOI, snapshot hash, quoted span, retrieval date).
* **Claims**: text span, polarity, scope, confidence, linked evidence, verification state (unverified, machine-verified, human-reviewed).
* **Audio**: transcripts are first-class items tied to the same graph (supports “better Google podcast workflow”).
* **Interchange**: one zipped bundle per project: `/docs`, `/media`, `/annotations`, manifest. This supports open-sourcing, forking, and “copy-left” options later.
(These aren’t implementation minutiae—they’re the *value backbone* for portability, trust, and social remix.)
---
## **7\) Usage patterns (how users actually interact with it)**
* **Drop & go**: paste a link or upload a file → auto-extract structure, references, and a **progressive/expandable summary** with pop-out sections.
* **“Check citations”**: one-click run → verdicts inline; hover to see quoted evidence and source snapshot; drill into chains (citation-of-citation).
* **“Deep analysis”**: run a multi-step flow (claims extraction → related-sources search → consistency pass).
* **“Compare”**: pick docs/sections → side-by-side deltas on claims and citations; show conflicts and missing references.
* **[Rabbit holes](https://www.rabbitholes.ai/)**: for any paragraph, “find 15 related sources” and attach them as a sub-thread.
* **Simplify**: for any paragraph, summarize in one concise sentence
* **Driving mode / podcast**: generate an audio brief; later, tap to expand sections that were surprising or unclear.
cceptance criteria.