"""Streamlit app: blind owner check of the agent's draft gold labels (H39, CA gold).

Run: ``py -3.14 -m streamlit run scripts/review_claude_labels_app.py`` for the global block,
or ``py -3.14 -m streamlit run scripts/review_claude_labels_app.py -- --block ca`` for the
California pool (drafts ``annotations_CL.csv``, answers ``claude_label_check_ca_SC.csv``).

For each work the owner first clicks the key answer (plastic relevance and tier) without seeing
the draft. The draft is then shown, and the owner clicks "Rest is right" or writes what to
change. Every click saves to ``curation/annotations/claude_label_check_SC.csv`` at once. Any
answer can be changed later ("Back to last work", or "Go to any work"); the first blind answer
is kept for the agreement count. Titles and abstracts come from the local works parquet
and OpenAlex pages and are never saved.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas import gold_label_review as gl  # noqa: E402
from atlas import label_check as lc  # noqa: E402
from atlas import review_highlight as hl  # noqa: E402
from atlas.query import load_query_config  # noqa: E402


def _options() -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    base = ROOT / "curation" / "annotations"
    parser.add_argument("--block", choices=("global", "ca"), default="global")
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--checks", type=Path)
    parser.add_argument("--works", type=Path)
    parser.add_argument(
        "--pages", type=Path, default=ROOT / "data" / "raw" / "openalex_global" / "pages"
    )
    args, _ = parser.parse_known_args()
    ca = args.block == "ca"
    args.labels = args.labels or base / (
        "annotations_CL.csv" if ca else "annotations_global_CL.csv"
    )
    args.checks = args.checks or base / (
        "claude_label_check_ca_SC.csv" if ca else "claude_label_check_SC.csv"
    )
    args.works = args.works or ROOT / "data" / "processed" / (
        "normalized/works.parquet" if ca else "global/works.parquet"
    )
    return args


OPTIONS = _options()
LABELS = OPTIONS.labels
CHECKS = OPTIONS.checks
WORKS = OPTIONS.works
PAGES = OPTIONS.pages
CA = OPTIONS.block == "ca"
VIEWS = ("To check", "Disagreements", "All")
SHOWN_FIELDS = (
    "plastic_related",
    "plastic_tier",
    "plastics_centrality",
    "ca_sampled",
    "study_type",
    "domain_tags",
    "analytic_lens",
    "lens_evidence",
    "evidence_snippet",
)


@st.cache_resource(show_spinner=False)
def _labels() -> list[dict[str, str]]:
    return lc.read_rows(LABELS)


@st.cache_resource(show_spinner=False)
def _works() -> dict[str, dict[str, Any]]:
    ids = [row["work_id"] for row in _labels()]
    if CA:
        # California pool: the normalized parquet, with the leak-check and raw fallbacks.
        return gl.load_works(WORKS, ids)
    works = gl.load_works(WORKS, ids, fallbacks=(), authorships=None)
    abstracts = gl.load_global_abstracts(PAGES, set(ids))
    for work_id in ids:
        works.setdefault(work_id, {"work_id": work_id})["abstract"] = abstracts.get(work_id, "")
    return works


@st.cache_resource(show_spinner=False)
def _rules() -> list[hl.Rule]:
    return hl.build_rules([load_query_config(ROOT / "config" / "queries.yml")])


def _answer(work_id: str, key: str, claude: str) -> None:
    lc.save_check(CHECKS, work_id, owner_key=key, claude=claude)
    st.session_state.last = work_id


def _change(work_id: str) -> None:
    """A changed answer after the draft was shown: a wrong click or a change of mind."""
    key = st.session_state.get(f"ans_{work_id}")
    if key:
        lc.save_check(CHECKS, work_id, owner_key=key, change=True)
        st.session_state.last = work_id


def _rest(work_id: str, ok: bool) -> None:
    note = st.session_state.get(f"note_{work_id}", "")
    if not ok and not note.strip():
        st.session_state["need_note"] = work_id
        return
    lc.save_check(CHECKS, work_id, rest_ok="yes" if ok else "no", fix_note=note)
    st.session_state.pop("need_note", None)
    st.session_state.last = work_id
    if st.session_state.get("open") == work_id:
        st.session_state.open = None
    elif st.session_state.view != "To check":
        st.session_state.pos += 1


def _go(step: int) -> None:
    st.session_state.pos = max(0, st.session_state.pos + step)


def _open(work_id: str | None) -> None:
    st.session_state.open = work_id
    st.session_state.goto = None


def _goto() -> None:
    st.session_state.open = st.session_state.get("goto") or None


def _status(check: dict[str, str] | None) -> str:
    if lc.is_done(check):
        return "checked"
    return "answered" if check and check.get("owner_key") else "new"


def main() -> None:
    st.set_page_config(page_title="Check Claude's labels", layout="wide")
    st.session_state.setdefault("pos", 0)
    st.session_state.setdefault("open", None)
    st.session_state.setdefault("last", None)
    labels = _labels()
    if not labels:
        st.error(f"No draft labels at {LABELS}.")
        return
    checks = lc.load_checks(CHECKS)
    works = _works()
    by_id = {row["work_id"]: row for row in labels}

    with st.sidebar:
        st.markdown("### Check Claude's labels" + (" · California" if CA else " · global"))
        stats = lc.agreement(labels, checks)
        marked = [row for row in labels if row.get("needs_check", "yes") != "no"]
        done = sum(lc.is_done(checks.get(row["work_id"])) for row in marked)
        st.progress(done / max(len(marked), 1), text=f"Checked {done} of {len(marked)}")
        st.caption(
            f"{len(marked)} of {len(labels)} labels need your check: every low- and "
            "medium-confidence label and a random 10% of the high ones, least confident first. "
            "You can stop at any point."
        )
        if stats["answered"]:
            st.caption(
                f"Key answer matches: {stats['key_match']} of {stats['answered']} "
                f"(blind first answers: {stats['blind_match']}; changed after seeing Claude's: "
                f"{stats['changed']}). 'Rest is right': {stats['rest_ok']}."
            )
        view = st.selectbox("Show", VIEWS, key="view")
        st.selectbox(
            "Go to any work (to change an answer)",
            [None, *by_id],
            format_func=lambda wid: (
                "Choose a work" if wid is None else f"{wid} · {_status(checks.get(wid))}"
            ),
            key="goto",
            on_change=_goto,
        )
        with st.expander("Highlight legend"):
            st.html(hl.legend_html())

    if st.session_state.get("view_seen") != view:
        st.session_state.pos = 0
        st.session_state.view_seen = view

    nav = st.columns([1, 1, 2, 1])
    opened = st.session_state.open if st.session_state.open in by_id else None
    if opened:
        row = by_id[opened]
        nav[0].button("Continue checking ▶", on_click=_open, args=(None,))
        nav[2].caption(f"Opened {opened} · {_status(checks.get(opened))}")
    else:
        items = lc.queue(labels, checks, view)
        if not items:
            st.success('Nothing left here. Tell the agent: "label check done".')
            nav[0].button(
                "◀ Back to last work",
                on_click=_open,
                args=(st.session_state.last,),
                disabled=not st.session_state.last,
            )
            return
        st.session_state.pos = min(st.session_state.pos, len(items) - 1)
        row = items[st.session_state.pos]
        nav[0].button("◀ Previous", on_click=_go, args=(-1,), disabled=st.session_state.pos == 0)
        nav[2].caption(f"{st.session_state.pos + 1} of {len(items)} · {row['work_id']}")
        nav[3].button(
            "Next ▶", on_click=_go, args=(1,), disabled=st.session_state.pos >= len(items) - 1
        )
    nav[1].button(
        "↩ Back to last work",
        on_click=_open,
        args=(st.session_state.last,),
        disabled=not st.session_state.last or st.session_state.last == row["work_id"],
    )
    work_id = row["work_id"]
    check = checks.get(work_id, {})
    meta = works.get(work_id, {})

    blocks = hl.record_blocks(
        str(meta.get("title") or "") or None,
        str(meta.get("abstract") or "") or None,
        _rules(),
        empty="No abstract",
    )
    st.html(blocks.title)
    year = meta.get("year") or ""
    if year:
        st.caption(str(year))
    st.html(blocks.summary)
    st.html(blocks.abstract)
    st.divider()

    if not check.get("owner_key"):
        st.markdown("**Your answer first: is plastic the primary subject, and which tier?**")
        cols = st.columns(len(lc.KEY_OPTIONS))
        for col, key in zip(cols, lc.KEY_OPTIONS, strict=True):
            col.button(
                lc.KEY_LABELS[key],
                key=f"k_{work_id}_{key}",
                width="stretch",
                on_click=_answer,
                args=(work_id, key, lc.claude_key(row)),
            )
        return

    mine, theirs = check["owner_key"], lc.claude_key(row)
    if mine == theirs:
        st.success(f"You: {lc.KEY_LABELS[mine]}. Claude: {lc.KEY_LABELS[theirs]}. Match.")
    else:
        st.warning(
            f"You: {lc.KEY_LABELS[mine]}. Claude: {lc.KEY_LABELS.get(theirs, theirs)}. "
            "They differ; your answer stands. Note anything else below."
        )
    st.session_state.setdefault(f"ans_{work_id}", mine)
    st.segmented_control(
        "Your answer (click another to change it)",
        lc.KEY_OPTIONS,
        format_func=lambda key: lc.KEY_LABELS[key],
        key=f"ans_{work_id}",
        required=True,
        on_change=_change,
        args=(work_id,),
    )
    if check.get("changed_after_reveal") == "yes":
        st.caption(
            f"Changed after seeing Claude's label. Your first answer, "
            f"{lc.KEY_LABELS[check['first_key']]}, is kept for the blind agreement count."
        )
    st.markdown(f"**Claude's full label** (confidence: {row.get('confidence') or '?'})")
    st.table({field: [row.get(field, "")] for field in SHOWN_FIELDS if row.get(field)})
    if row.get("note"):
        st.caption(f"Claude's reason: {row['note']}")
    st.text_input(
        "What to change (needed only for 'Fix')",
        value=check.get("fix_note", ""),
        key=f"note_{work_id}",
    )
    if st.session_state.get("need_note") == work_id:
        st.warning("Write what to change first.")
    buttons = st.columns(2)
    buttons[0].button(
        "Rest is right ✓", type="primary", width="stretch", on_click=_rest, args=(work_id, True)
    )
    buttons[1].button("Save fix", width="stretch", on_click=_rest, args=(work_id, False))
    if check.get("rest_ok"):
        st.caption(
            f"Saved: {'rest is right' if check['rest_ok'] == 'yes' else 'fix noted'}. "
            "Click the other button to change it."
        )


if __name__ == "__main__":
    main()
