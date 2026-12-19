"""A local, deterministic second pass for individual rejected Swiss scenes."""
import html
import re

from engine.swiss_components import render_kinetic_phrase_block


def repair_scene(scene, tokens, attempt=0):
    sid = scene["scene_id"]
    st, en = scene["start_sec"], scene["end_sec"]
    spoken = scene["spoken_text"]
    phrase, motion = render_kinetic_phrase_block(
        sid, tokens, spoken, scene.get("expected_keywords", []), st, en, font_size=42)
    title = scene.get("headline") or spoken.split(".")[0]
    title = " ".join(title.split()[:5]).strip(" ,:—-")
    title = re.sub(r"(?i)\s+(and|for|in|at|of|the|with|or|but|to)$", "", title)
    title_size = min(80, max(42, 1450 // max(1, len(title))))
    command = re.search(
        r"\b(?:kubectl logs|docker (?:build|run|ps)|git (?:bisect|log|status)|ollama ps|npm install|pip install)"
        r"(?: (?!and\b|then\b|to\b|for\b|will\b|with\b|shows?\b|pulls?\b|returns?\b)[\w/=-]+){0,8}", spoken)
    if command:
        body = " ".join(f'<span style="white-space:nowrap">{html.escape(token)}</span>'
                        for token in command.group().split())
        size = 42
        label = "COMMAND"
    else:
        clauses = [s.strip() for s in re.split(r"(?<=[.?!;])\s+", spoken) if s.strip()]
        body = html.escape(min(clauses, key=lambda s: abs(len(s)-48)))
        size = min(52, max(31, int(470 / max(1, len(body)) ** .5)))
        label = "IN FOCUS"
    size = size - 4 * attempt
    accent = "#99F6DA" if command else "#C7D2FE"
    frame = f"""
    <div class="scene-camera-wrap">
      <div style="position:absolute;left:26px;top:22px;width:775px">
        <h1 style="margin:0;color:#111827;font:900 {title_size}px/1.06 sans-serif;letter-spacing:-2px;overflow-wrap:anywhere">{html.escape(title)}</h1>
      </div>
      <div id="{sid}-proof" style="box-sizing:border-box;position:absolute;top:247px;left:22px;width:780px;height:510px;
          padding:44px;background:#101A31;border-radius:38px;color:white;box-shadow:0 20px 34px #101A3125">
        <div style="font:700 26px monospace;letter-spacing:4px;color:{accent}">{label}</div>
        <p style="margin:38px 0 0;font:700 {size}px/1.24 {'monospace' if command else 'sans-serif'};color:#FFFFFF;overflow-wrap:anywhere">{body}</p>
        <div style="position:absolute;bottom:40px;width:680px;height:9px;background:#34445A;border-radius:8px">
          <div id="{sid}-read" style="height:100%;background:{accent};border-radius:8px"></div>
        </div>
      </div>
      <div style="position:absolute;top:815px;left:8px;width:800px;height:170px">{phrase}</div>
    </div>"""
    script = motion + f"""
    tl.fromTo("#{sid}-proof", {{y:26, scale:0.94}}, {{y:0,scale:1,duration:0.48,ease:"power3.out"}},st);
    tl.fromTo("#{sid}-read", {{scaleX:0,transformOrigin:"left"}}, {{scaleX:1,duration:en-st,ease:"none"}},st);
    tl.fromTo("#{sid}-proof p", {{x:-16,opacity:0.25}}, {{x:0,opacity:1,duration:0.32}},st+0.10);
    """
    scene.update(visual_grammar="aligned_phrase_repair", needs_flux_image=False,
                 html_content=frame, gsap_script=script, surface_mode="primary")
