"""A local, deterministic second pass for individual rejected Swiss scenes."""
import html
import re

from engine.swiss_components import render_kinetic_phrase_block


def repair_scene(scene, tokens, attempt=0, full_script=""):
    sid = scene["scene_id"]
    st, en = scene["start_sec"], scene["end_sec"]
    spoken = scene["spoken_text"]
    phrase, motion = render_kinetic_phrase_block(
        sid, tokens, spoken, scene.get("expected_keywords", []), st, en, font_size=42)
    title = scene.get("headline") or spoken.split(".")[0]
    title = " ".join(title.split()[:5]).strip(" ,:—-")
    title = re.sub(r"(?i)\s+(and|for|in|at|of|the|with|or|but|to)$", "", title)
    log_demo = "kubectl logs" in full_script and "--previous" in full_script
    diagram = log_demo and not re.search(r"\bkubectl logs\b", spoken)
    if diagram:
        # A restart creates a new instance. Show which stream the selected flag can read.
        prior = bool(re.search(r"previous|before|fatal|crash|terminated|evict|still exist|cleanup|purged", spoken, re.I))
        title = "Where did the logs go?" if sid == "scene1" else (
            "Inspect the previous instance" if prior else "Inspect the current instance")
    elif log_demo:
        title = "Compare the two commands" if spoken.count("kubectl logs") > 1 else "Select the log stream"
    elif attempt or not title or re.match(r"(?i)^(your|our|the|my) \w+ed$", title):
        # Never truncate an incomplete thought to a fixed number of tokens.
        sentences = re.findall(r"[^.!?]+[.!?]", spoken)
        options = [x.strip() for x in sentences if 3 <= len(x.split()) <= 8 and len(x) <= 40]
        title = options[0] if options else ("Command syntax" if " -c " in spoken else title)
    title_size = min(80, max(44, 1450 // max(1, len(title))))
    command = re.search(
        r"\b(?:kubectl logs|docker (?:build|run|ps)|git (?:bisect|log|status)|ollama ps|npm install|pip install)"
        r"(?: (?!and\b|then\b|to\b|for\b|will\b|with\b|shows?\b|pulls?\b|returns?\b)[\w/=-]+){0,8}", spoken)
    if diagram:
        label = "CONTAINER LOGS"
        size = 37
        body = ""
        for selected, name, flag in [(not prior, "Current", "default"), (prior, "Previous", "--previous")]:
            bg, ink = ("#99F6DA", "#101A31") if selected else ("#26344F", "#F8FAFC")
            body += (f'<span style="display:flex;justify-content:space-between;background:{bg};color:{ink};'
                     f'padding:34px 22px;border-radius:18px;margin-bottom:22px">'
                     f'<strong>{name}</strong><code>{flag}</code></span>')
    elif log_demo and spoken.count("kubectl logs") > 1 and "--previous" in spoken:
        command_lines = re.findall(r"kubectl logs [\w.-]+ -c [\w-]+(?: --previous)?", spoken)
        body = "<br><br>".join(html.escape(line) for line in command_lines[:2]) or html.escape(command.group())
        size = 34
        label = "COMMANDS"
    elif command:
        body = " ".join(f'<span style="white-space:nowrap">{html.escape(token)}</span>'
                        for token in command.group().split())
        size = 42
        label = "COMMAND"
    else:
        clauses = [s.strip() for s in re.split(r"(?<=[.?!;])\s+", spoken) if s.strip()]
        candidates = [c for c in clauses if c.casefold() != title.casefold()]
        body = html.escape(min(candidates or clauses, key=lambda s: abs(len(s)-48)))
        if attempt and not candidates:
            body = "".join(
                f'<span style="display:inline-block;width:12px;margin:3px;vertical-align:middle;'
                f'height:{min(160, 22+10*len(t["w"]))}px;background:#99F6DA;border-radius:6px"></span>'
                for t in tokens[:32])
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
    if diagram:
        script += f'tl.from("#{sid}-proof p > span", {{x:24,opacity:0.2,duration:0.35,stagger:0.42}},st+0.2);'
    scene.update(headline=title, visual_grammar="aligned_phrase_repair", needs_flux_image=False,
                 html_content=frame, gsap_script=script, surface_mode="primary")
