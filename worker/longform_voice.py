"""One narrator and native speech cues for a complete episode."""
import asyncio
import json
import subprocess
from worker.audio_sync import align_timestamps_to_script
from worker.director_agent import BROADCAST_VOCAL_CHAIN

async def record(text, folder, canonical_text=None):
    import edge_tts
    voice = "en-US-AndrewMultilingualNeural"
    folder.mkdir(parents=True, exist_ok=True)
    raw = folder / "raw.mp3"
    for attempt in range(3):
        try:
            words = []
            request = edge_tts.Communicate(text, voice, rate="-3%", boundary="WordBoundary")
            with raw.open("wb") as f:
                async for event in request.stream():
                    if event["type"] == "audio":
                        f.write(event["data"])
                    if event["type"] == "WordBoundary":
                        start = event["offset"]/1e7
                        words.append(dict(word=event["text"], start=start, end=start+event["duration"]/1e7))
            if len(words) < .85 * len(text.split()):
                raise ValueError("Incomplete narration")
            break
        except Exception:
            if attempt == 2:
                raise
            await asyncio.sleep(3*(attempt+1))
    output = folder / 'voice.mp3'
    # Preserve natural pauses so provider word boundaries remain valid.
    eq = "highpass=" + BROADCAST_VOCAL_CHAIN.split("highpass=",1)[1]
    subprocess.run(["ffmpeg","-loglevel","error","-y","-i",str(raw),"-af",eq,"-ar","44100","-ac","2","-b:a","192k",str(output)],check=True)
    duration = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(output)]))
    timestamps = align_timestamps_to_script({"words":words,"duration":duration}, canonical_text or text)
    (folder / "tts_engine.txt").write_text(voice+"\n")
    (folder / "timestamps.json").write_text(json.dumps(timestamps))
    return output, timestamps
