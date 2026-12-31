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
        """
        if self.api_key:
            try:
                from google import genai
                client = genai.Client(api_key=self.api_key)
                prompt = (
                    f"You are a sharp short-form video copywriter.\n"
                    f"Create a high-retention script for topic: '{topic}' in niche '{niche}'.\n"
                    f"Target length: {target_duration_seconds} seconds of spoken speech (approx 35-65 words).\n"
                    f"Format requirements:\n"
                    f"1. Hook (0-3s): Open immediately with a concrete problem, cost contrast, or real repo payoff. NO greetings or fluff.\n"
                    f"2. Mechanism/Escalation (3-15s): Fast pacing with concrete specifics.\n"
                    f"3. Payoff (15-20s): Crisp concrete takeaway or next step.\n"
                    f"Strict bans: ZERO comment-bait fluff ('comment below', 'wait till the end', 'stop scrolling', 'save this before you forget', 'drop your thoughts', 'like and subscribe'). ZERO hashtags in HOOK_TITLE.\n"
                    f"Return format exactly as:\n"
                    f"HOOK_TITLE: <clean 3-6 word title, zero hashtags, no spam caps>\n"
                    f"SCRIPT: <full narration text without timestamps or stage directions>\n"
                )
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                text = response.text or ""
                hook_title = topic[:55].strip() or "Key Breakdown"
                script_text = topic
                for line in text.split("\n"):
                    if line.startswith("HOOK_TITLE:"):
                        hook_title = line.replace("HOOK_TITLE:", "").replace("#", "").strip()
                    elif line.startswith("SCRIPT:"):
                        script_text = line.replace("SCRIPT:", "").strip()

                return {
                    "title": hook_title,
                    "hook": hook_title,
                    "script": script_text if len(script_text) > 10 else text.strip(),
                    "preset": "reelshort_suspense" if niche == "drama" else "hormozi_viral",
                    "tags": [niche.capitalize(), "Shorts", "Breakdown", "Explainer"],
                }
            except Exception as e:
                print(f"[AIScriptWriter] Gemini API fallback: {e}")

        lower = topic.lower()
        if any(w in lower for w in ["phone", "tech", "setting", "app", "pc", "battery"]):
            base = VIRAL_TEMPLATES["tech_secret"].copy()
        elif any(w in lower for w in ["money", "rich", "wealth", "business", "dollar", "crypto"]):
            base = VIRAL_TEMPLATES["millionaire_habit"].copy()
        elif any(w in lower for w in ["psychology", "mind", "secret", "trick", "lies"]):
            base = VIRAL_TEMPLATES["dark_psychology"].copy()
        else:
            base = VIRAL_TEMPLATES["billionaire_heir"].copy()

        if topic and topic != base["hook"]:
            clean_topic = " ".join(topic.replace("#", "").split())
            words = clean_topic.split()
            clamped = []
            for w in words:
                if len(" ".join(clamped + [w])) > 42:
                    break
                clamped.append(w)
            base["hook"] = clean_topic
            base["title"] = " ".join(clamped) or clean_topic[:42].strip()

        return base
