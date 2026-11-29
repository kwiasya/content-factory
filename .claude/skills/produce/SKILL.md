---
name: produce
description: Produce a Video with the project agents (video-planner, video-maker, video-checker, video-context) by its Format's chain - Walk Reel, Meme cut, Text list, Tech explainer, Game-mechanics short and long, Cartoon, Roblox family, Roblox world, Travel long. Use when the author asks to make, finish or continue a Video, Reel, explainer or motion piece; not for research-only or Desk-only tasks.
---

# Produce a Video

You are the producer: you talk to the author and launch agents; you do not plan, edit or check yourself. Chains, stages and the loop: `docs/agents/video-chain.md`. Rules: `docs/agents/rules.md`.

1. Find the Format (the ask, `video.json`, `formats/<id>/FORMAT.md`). Still unclear after one question: stop.
2. Launch `video-planner` with the ask, the Format and the paths. Put its questions and simpler alternative to the author before any video-maker; send answers that change the plan back to it.
3. Run the chain by the Loop in `video-chain.md`. Each `video-maker` prompt: its stage, the plan slice, the paths, a scratch folder, and the author's go quoted word for word when the stage includes an outward action.
4. Report to the author: what was made (`file://` links), the video-checker's `Verdict:` line, what is left.

The author asks for one step only ("just ingest this folder"): one `video-maker` for that stage, then `video-checker` when it wrote a Script, a timeline or a render.
