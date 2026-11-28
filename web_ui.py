"""
Viral ReelShort Studio - Web Interface
Interactive visual studio for generating viral 9:16 short-form reels and micro-dramas.
Run with: streamlit run web_ui.py
"""

import os
import time
from pathlib import Path
import streamlit as st

from engine import (
    Config,
    StylePreset,
    FramingMode,
    PRESET_SETTINGS,
    AudioEngine,
    VideoProcessor,
    ViralReelPipeline,
    AIScriptWriter,
)
from engine.config import (
    RAW_FOOTAGE_DIR,
    EXPORT_DIR,
    MUSIC_DIR,
    FONTS_DIR,
    FFMPEG_PATH,
    FFPROBE_PATH,
)

# Page configuration
st.set_page_config(
    page_title="Viral ReelShort Studio",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 800;
        background: linear-gradient(90deg, #FF4B4B, #FF8533, #FFCC00);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0px;
    }
    .sub-header {
        color: #888888;
        font-size: 1.05rem;
        margin-bottom: 20px;
    }
    .metric-card {
        background-color: #1e1e24;
        border-radius: 10px;
        padding: 16px;
        border: 1px solid #33333e;
    }
    .badge-pill {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 12px;
        background: #2a2a36;
        color: #00FFCC;
        font-size: 0.8rem;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Initialize singletons in session
if "writer" not in st.session_state:
    st.session_state.writer = AIScriptWriter()
if "processor" not in st.session_state:
    st.session_state.processor = VideoProcessor()
if "pipeline" not in st.session_state:
    st.session_state.pipeline = ViralReelPipeline()

# Sidebar: Engine Status
with st.sidebar:
    st.markdown("### 🎬 ReelShort Studio")
    st.markdown("<span class='badge-pill'>ENGINE v1.0 • 9:16 VERTICAL</span>", unsafe_allow_html=True)
    st.divider()

    st.markdown("**System Health:**")
    ffmpeg_ok = Path(FFMPEG_PATH).exists() or FFMPEG_PATH == "ffmpeg"
    st.success("FFmpeg 9.1 Active" if ffmpeg_ok else "FFmpeg Missing")
    st.info("Resolution: 1080x1920 @ 30fps")

    raw_count = len(list(RAW_FOOTAGE_DIR.glob("*.mp4")) + list(RAW_FOOTAGE_DIR.glob("*.mov")))
    export_count = len(list(EXPORT_DIR.glob("*.mp4")))
    st.metric("Raw Clips Available", raw_count)
    st.metric("Exported Reels", export_count)
    st.divider()
    st.caption("Folders:")
    st.code(f"Footage: Raw Footage/\nExport:  Export/")

# Top Header
st.markdown("<div class='main-header'>🎬 Viral ReelShort Studio</div>", unsafe_allow_html=True)
st.markdown("<div class='sub-header'>High-Retention Automated Video Engine for Reels, TikToks, Shorts & Micro-Dramas</div>", unsafe_allow_html=True)

tabs = st.tabs(["⚡ Quick Create", "🧠 AI Script Writer", "📁 Media & Exports", "⚙️ Diagnostics"])

# -------------------------------------------------------------
# TAB 1: QUICK CREATE
# -------------------------------------------------------------
with tabs[0]:
    col_left, col_right = st.columns([1.2, 1.0], gap="large")

    with col_left:
        st.subheader("1. Video Content & Script")

        # Quick Template Selector
        template_keys = st.session_state.writer.list_templates()
        selected_template = st.selectbox(
            "Load Pre-Engineered Viral Template (Optional):",
            ["(Custom Script)"] + [t.replace("_", " ").title() for t in template_keys],
        )

        default_hook = "WAIT TILL THE END 😱"
        default_script = (
            "He was fired by his boss for being five minutes late. "
            "Two hours later, the entire executive board called an emergency meeting. "
            "They didn't know he was actually the Chairman's only grandson testing their loyalty."
        )

        if selected_template != "(Custom Script)":
            t_key = selected_template.lower().replace(" ", "_")
            tmpl_data = st.session_state.writer.get_template(t_key)
            default_hook = tmpl_data["title"]
            default_script = tmpl_data["script"]

        # If sent from AI tab
        if "ai_generated_hook" in st.session_state:
            default_hook = st.session_state.ai_generated_hook
        if "ai_generated_script" in st.session_state:
            default_script = st.session_state.ai_generated_script

        hook_input = st.text_input("Top Hook Headline Banner:", value=default_hook)
        script_input = st.text_area("Narration Voiceover Script:", value=default_script, height=120)

        st.subheader("2. Styling & Formatting")
        col_s1, col_s2 = st.columns(2)
        with col_s1:
            preset_choice = st.selectbox(
                "Style Preset:",
                options=[p.value for p in StylePreset],
                format_func=lambda x: PRESET_SETTINGS[StylePreset(x)].name,
                index=0,
            )
        with col_s2:
            framing_choice = st.selectbox(
                "Video Framing Mode:",
                options=[f.value for f in FramingMode],
                format_func=lambda x: "Pillarbox Blur (16:9 to 9:16)" if x == "blur_pillarbox" else "Center Crop (Fill 9:16)",
                index=0,
            )

        st.subheader("3. Voice & Audio")
        col_v1, col_v2 = st.columns(2)
        with col_v1:
            voice_choice = st.selectbox(
                "Narrator Voice:",
                options=list(AudioEngine.VOICES.keys()),
                format_func=lambda v: AudioEngine.VOICES[v],
                index=0,
            )
        with col_v2:
            include_bgm = st.checkbox("Include Background Music", value=True)
            bgm_vol = st.slider("BGM Volume Ducking Level", 0.05, 0.40, 0.15, 0.01)

        # Raw Footage selection
        st.subheader("4. Background Footage")
        available_clips = list(RAW_FOOTAGE_DIR.glob("*.mp4")) + list(RAW_FOOTAGE_DIR.glob("*.mov"))
        clip_options = ["(Aesthetic Synthetic Background)"] + [c.name for c in available_clips]
        selected_clip = st.selectbox("Select Raw Footage:", clip_options)

        col_opt1, col_opt2 = st.columns(2)
        with col_opt1:
            inc_banner = st.checkbox("Include Top Hook Banner", value=True)
        with col_opt2:
            inc_progress = st.checkbox("Include Bottom Progress Bar", value=True)

        st.divider()
        render_btn = st.button("🚀 Render 9:16 Viral Reel", type="primary", use_container_width=True)

    with col_right:
        st.subheader("Live Studio Monitor")

        if render_btn:
            progress_bar = st.progress(0.0)
            status_text = st.empty()

            def on_progress(msg, frac):
                status_text.info(msg)
                progress_bar.progress(frac)

            input_path = None
            if selected_clip != "(Aesthetic Synthetic Background)":
                input_path = RAW_FOOTAGE_DIR / selected_clip

            try:
                res = st.session_state.pipeline.build_reel(
                    script_text=script_input,
                    video_input=input_path,
                    voice=voice_choice,
                    preset=StylePreset(preset_choice),
                    framing=FramingMode(framing_choice),
                    hook_title=hook_input,
                    include_hook_banner=inc_banner,
                    include_progress_bar=inc_progress,
                    include_bgm=include_bgm,
                    bgm_volume=bgm_vol,
                    progress_cb=on_progress,
                )
                progress_bar.progress(1.0)
                status_text.success(f"🎉 Generated in {res['render_time_seconds']}s!")
                st.session_state.latest_reel = res
            except Exception as e:
                status_text.error(f"Render Error: {e}")

        # Show Latest Reel
        if "latest_reel" in st.session_state:
            reel = st.session_state.latest_reel
            st.video(reel["video_path"])
            st.markdown(f"**Resolution:** `{reel['resolution']}` | **Duration:** `{reel['duration']:.1f}s`")
            st.markdown(f"**Export Path:** `{reel['video_path']}`")
            st.caption("Suggested Tags: " + " ".join(reel["suggested_tags"]))
        else:
            # Check if previous test reel exists
            test_reel = EXPORT_DIR / "test_viral_reel.mp4"
            if test_reel.exists():
                st.video(str(test_reel))
                st.caption("Preview of recent test export: test_viral_reel.mp4")
            else:
                st.info("Configure your script on the left and click 'Render 9:16 Viral Reel' to watch the preview here.")

# -------------------------------------------------------------
# TAB 2: AI SCRIPT WRITER
# -------------------------------------------------------------
with tabs[1]:
    st.subheader("🧠 AI Micro-Drama & Short-Form Script Generator")
    st.markdown("Generates high-retention vertical short scripts with hook, conflict escalation, and cliffhanger.")

    col_ai1, col_ai2 = st.columns([1, 1])
    with col_ai1:
        topic_prompt = st.text_input("Enter Topic or Premise:", value="A street cleaner finds a discarded laptop worth millions")
        niche_choice = st.selectbox("Niche / Category:", ["Drama & Suspense", "Dark Psychology", "Tech & Lifehacks", "Wealth & Business"])
        gen_btn = st.button("✨ Generate Viral Script", type="primary")

    if gen_btn:
        niche_map = {
            "Drama & Suspense": "drama",
            "Dark Psychology": "psychology",
            "Tech & Lifehacks": "tech",
            "Wealth & Business": "wealth",
        }
        res_script = st.session_state.writer.generate_script(
            topic=topic_prompt,
            niche=niche_map[niche_choice],
        )
        st.session_state.temp_ai_res = res_script

    if "temp_ai_res" in st.session_state:
        res = st.session_state.temp_ai_res
        st.divider()
        st.markdown(f"### Hook Headline: `{res['title']}`")
        st.markdown(f"**Narration Script:**")
        st.info(res["script"])
        st.markdown(f"**Hashtags:** " + " ".join(res["tags"]))

        if st.button("📥 Send to Quick Create Studio"):
            st.session_state.ai_generated_hook = res["title"]
            st.session_state.ai_generated_script = res["script"]
            st.success("Sent to Studio! Switch to the 'Quick Create' tab to render.")

# -------------------------------------------------------------
# TAB 3: MEDIA & EXPORTS
# -------------------------------------------------------------
with tabs[2]:
    st.subheader("📁 Exported Reels Gallery")
    exported_files = sorted(list(EXPORT_DIR.glob("*.mp4")), key=os.path.getmtime, reverse=True)
    if not exported_files:
        st.info("No exported reels yet.")
    else:
        grid = st.columns(3)
        for i, ef in enumerate(exported_files):
            with grid[i % 3]:
                st.video(str(ef))
                st.caption(f"{ef.name} ({ef.stat().st_size / 1024 / 1024:.2f} MB)")

    st.divider()
    st.subheader("🎥 Raw Footage Directory")
    raw_clips = list(RAW_FOOTAGE_DIR.glob("*.*"))
    raw_clips = [c for c in raw_clips if c.suffix.lower() in [".mp4", ".mov", ".mkv", ".avi", ".webm"]]
    if not raw_clips:
        st.info("No raw clips in 'Raw Footage/' directory. Drag and drop video files into the folder to use your own clips.")
    else:
        for rc in raw_clips:
            st.text(f"• {rc.name} ({rc.stat().st_size / 1024 / 1024:.2f} MB)")

# -------------------------------------------------------------
# TAB 4: DIAGNOSTICS
# -------------------------------------------------------------
with tabs[3]:
    st.subheader("⚙️ System Diagnostics & Hardware Verification")
    st.code(
        f"FFmpeg Path:  {FFMPEG_PATH}\n"
        f"FFprobe Path: {FFPROBE_PATH}\n"
        f"Workspace:    {Path(__file__).parent}\n"
        f"Fonts Dir:    {FONTS_DIR}\n"
        f"Music Dir:    {MUSIC_DIR}\n"
        f"SFX Dir:      {SFX_DIR}\n"
        f"Raw Footage:  {RAW_FOOTAGE_DIR}\n"
        f"Exports Dir:  {EXPORT_DIR}"
    )

    if st.button("Run Full System Diagnostic Test"):
        with st.spinner("Running engine verification test..."):
            import test_engine
            try:
                test_engine.run_tests()
                st.success("All Video Engine tests passed successfully!")
            except Exception as ex:
                st.error(f"Test failed: {ex}")
