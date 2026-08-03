# GPU Video Converter roadmap

This release deliberately focuses on a safe, testable local conversion workflow.
The following advanced ideas are **not yet implemented** and should be added only
after validation/replacement testing on real Windows media libraries:

- Synchronized original/converted frame comparison
- Objective visual-similarity scoring (VMAF/SSIM)
- Thumbnail and poster-frame browser
- Automatic content-based quality recommendations
- Parallel scheduling across multiple local GPUs
- Distributed encoding across other computers

A folder watcher is intentionally excluded by product decision.
