"""
Snapshot Element Enricher & Flow Analyzer

Enriches snapshot elements with AI-classified roles/effects and builds
inter-snapshot flow graphs using OpenRouter (Gemma 4).
"""

import json
import ssl
import threading
import urllib.error
import urllib.request
import time
from typing import List, Dict, Optional, Any

ENRICH_SYSTEM_PROMPT = """You are a UI/UX analyst classifying page elements. Return ONLY valid JSON.

Classify the role of each element on this page based on the element list and interaction log below.

Roles: nav_link, form_input, form_submit, table_row_action, popup_trigger, popup_confirm, modal, search_field, filter_control, sidebar_menu, tab_control, pagination, breadcrumb, dropdown, other

For each element, determine:
- role: what the element does semantically
- effect: what happens when interacted with (page_transition, opens_form, opens_popup, submits_form, filters_data, sorts_data, opens_modal, closes_modal, triggers_validation, no_effect)
- group: which flow or feature it belongs to (e.g. "create_project", "user_management", "login", "navigation", "search")

Return a JSON object keyed by element selector:
{
  "selector_string": {
    "role": "nav_link",
    "effect": "page_transition",
    "group": "navigation"
  }
}"""

FLOW_SYSTEM_PROMPT = """You are a test analyst building flow graphs from page snapshots. Return ONLY valid JSON.

The timeline below is pre-grouped. Each group (labeled "Flow group: snapshot=...") represents the actions recorded in ONE snapshot capture. Every group is a DISTINCT user action — do NOT merge groups together, even if they share the same URL.

Rules:
- Groups with [click] on different buttons → DIFFERENT flows
- Groups on the same page but with different action text → DIFFERENT flows
- Groups with cascade actions (e.g. click Confirm → submit Confirm within the SAME snapshot) → ONE flow

For EACH flow group:
- `trigger`: the LAST action's text in that group
- `from_snapshot_id`: the surviving snapshot where this action happened. Match by:
    1. If the group's snapshot_id is a surviving snapshot → use that
    2. If the group's snapshot_id was deduped → use the nearest PREVIOUS surviving snapshot with the SAME URL
- `to_snapshot_id`: 
    * If URL of this group differs from the `from` snapshot's URL → the surviving snapshot that has this new URL
    * If URL is same → same as from_snapshot_id (popup/form stayed on same page)
- `effect`: page_transition if URL changed, otherwise opens_popup / submits_form / no_navigation

Return:
{
  "flows": [
    {
      "id": "descriptive_id_based_on_last_action",
      "name": "short description",
      "steps": [
        {
          "from_snapshot_id": "snap_xxx",
          "to_snapshot_id": "snap_yyy",
          "trigger": "exact text from the last action",
          "effect": "page_transition | opens_popup | submits_form | no_navigation"
        }
      ]
    }
  ],
  "entry_point": "first surviving snapshot (usually the login/home page)",
  "page_groups": {
    "url_pattern_or_feature": ["snap_id1", "snap_id2"]
  }
}"""


_ai_lock = threading.Lock()


class SnapshotEnricher:
    def __init__(self, api_key: str, model: str = "google/gemma-4-31b-it:free", endpoint: str = "https://openrouter.ai/api/v1/chat/completions"):
        self.api_key = api_key
        self.model = model
        self.endpoint = endpoint

    def _call_ai(self, system_prompt: str, user_prompt: str, temperature: float = 0.3, max_retries: int = 5) -> Optional[dict]:
        if not self.api_key:
            return None

        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()

        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": temperature,
        }).encode()

        req = urllib.request.Request(
            self.endpoint,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://convue-test-engine.local",
            }
        )

        for attempt in range(max_retries):
            try:
                with _ai_lock:
                    resp = urllib.request.urlopen(req, timeout=60, context=ctx)
                body = json.loads(resp.read().decode())
                raw = body["choices"][0]["message"]["content"].strip()
                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
                    if raw.endswith("```"):
                        raw = raw[:-3]
                return json.loads(raw)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    retry_after = int(e.headers.get("Retry-After", 30))
                    retry_after = min(retry_after, 60)
                    print(f"[Enrichment] Rate limited (429), retrying in {retry_after}s", flush=True)
                    time.sleep(retry_after)
                    continue
                if attempt < max_retries - 1:
                    time.sleep(min(5 * (attempt + 1), 30))
                    continue
                return None
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(min(5 * (attempt + 1), 30))
                    continue
                return None
        return None

    def enrich_elements(self, elements: List[Dict], timeline: List[Dict] = None, url: str = "") -> Dict[str, Dict]:
        if not self.api_key or not elements:
            return {}

        el_summary = []
        for el in elements:
            tag = el.get("tag_name", el.get("type", "unknown"))
            text = (el.get("text_content") or el.get("text") or "").strip()[:80]
            sel = el.get("selector", "")
            el_summary.append(f"[{tag}] \"{text}\" → {sel}")

        timeline_str = ""
        if timeline:
            timeline_str = "\nInteraction log:\n" + "\n".join(
                f"  - {entry.get('t','click')}: \"{entry.get('text','')}\" (selector: {entry.get('selector','')})"
                for entry in timeline
            )

        user_prompt = f"""Page URL: {url or 'N/A'}
Number of elements: {len(elements)}

Elements:
{chr(10).join(el_summary)}
{timeline_str}"""

        result = self._call_ai(ENRICH_SYSTEM_PROMPT, user_prompt)
        if result and isinstance(result, dict):
            return result
        return {}

    def build_flow(self, session_id: str, snapshots: List[Dict], snapshots_data: List[Dict], timeline: List[Dict] = None) -> Dict:
        if not self.api_key or not snapshots:
            return {}

        surviving_ids = {s.get("snapshot_id", "") for s in snapshots}

        snap_summary = []
        for i, s in enumerate(snapshots):
            sid = s.get("snapshot_id", "?")
            url = s.get("url", "")
            title = s.get("title", "")
            ec = s.get("element_count", 0)
            snap_summary.append(f"  {i+1}. {sid} — {url}  title=\"{title}\"  elements={ec}")

        # Build flow groups from timeline (each non-empty entry = one group)
        all_groups = []
        for entry in (timeline or []):
            sid = entry.get("snapshot_id", "")
            log = entry.get("log", [])
            if not log:
                continue
            url = entry.get("url", "")
            survived = sid in surviving_ids
            actions = []
            for act in log:
                t = act.get("t", "?")
                text = (act.get("text", "") or "")[:80]
                sel = (act.get("selector", "") or "")[:60]
                actions.append({"t": t, "text": text, "selector": sel})
            all_groups.append({
                "snapshot_id": sid,
                "url": url,
                "actions": actions,
                "survived": survived,
            })

        if not all_groups:
            return {}

        all_flows = []
        entry_point = None
        page_groups = {}
        batch_size = 6

        for batch_start in range(0, len(all_groups), batch_size):
            batch = all_groups[batch_start:batch_start + batch_size]

            group_lines = []
            for g in batch:
                status = "survived" if g["survived"] else "deduped"
                group_lines.append(f"  Flow group: snapshot={g['snapshot_id']} [{status}]  URL={g['url'] or '?'}")
                for act in g["actions"]:
                    group_lines.append(f"    [{act['t']}] \"{act['text']}\" → {act['selector']}")

            user_parts = [f"Session ID: {session_id}"]
            user_parts.append(f"Surviving snapshots: {len(snapshots)}")
            user_parts.append("")
            user_parts.append("Snapshot sequence (surviving after merge):")
            user_parts.extend(snap_summary)
            user_parts.append("")
            user_parts.append(f"Timeline groups (batch {batch_start//batch_size + 1} — groups {batch_start+1} to {batch_start+len(batch)}):")
            user_parts.extend(group_lines)
            user_parts.append("")

            user_prompt = "\n".join(user_parts)

            result = self._call_ai(FLOW_SYSTEM_PROMPT, user_prompt, temperature=0.4)
            if result:
                if isinstance(result.get("flows"), list):
                    for f in result["flows"]:
                        f["id"] = f"batch{batch_start//batch_size + 1}_{f['id']}"
                    all_flows.extend(result["flows"])
                if not entry_point:
                    entry_point = result.get("entry_point")
                if result.get("page_groups"):
                    page_groups.update(result.get("page_groups", {}))

        if not all_flows:
            return {}

        return {
            "flows": all_flows,
            "entry_point": entry_point or snapshots[0]["snapshot_id"],
            "page_groups": page_groups,
            "_session_id": session_id,
        }
