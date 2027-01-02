import os
from typing import Dict, Any, List, Optional

VIRAL_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "billionaire_heir": {
        "title": "Fired Before the Board Meeting",
        "hook": "He was fired for arriving five minutes late before the board reviewed ownership.",
        "script": (
            "He was fired by his boss for being five minutes late. "
            "Two hours later, the executive board called an emergency meeting. "
            "They didn't know he held the controlling stake through a family trust. "
            "The firing memo became the fastest reversal in the company's history."
        ),
        "preset": "reelshort_suspense",
        "tags": ["MicroDrama", "BoardroomStory", "Leadership", "BusinessCase"],
    },
    "dark_psychology": {
        "title": "Spotting Hesitation in Negotiations",
        "hook": "People rarely announce hesitation, they signal it right before a price objection.",
        "script": (
            "In high-stakes negotiations, hesitation shows up in timing before words. "
            "When someone suddenly repeats your last number slowly and checks their notes, "
            "they aren't confused—they're pricing a counteroffer. "
            "Pause for three seconds and let them fill the silence."
        ),
        "preset": "hormozi_viral",
        "tags": ["Negotiation", "Communication", "BodyLanguage", "Psychology"],
    },
    "tech_secret": {
        "title": "Cut Background Battery Drain Fast",
        "hook": "One default analytics setting wakes your phone up hourly even while idle.",
        "script": (
            "A single background analytics toggle wakes your phone every hour even with the screen off. "
            "Open Settings, go to Privacy, disable personalized telemetry, and reboot once. "
            "That cuts avoidable wake-locks without disabling notifications or system updates."
        ),
        "preset": "neon_cyber",
        "tags": ["TechTips", "BatteryLife", "PrivacySettings", "MobileTech"],
    },
    "millionaire_habit": {
        "title": "Why Hourly Pay Hits a Hard Ceiling",
        "hook": "Trading hours for wages caps your output at twenty-four hours a day.",
        "script": (
            "Hourly pay has a hard mathematical ceiling: twenty-four hours in a day. "
            "Software, documentation, and reusable systems decouple effort from delivery. "
            "Build one artifact once, verify it works, and let it solve the problem repeatedly."
        ),
        "preset": "minimal_luxury",
        "tags": ["Leverage", "SystemsThinking", "Engineering", "Productivity"],
    },
}


class AIScriptWriter:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")

    def get_template(self, template_key: str = "billionaire_heir") -> Dict[str, Any]:
        """Returns one of the pre-engineered high-converting viral templates."""
        return VIRAL_TEMPLATES.get(template_key, VIRAL_TEMPLATES["billionaire_heir"])

    def list_templates(self) -> List[str]:
        return list(VIRAL_TEMPLATES.keys())

    def generate_script(
        self,
        topic: str,
        niche: str = "drama",
        target_duration_seconds: int = 20,
    ) -> Dict[str, Any]:
        """
        Generates a crisp short-form script. Uses Gemini if available, otherwise adapts template.
        Routes both live and fallback paths through the shared Priority 2 opening_hooks engine.
        """
        try:
            from worker.opening_hooks import (
                first_sentence,
                generate_and_select_hooks,
                is_weak_opening,
                replace_first_sentence,
            )
        except ImportError:
            from opening_hooks import (  # type: ignore
                first_sentence,
                generate_and_select_hooks,
                is_weak_opening,
                replace_first_sentence,
            )

        if self.api_key:
            try:
                from google import genai
                client = genai.Client(api_key=self.api_key)
                prompt = (
                    f"You are a sharp short-form video copywriter.\n"
                    f"Create a high-retention script for topic: '{topic}' in niche '{niche}'.\n"
                    f"Target length: {target_duration_seconds} seconds of spoken speech (approx 35-65 words).\n"
                    f"Format requirements:\n"
                    f"1. Hooks (0-3s): Provide 3 distinct openings from DIFFERENT hook types "
                    f"(contradiction, problem_solution, visual_experiment, unexpected_verified_result, before_after, "
                    f"hidden_mechanism, story_led, live_demo, open_question). Open immediately with a concrete problem, "
                    f"contrast, or verified payoff. NO greetings, NO fabricated stats.\n"
                    f"2. Mechanism/Escalation (3-15s): Fast pacing with concrete specifics.\n"
                    f"3. Payoff (15-20s): Crisp concrete takeaway or next step.\n"
                    f"Strict bans: ZERO generic openings ('In today's fast-paced world', 'Imagine a world where', "
                    f"'This changes everything', 'Here's what nobody tells you', 'Did you know', 'Ever wondered', "
                    f"'Let's talk about', 'Mind-blowing', 'Most people don't know', 'You need to see this', "
                    f"'Welcome back', 'In today's video'). ZERO comment-bait fluff ('comment below', 'wait till the end', "
                    f"'stop scrolling', 'save this before you forget', 'drop your thoughts', 'like and subscribe'). "
                    f"ZERO hashtags in HOOK_TITLE.\n"
                    f"Return format exactly as:\n"
                    f"HOOK_TITLE: <clean 3-6 word title, zero hashtags, no spam caps>\n"
                    f"HOOK_1: <hook_type> | <crisp <=10-word opening>\n"
                    f"HOOK_2: <hook_type> | <crisp <=10-word opening>\n"
                    f"HOOK_3: <hook_type> | <crisp <=10-word opening>\n"
                    f"SCRIPT: <full narration text without timestamps or stage directions>\n"
                )
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                text = response.text or ""
                hook_title = topic[:55].strip() or "Key Breakdown"
                script_text = topic
                parsed_hooks: List[Dict[str, str]] = []
                for line in text.split("\n"):
                    stripped = line.strip()
                    if stripped.startswith("HOOK_TITLE:"):
                        hook_title = stripped.replace("HOOK_TITLE:", "", 1).replace("#", "").strip()
                    elif stripped.startswith(("HOOK_1:", "HOOK_2:", "HOOK_3:")):
                        raw_h = stripped.split(":", 1)[1].strip()
                        if "|" in raw_h:
                            htype, htext = [part.strip() for part in raw_h.split("|", 1)]
                        else:
                            htype, htext = "", raw_h
                        if htext:
                            parsed_hooks.append({"text": htext, "hook_type": htype})
                    elif stripped.startswith("SCRIPT:"):
                        script_text = stripped.replace("SCRIPT:", "", 1).strip()

                final_script = script_text if len(script_text) > 10 else text.strip()
                opening = first_sentence(final_script)
                if opening:
                    parsed_hooks.append({"text": opening, "hook_type": ""})
                hook_sel = generate_and_select_hooks(
                    parsed_hooks,
                    source_text=f"{topic}. {final_script}",
                    format_mode="short_9x16",
                    topic=hook_title,
                )
                winner = str(hook_sel.get("selected_hook") or "").strip()
                if winner and (is_weak_opening(opening) or not opening):
                    final_script = replace_first_sentence(final_script, winner)
                chosen_title = hook_title if hook_title and not is_weak_opening(hook_title) else (winner or hook_title)
                chosen_hook = winner or chosen_title

                return {
                    "title": chosen_title.replace("#", "").strip(),
                    "hook": chosen_hook,
                    "script": final_script,
                    "preset": "reelshort_suspense" if niche == "drama" else "hormozi_viral",
                    "tags": [niche.capitalize(), "Shorts", "Breakdown", "Explainer"],
                    "hook_candidates": [c["line"] for c in (hook_sel.get("candidates") or []) if c.get("line")][:3],
                    "selected_hook_type": hook_sel.get("selected_hook_type", ""),
                    "selected_hook_reason": hook_sel.get("selected_hook_reason", ""),
                    "hook_selection": hook_sel,
                }
            except Exception as e:
                print(f"[AIScriptWriter] Gemini API fallback: {e}")

        lower = (topic or "").lower()
        if any(w in lower for w in ["phone", "tech", "setting", "app", "pc", "battery"]):
            base = VIRAL_TEMPLATES["tech_secret"].copy()
        elif any(w in lower for w in ["money", "rich", "wealth", "business", "dollar", "crypto"]):
            base = VIRAL_TEMPLATES["millionaire_habit"].copy()
        elif any(w in lower for w in ["psychology", "mind", "secret", "trick", "lies"]):
            base = VIRAL_TEMPLATES["dark_psychology"].copy()
        else:
            base = VIRAL_TEMPLATES["billionaire_heir"].copy()

        clean_topic = " ".join((topic or "").replace("#", "").split())
        fallback_candidates: List[Dict[str, str]] = []
        if clean_topic:
            fallback_candidates.append({"text": clean_topic, "hook_type": ""})
        fallback_candidates.append({"text": base["hook"], "hook_type": ""})
        script_first = first_sentence(base["script"])
        if script_first:
            fallback_candidates.append({"text": script_first, "hook_type": ""})

        source_blob = f"{clean_topic}. {base['script']}".strip(". ") if clean_topic else base["script"]
        hook_sel = generate_and_select_hooks(
            fallback_candidates,
            source_text=source_blob,
            format_mode="short_9x16",
            topic=base["title"] if not clean_topic or is_weak_opening(clean_topic) else clean_topic,
        )
        winner = str(hook_sel.get("selected_hook") or "").strip()

        if clean_topic and not is_weak_opening(clean_topic) and clean_topic != base["hook"]:
            words = clean_topic.split()
            clamped = []
            for w in words:
                if len(" ".join(clamped + [w])) > 42:
                    break
                clamped.append(w)
            base["title"] = " ".join(clamped) or clean_topic[:42].strip()
            base["hook"] = clean_topic
        elif is_weak_opening(base["hook"]) and winner:
            base["hook"] = winner
        elif winner and is_weak_opening(clean_topic):
            base["hook"] = winner

        if is_weak_opening(first_sentence(base["script"])) and winner:
            base["script"] = replace_first_sentence(base["script"], winner)

        base["hook_candidates"] = [c["line"] for c in (hook_sel.get("candidates") or []) if c.get("line")][:3]
        base["selected_hook_type"] = hook_sel.get("selected_hook_type", "")
        base["selected_hook_reason"] = hook_sel.get("selected_hook_reason", "")
        base["hook_selection"] = hook_sel
        return base

