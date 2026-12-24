"""One private recovery. Use original beat positions, preserve unaffected lines."""
import json
from pathlib import Path
from worker.longform_director import _finalize_timing_estimates

def restored():
    board=json.loads(Path("original/storyboard.json").read_text())
    edits = {
    (0,0):"If a coding agent starts in just over a millisecond, how many agents can your machine run? That's a trick question. Startup time cannot tell you that.",
    (0,1):"Imagine workers piling up unfiled notes. Now imagine opening a second interface and finding a different history. Which client has the latest version of the work?",
    (0,2):"The fcode project describes a familiar design: a Node.js or Python loop around shell calls. Let's separate two questions. Where does state live, and what does it cost?",
    (0,3):"Checking the fcode repository, we see a native Rust coding-agent harness. The project brings multiple clients together around one event log. Let's look at what that actually buys us.",
    (0,4):"The project reports a peak resident memory of 4.1 MiB for the version command on Ubuntu. That's a small command, not a running swarm.",
    (0,5):"For a capacity estimate, measure real sessions, tools and model calls. Record the idle baseline separately. Otherwise, you might be comparing a command that exits with a service that stays alive.",
    (1,0):"Suppose your terminal and desktop each kept a separate conversation history. What would happen when you moved between them in the middle of an edit?",
    (1,2):"On the project’s Ubuntu runner, a warm fcode version check took a median of 1.27 milliseconds. Its peak resident memory was 4.1 MiB. That's the scope of both numbers.",
    (1,3):"For a different measurement, look at the idle daemon. The project reports 15.1 MiB. Detached daemon turns can survive a client disconnect. That doesn't promise recovery from every failure.",
    (1,4):"Version 1.0.6 documents plugin packs, per-session notes and workspace locks. Those are separate capabilities. The version check doesn't measure the overhead of using them.",
    (1,5):"Edits fail closed using anchors. In a separate microbenchmark the project reports about 46,269 edits per second. That measures a specific editing operation, not whole coding tasks.",
    (2,0):"A single daemon owns an append-only SQLite journal. That gives clients a shared place to read the session history. An append-only design alone doesn't guarantee against data loss.",
    (2,2):"The line and hash identify the intended target. If the anchor is stale, the edit can be rejected. That check doesn't prove that every other file stayed unchanged.",
    (2,3):"The project documents automatic checkpoints before mutation. Think of a checkpoint and an anchor as answers to two different questions.",
    (2,4):"An anchor asks whether the target still matches. A checkpoint records a state before the change. When evaluating a tool, test each mechanism separately.",
    (2,5):"These components form part of the version 1.0.6 design. Try disconnecting a client during a detached turn, then reconnecting. Check the journal for the resulting events.",
    (2,6):"How should we read that throughput figure? The project timed a batch of 200 atomic edits at about 4.32 milliseconds on its Linux runner.",
    (2,7):"That works out to roughly 46,269 edits per second. The experiment does not compare a Python agent solving the same task. Model latency and task success need their own measurements.",
    (3,0):"To see how fcode coordinates agents, look at its built-in swarm command. The documentation lists distinct roles and logical file locks. What do those roles contribute?",
    (3,1):"The orchestrator, planner and workers run as engine sessions. Think of planning as deciding how to divide a task, and orchestration as coordinating those pieces.",
    (3,2):"Here's the safeguard described by the project. A cross-family critic can veto a proposal. Don't assume that every file change is reviewed or that every mistake is caught.",
    (3,4):"A practical test would give two workers overlapping edits. Check what gets locked, what the critic reviews and which changes reach the working tree. Record conflicts as well as successful edits.",
    (4,0):"Here's the trade-off. A Rust binary requires a build. How much that adds to the development loop depends on the project, the machine and the change.",
    (4,1):"Start with the same small task in both environments. Change one behavior and run its test. Keep the acceptance criteria identical so a faster but incomplete solution doesn't win.",
    (4,2):"Static checks catch some mistakes before execution. They don't guarantee correct behavior. Keep the tests that exercise your tools, file handling and error paths.",
    (4,3):"Separate the initial build from the incremental build. If you're using an existing binary, the installation experience is a different question from the time it takes to modify the source.",
    (4,4):"Notice the difference between startup latency and iteration latency. Time the loop from saving a change to seeing the test result. Report the environment alongside that figure.",
    (4,5):"Now measure memory during the same workload. Keep the number of sessions fixed. Change one variable at a time and watch for growth after the task finishes.",
    (5,0):"Let's evaluate the choice. If you're building a prototype, how quickly can you change the behavior? If you're running several clients, how reliably do they share state?",
    (5,1):"Give each question a separate score. A quick command startup doesn't establish a memory cap. Successful client synchronization doesn't tell you how long a build takes.",
    (5,3):"Here's a hypothetical migration path. Start with a script, measure where state or memory becomes a problem, and test a shared engine against that specific problem.",
    (5,4):"Follow the events across the command line and desktop. Disconnect one client, then check its view when it reconnects. Compare the result with the journal.",
    (5,5):"Choose one representative task. Record peak memory, elapsed time and whether the final edit was correct. Repeat under the same conditions. Which result would actually change your choice?"
    }
    for (i,j),text in edits.items():
        b=board["chapters"][i]["beats"][j]
        b["spoken_text"]=text
        b.pop("cue_events",None)
        b["cue_phrases"]=[]
    board["chapters"][-1]["beats"][-1]["headline"]="Measure your own workload"
    return _finalize_timing_estimates(board)
