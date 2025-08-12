from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Tuple

from kash.config.logger import get_logger
from kash.exec import kash_action
from kash.llm_utils import Message, MessageTemplate
from kash.llm_utils.clean_headings import summary_heading
from kash.llm_utils.llm_completion import llm_template_completion
from kash.llm_utils.llms import LLM, LLMName
from kash.model import (
    ONE_OR_MORE_ARGS,
    ActionInput,
    ActionResult,
    Item,
    ItemRelations,
    Param,
    Format,
)
from kash.model.items_model import ItemType
from kash.model.paths_model import StorePath
from kash.utils.errors import InvalidInput
from kash.utils.text_handling.markdown_utils import MARKDOWN, extract_links

from kash.embeddings.embeddings import Embeddings, EmbValue, KeyVal
from kash.embeddings.text_similarity import cosine_relatedness


log = get_logger(__name__)


@dataclass(frozen=True)
class Section:
    doc_index: int
    heading_level: int
    heading_text: str
    content: str
    order_index: int


def _normalize_markdown(md: str) -> str:
    # Normalize to consistent ATX style headings so regex splitting is reliable.
    document = MARKDOWN.parse(md)
    return MARKDOWN.render(document)


def _extract_sections_from_markdown(md_text: str, *, min_level: int = 2, max_level: int = 3) -> list[tuple[int, str, str]]:
    """
    Return list of (heading_level, heading_text, section_content) for headings between min_level and max_level.
    Content runs until the next heading of level <= current level.
    Assumes ATX headings (after normalization).
    """
    import re

    text = _normalize_markdown(md_text or "")
    lines = text.splitlines()

    # Identify all headings with their line indices
    headings: list[tuple[int, int, str]] = []  # (line_index, level, text)
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            headings.append((i, level, title))

    sections: list[tuple[int, str, str]] = []
    for idx, (start_line, level, title) in enumerate(headings):
        # Skip outside desired levels
        if not (min_level <= level <= max_level):
            continue

        # Find end line: next heading with level <= current level
        end_line = len(lines)
        for j in range(idx + 1, len(headings)):
            next_line, next_level, _ = headings[j]
            if next_level <= level:
                end_line = next_line
                break

        # Content starts after heading line
        content_lines = lines[start_line + 1 : end_line]
        # Trim leading/trailing blank lines for neatness
        while content_lines and not content_lines[0].strip():
            content_lines.pop(0)
        while content_lines and not content_lines[-1].strip():
            content_lines.pop()

        content = "\n".join(content_lines).strip()
        sections.append((level, title, content))

    return sections


def _build_clusters(sections: list[Section], similarity_threshold: float) -> list[list[Section]]:
    """
    Cluster sections across different documents by heading embedding similarity.
    Greedy union based on pairwise similarity above threshold. Only cross-doc pairs are linked.
    """
    # Embed all headings
    keyvals: list[KeyVal] = []
    for i, s in enumerate(sections):
        keyvals.append(
            KeyVal(
                key=f"{i}",
                value=EmbValue(emb_text=s.heading_text.lower(), data={"index": i}),
            )
        )

    log.info("Embedding %s headings for clustering", len(keyvals))
    try:
        embeddings = Embeddings.embed(keyvals)
    except Exception as e:
        log.message(
            "Embedding failed (%s). Falling back to fuzzy heading clustering.",
            repr(e),
        )
        return _build_clusters_fuzzy(sections, fallback_threshold=0.72)

    # Prepare union-find
    parent = list(range(len(sections)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # Compute pairwise similarities across different docs
    # Small N (typical headings), O(N^2) is fine.
    # Access embeddings by index key
    vectors = [embeddings[str(i)][1] for i in range(len(sections))]
    for i in range(len(sections)):
        for j in range(i + 1, len(sections)):
            if sections[i].doc_index == sections[j].doc_index:
                continue
            sim = cosine_relatedness(vectors[i], vectors[j])
            if sim >= similarity_threshold:
                union(i, j)

    # Build clusters
    clusters_map: dict[int, list[int]] = {}
    for i in range(len(sections)):
        r = find(i)
        clusters_map.setdefault(r, []).append(i)

    clusters: list[list[Section]] = [[sections[i] for i in idxs] for idxs in clusters_map.values()]

    # Sort each cluster by (doc_index, order_index) to keep stable ordering
    for cluster in clusters:
        cluster.sort(key=lambda s: (s.doc_index, s.order_index))

    # Sort clusters by earliest occurrence across docs
    clusters.sort(key=lambda c: (c[0].doc_index, c[0].order_index))
    log.message("Formed %d clusters (threshold=%.2f)", len(clusters), similarity_threshold)
    return clusters


def _build_clusters_fuzzy(sections: list[Section], fallback_threshold: float = 0.72) -> list[list[Section]]:
    """Cluster sections using difflib ratio on lowercased headings, cross-doc only."""
    import difflib

    parent = list(range(len(sections)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    heads = [s.heading_text.lower() for s in sections]
    for i in range(len(sections)):
        for j in range(i + 1, len(sections)):
            if sections[i].doc_index == sections[j].doc_index:
                continue
            score = difflib.SequenceMatcher(None, heads[i], heads[j]).ratio()
            if score >= fallback_threshold:
                union(i, j)

    clusters_map: dict[int, list[int]] = {}
    for i in range(len(sections)):
        r = find(i)
        clusters_map.setdefault(r, []).append(i)

    clusters: list[list[Section]] = [[sections[i] for i in idxs] for idxs in clusters_map.values()]
    for cluster in clusters:
        cluster.sort(key=lambda s: (s.doc_index, s.order_index))
    clusters.sort(key=lambda c: (c[0].doc_index, c[0].order_index))
    log.message("Formed %d clusters (fuzzy threshold=%.2f)", len(clusters), fallback_threshold)
    return clusters


def _merge_cluster_with_llm(cluster: list[Section], model: LLMName) -> tuple[str, str]:
    """
    Return (merged_heading, merged_body_markdown) for the cluster.
    If only one section, returns original heading and content.
    """
    if len(cluster) == 1:
        s = cluster[0]
        return s.heading_text, (s.content or "")

    # Summarize headings into a single combined heading
    merged_heading = summary_heading([s.heading_text for s in cluster]).strip() or cluster[0].heading_text

    # Build structured input for LLM
    parts: list[str] = []
    for idx, s in enumerate(cluster, start=1):
        body = s.content.strip() if s.content else ""
        # Prefix with doc/section info to encourage coverage
        parts.append(f"Section {idx} — {s.heading_text}:\n\n{body}")

    input_text = "\n\n\n".join(parts)

    system = Message(
        """
        You are a careful, precise editor. You combine overlapping sections into a single, cohesive section.
        You keep all unique, non-duplicated facts and details, remove repetition, and maintain clarity and accuracy.
        Do not invent details. Preserve numbers and names. Output is Markdown with paragraphs only (no bullets unless present in original).
        """
    )
    template = MessageTemplate(
        """
        Combine the following related sections into a single, unified section:

        {body}

        Requirements:
        - Keep unique information from each section
        - Merge very similar statements into one concise phrasing
        - Use neutral tone and clear prose
        - Output only the combined Markdown section body, without any heading and without extra commentary
        """
    )

    try:
        result = llm_template_completion(
            model, system_message=system, input=input_text, body_template=template
        )
        merged_body = result.content.strip()
    except Exception as e:
        log.message("LLM merge failed (%s). Falling back to concatenation.", repr(e))
        # Fallback: concatenate unique paragraphs preserving order
        seen: set[str] = set()
        para_list: list[str] = []
        for s in cluster:
            if not s.content:
                continue
            for para in [p.strip() for p in s.content.split("\n\n") if p.strip()]:
                norm = para.lower()
                if norm not in seen:
                    seen.add(norm)
                    para_list.append(para)
        merged_body = "\n\n".join(para_list)
    return merged_heading, merged_body


def _combine_sections_to_markdown(clusters: list[list[Section]], model: LLMName) -> str:
    output_parts: list[str] = []
    return "\n\n\n".join(output_parts).strip() + "\n"


@kash_action(
    cacheable=False,  # Disable preassembly to avoid derived_copy on unsaved inputs
    expected_args=ONE_OR_MORE_ARGS,
    params=(
        Param("model", "LLM to use for merging similar sections", type=LLMName, default_value=LLM.default_standard),
        Param("similarity_threshold", "Cosine relatedness threshold for heading similarity (0-1)", type=float, default_value=0.86),
        Param("min_level", "Minimum heading level to consider (e.g. 2 for h2)", type=int, default_value=2),
        Param("max_level", "Maximum heading level to consider (e.g. 3 for h3)", type=int, default_value=3),
    ),
    mcp_tool=True,
)
def combine_by_headings(
    input: ActionInput,
    model: LLMName = LLM.default_standard,
    similarity_threshold: float = 0.86,
    min_level: int = 2,
    max_level: int = 3,
) -> ActionResult:
    """
    Combine multiple research reports by:
    - Extracting headings and their sections
    - Embedding headings and grouping similar headings across documents
    - Merging grouped sections with an LLM to keep unique information and consolidate duplicates

    Produces a single Markdown document with merged sections under combined headings.
    """
    items = input.items
    if not items or len(items) < 2:
        raise InvalidInput("Provide two or more text items to combine")

    log.message(
        "combine_by_headings: starting with %d items (levels h%d-h%d, threshold=%.2f, model=%s)",
        len(items),
        min_level,
        max_level,
        similarity_threshold,
        model,
    )

    # Validate bodies
    for it in items:
        if not it.body:
            raise InvalidInput(f"Item has no body: {it}")

    # Extract sections from each item
    all_sections: list[Section] = []
    for doc_index, it in enumerate(items):
        sections = _extract_sections_from_markdown(
            it.body or "", min_level=min_level, max_level=max_level
        )
        log.message(
            "Doc %d: %d sections extracted (title=%r, path=%r)",
            doc_index,
            len(sections),
            it.title,
            it.store_path,
        )
        for order_index, (level, title, content) in enumerate(sections):
            all_sections.append(
                Section(
                    doc_index=doc_index,
                    heading_level=level,
                    heading_text=title,
                    content=content,
                    order_index=order_index,
                )
            )

    log.message("Total sections extracted across docs: %d", len(all_sections))

    if not all_sections:
        # Fall back: just concatenate docs if no headings
        combined = "\n\n".join((it.body or "").strip() for it in items if it.body)
        log.message("No sections found; falling back to concatenation (%d chars)", len(combined))
        result_item = items[0].new_copy_with(
            type=ItemType.doc,
            format=Format.markdown,
            body=combined,
            title=(items[0].title or "Combined") + " (merged)",
        )
        return ActionResult([result_item])

    # Cluster by similar headings across docs
    clusters = _build_clusters(all_sections, similarity_threshold)

    # Build combined markdown and capture cluster outputs for UI
    combined_parts: list[str] = []
    cluster_outputs: list[dict] = []
    for c_idx, cluster in enumerate(clusters, start=1):
        log.message(
            "Merging cluster %d with %d sections: %s",
            c_idx,
            len(cluster),
            ", ".join(repr(s.heading_text) for s in cluster[:4]) + (" …" if len(cluster) > 4 else ""),
        )
        merged_heading, merged_body = _merge_cluster_with_llm(cluster, model)
        combined_parts.append(f"## {merged_heading}\n\n{merged_body}" if merged_body else f"## {merged_heading}")
        cluster_outputs.append(
            {
                "combined_heading": merged_heading,
                "members": [
                    {"report_index": s.doc_index, "heading": s.heading_text, "level": s.heading_level}
                    for s in cluster
                ],
            }
        )
    combined_md = "\n\n\n".join(combined_parts).strip() + "\n"
    log.message("Combined markdown length: %d chars", len(combined_md))

    # Title: summarize top-level headings from doc 0 to give a sensible name
    first_doc_headings = [s.heading_text for s in all_sections if s.doc_index == 0]
    combined_title = (
        summary_heading(first_doc_headings[:8]).strip() if first_doc_headings else (items[0].title or "Combined")
    )
    log.message("Final combined title: %r", combined_title)

    # Build output item with UI metadata for sidebar
    relations = ItemRelations(derived_from=[StorePath(it.store_path) for it in items if it.store_path])
    result_item = items[0].new_copy_with(
        type=ItemType.doc,
        format=Format.markdown,
        body=combined_md,
        title=f"{combined_title} (merged)",
    )
    result_item.relations = relations
    # Per-report headings
    reports_data = []
    per_report_domains: list[list[str]] = []
    for doc_index, it in enumerate(items):
        doc_sections = [s for s in all_sections if s.doc_index == doc_index]
        # Extract and normalize external link domains for "Sources"
        domains_set: dict[str, None] = {}
        try:
            urls = extract_links(it.body or "")
            for u in urls:
                from urllib.parse import urlparse

                host = urlparse(u).hostname or ""
                host = host.lower().lstrip("www.")
                # naive registrable domain extraction (fallback)
                parts = host.split(".")
                root = host
                if len(parts) >= 2:
                    root = ".".join(parts[-2:])
                domains_set[root] = None
        except Exception:
            pass
        domains_list = sorted([d for d in domains_set.keys() if d])
        per_report_domains.append(domains_list)
        reports_data.append(
            {
                "report_index": doc_index,
                "title": it.title,
                "headings": [
                    {"level": s.heading_level, "heading": s.heading_text} for s in doc_sections
                ],
                "domains": domains_list,
            }
        )
    # Aggregate domain -> reports mapping
    domain_to_reports: dict[str, list[int]] = {}
    for idx, domains in enumerate(per_report_domains):
        for d in domains:
            domain_to_reports.setdefault(d, []).append(idx)
    sources_info = {
        "domains": [
            {"domain": d, "reports": sorted(rs)} for d, rs in sorted(domain_to_reports.items())
        ],
        "per_report_domains": per_report_domains,
    }
    result_item.extra = result_item.extra or {}
    result_item.extra["combine_by_headings"] = {
        "reports": reports_data,
        "clusters": cluster_outputs,
        "sources": sources_info,
    }
    log.message("combine_by_headings: done")
    return ActionResult([result_item])


