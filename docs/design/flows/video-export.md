# Flow: video export (a visualization into an MP4 or WebM file)

Entry points: the Video export section of the Rings, Tree and Sphere sub-tabs
(`primeatlas/visualization/shared/video_export_section.py`), and the command line
`renderer.py <launch arguments> --export-video FILE` (`shared/video_export.py`).

```
 section: fields ─> tab._video_launch(sound) (Start's argv) ─> save dialog (storage folder, suggested name)
   ─> LocalLoggedRunner: renderer.py <argv> --pipe-stdin-commands --export-video FILE --video-*
   renderer: build_session ─> recenter to the video size ─> Scene(frame_interval=1/fps) on a standalone GL context
     frame k: step(k/fps) ─> draw into an offscreen framebuffer ─> VideoWriter (ffmpeg stdin) ─> VIDEO_PROGRESS
   end: length / end N / playback stopped ─> mux the recorded sound ─> rename onto FILE ─> VIDEO_DONE
   section: progress in the status, Export reads Cancel ─> Saved dialog / error / cancelled
```

## Facts the design rests on

- The live window ticks on wall time; a video needs frame k to show the state at k / fps on
  any machine, so the video Scene ticks on the tempo grid of the frame clock and waits for
  background loads (sliding chunks, line seek) instead of skipping them.
- One tick's tones come from `audio.tick_tones` for both the live sound and the recording, so
  the track holds the same events, each at the start of its frame, mixed by the same
  `ToneMixer` limits (8 queued tones per frame, 8 voices).
- ffmpeg writes to a temporary file; only a finished file is moved onto the target.

## Steps

| Step (module) | Runs when | Reads | Writes / does |
|---|---|---|---|
| Fields (`video_export_form.read_values`) | Export | the section's fields | an Export, or the name of the refused field |
| Launch (`*_tab._video_launch`, `_prepare_launch`) | after the fields | the tab's form, storage | Start's argv (Rings: the section's sound sets `--audio`), the tab's fields saved; empty storage: Rings refuses, Tree and Sphere export without it |
| End N check (`video_export_form.check_launch`) | after the launch | start N, viz mode | refuses an end N not past the start N, or in the assembly |
| Save dialog (`VideoExportSection._ask_save_path`) | after the checks | storage folder | the target path; Cancel starts nothing |
| Process (`LocalLoggedRunner`) | after the dialog | | `renderer.py` with the export flags (`video_export_form.export_flags`); the section's fields saved (`AppSettings.video_export_params`) |
| Arguments (`video_export.validate_arguments`) | renderer start | flags | refuses what the form refuses (exit 2), fills the defaults |
| Frames (`video_export.export_video`, `scene.Scene`) | every frame | session | frame 0 is the fitted start, then `step(k / fps)`; rgb frames to `VideoWriter` |
| Sound (`video_audio.RecordedAudio`) | Rings with `--audio` | each tick's hits and chime | tones per frame; a WAV of exactly the clip's length at the end |
| Encode (`video_encoder.VideoWriter`) | frames, then the end | rgb frames, WAV | `FILE.part-video.*` (H.264 yuv420p faststart, or VP9), then the sound pass (AAC 48 kHz, or Opus), then the rename onto FILE |
| Result (`VideoExportSection.drain`) | every line | VIDEO_* lines | the status, the Saved dialog, the error with ffmpeg's last lines, or "cancelled"; a process that exits with no result shows its exit code and last lines |
| Cancel | Cancel, or the close guard's Yes | | CANCEL on stdin; the process deletes its temporary files and prints VIDEO_CANCELLED |

## What leaves and what is kept

- What the user gets: the video file; nothing is shown or played while it is written.
- What is stored: the section's fields and the tab's fields in `app_settings.json`.
- Lost on Cancel, an error or a closed app: the temporary files; an existing target file is
  kept as it was.

## Known gaps

- The Windows installer does not bundle imageio-ffmpeg; it is installed from Settings > Updates.
