import os
from typing import Dict, Any, List, Optional

VIRAL_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "billionaire_heir": {
        "title": "WAIT TILL THE END 😱",
        "hook": "He was fired by the CEO. Two hours later, this happened...",
        "script": (
            "He was fired by his boss for being five minutes late. "
            "Two hours later, the entire executive board called an emergency meeting. "
            "They didn't know he was actually the Chairman's only grandson testing their loyalty. "
            "When the CEO walked in, he couldn't believe his eyes."
        ),
        "preset": "reelshort_suspense",
        "tags": ["#ReelShort", "#BillionaireDrama", "#MicroDrama", "#ViralReel", "#PlotTwist"],
    },
    "dark_psychology": {
        "title": "PSYCHOLOGY FACT 🧠",
        "hook": "If someone is staring at your lips while talking, here is why...",
        "script": (
            "If someone looks at your lips during a conversation, they are either thinking about kissing you "
            "or judging your teeth. But if they suddenly glance down to their shoes and look away, "
            "they just got caught feeling guilty. Save this before you forget."
        ),
        "preset": "hormozi_viral",
        "tags": ["#DarkPsychology", "#MindHacks", "#BodyLanguage", "#ViralShorts"],
    },
    "tech_secret": {
        "title": "DO THIS RIGHT NOW 🤫",
        "hook": "Secret smartphone setting you must turn off immediately.",
        "script": (
            "Stop scrolling right now! Your smartphone has a hidden setting that is draining your battery "
            "and sending background analytics every single hour. "
            "Go to your settings, tap privacy, turn off personalized telemetry, and restart your phone. "
            "Your phone will run twice as fast."
        ),
        "preset": "neon_cyber",
        "tags": ["#TechHacks", "#LifeHacks", "#PhoneTricks", "#TechShorts"],
    },
    "millionaire_habit": {
        "title": "THE 1% RULE 📈",
        "hook": "The difference between average people and millionaires.",
        "script": (
            "Most people spend eighty percent of their energy thinking about saving pennies, "
            "while millionaires obsess over multiplying leverage. "
            "If you work for hourly wages, your ceiling is twenty-four hours. "
            "If you build digital assets, your ceiling does not exist."
        ),
        "preset": "minimal_luxury",
        "tags": ["#WealthMindset", "#SuccessHabits", "#Motivation", "#Hustle"],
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
        Generates a viral micro-script. Uses Gemini if available, otherwise adapts template.
        """
        # If Gemini API key is available, use Google GenAI
        if self.api_key:
            try:
                from google import genai
                client = genai.Client(api_key=self.api_key)
                prompt = (
                    f"You are a master viral short-form video copywriter for TikTok, Reels, and ReelShort.\n"
                    f"Create a high-retention script for topic: '{topic}' in niche '{niche}'.\n"
                    f"Target length: {target_duration_seconds} seconds of spoken speech (approx 35-65 words).\n"
                    f"Format requirement:\n"
                    f"1. Hook (0-3s): Punchy curiosity gap or bold statement\n"
                    f"2. Tension/Escalation (3-15s): Fast pacing, twist or high-value insight\n"
                    f"3. Climax/CTA (15-20s): Strong cliffhanger or call to save\n"
                    f"Return format exactly as:\n"
                    f"HOOK_TITLE: <catchy 3-5 word headline in caps with emoji>\n"
                    f"SCRIPT: <full narration text without timestamps or stage directions>\n"
                )
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                text = response.text or ""
                hook_title = "WAIT FOR THIS 😱"
                script_text = topic
                for line in text.split("\n"):
                    if line.startswith("HOOK_TITLE:"):
                        hook_title = line.replace("HOOK_TITLE:", "").strip()
                    elif line.startswith("SCRIPT:"):
                        script_text = line.replace("SCRIPT:", "").strip()
                
                return {
                    "title": hook_title,
                    "hook": hook_title,
                    "script": script_text if len(script_text) > 10 else text.strip(),
                    "preset": "reelshort_suspense" if niche == "drama" else "hormozi_viral",
                    "tags": [f"#{niche.capitalize()}", "#ViralReels", "#Shorts", "#Trending"],
                }
            except Exception as e:
                print(f"[AIScriptWriter] Gemini API fallback: {e}")

        # Offline / Fallback generator matching topic keywords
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
            base["hook"] = topic
            base["title"] = f"VIRAL: {topic[:25].upper()}"

        return base
