# Resolve API smoke results (S1–S11)

## Current run: 21.2

- Date: 2026-11-12
- Resolve: DaVinci Resolve Studio `21.2.0.6` (`GetVersion()` = `[21, 2, 0, 6, '']`, app `Info.plist` `21.2.0` build `21.2.00006`), macOS 26.6.2, MacBook Pro M5 Max
- Client: `.venv` Python 3.12.13, env vars from `docs/resolve-rules.md`, plus `PYTHONUTF8=1`
- Project: `smoke-2026-11-12`, fresh (the 21.1.2 project of the same name was exported to a `.drp` and deleted first, so both runs start from this Mac's default project preset)
- Media (read-only; the default clips live on the other Mac, so the run sets `CF_SMOKE_HLG_CLIP` / `CF_SMOKE_SDR_CLIP`): HLG `~/Movies/content-factory/vienna-2026-07-31/raw/video-10044_singular_display.MOV` (iPhone HEVC HLG, 1376x1840, one stereo AAC track; ffprobe 120 fps, Resolve `FPS 30.0`, 5400 frames), SDR `DJI_20260731072656_0224_D.MP4` from the same folder (DJI HEVC 10-bit bt709, 3840x2160 landscape, 29.97 fps)
- Overlay for S9: `~/Movies/content-factory/smoke/overlay_test.mov`, rendered by `overlays/render.mjs --canvas 1080x1920` (ProRes 4444, 1080x1920, 30 fps, 90 frames, "SMOKE S9" place pill)
- Raw read-backs: `tests/smoke/out/*.json` (and `.log`, the printed output). The 21.1.2 run is commit `23c9d1f`, the 21.1.1 run is in `03cfe88`

All eleven tests PASS on 21.2.

| Test | 21.2 | 21.1.2.10 (same day, same Mac, same media) | Difference from 21.1.1.10 (2026-10-10) |
|---|---|---|---|
| S1 connect | PASS | PASS | Version only. |
| S2 project settings | PASS | PASS, identical | All accepted strings and the final state are the same. Intermediate read-backs differ because the starting project differs: this Mac's default preset is `davinciYRGB` with a 1920x1080 / 60 fps / HDR 1000 timeline, the other Mac's was already managed v2. Right after the switch to `davinciYRGBColorManagedv2` the project reads `colorSpaceTimeline='Rec.709 Gamma 2.4'`, `colorSpaceOutput='Same as Timeline'`, DRTs `'None'` (21.1.1: DWG/Intermediate, DRT `'DaVinci'`), and in separate mode the unset gamma keys read `''`. Not a version change. |
| S3 timeline + append | PASS | PASS, identical | Same rules (start 108000, absolute `recordFrame`, exclusive `endFrame`, `trackIndex=2` on V2). Durations differ only because the clips differ: 90 source frames of the 29.97 clip give 89 timeline frames (`src_end` 88), 120 frames of the 30 fps HLG clip give 119. The HLG clip has one stereo track, so a plain append made A1 only (21.1.1's spatial-audio iPhone clip made A1–A5). |
| S4 transitions | PASS | PASS, identical | None (clip names only). Same accepted/rejected names, same `category` + `alignment` requirement. |
| S5 Fusion Text+ | PASS | PASS | **`comp.SetInput('StyledText', ...)` now returns `True`** (21.1.1 and 21.1.2: `None`); the read-back is still `'SMOKE'`. The ripple insert on V1 (150 frames, shifts V1 and V2) is unchanged. |
| S6 clip color space | PASS | PASS, identical | None. Same auto-detected and accepted strings; `Input Gamma` and `Input LUT` are still not writable. The DJI clip auto-detects `'Rec.709 (Scene)'` like the iPhone SDR clip did. |
| S7 audio | PASS | PASS, identical | Same behaviour. The normalized `AudioVolume` values differ because the clips differ (e.g. BS.1770-4 at −14: +10.9 / +18.9 dB here, +12.4 / +20.5 dB on the iPhone clips). |
| S8 render | PASS | PASS | Only render times and job ids. Same 1-1-1 tagging, same rejection of `ColorSpaceTag='Rec.709-A'`, same pixels across tags. |
| S9 Remotion overlay | PASS | PASS (2nd attempt, with a 9:16 crop of the DJI clip as V1) | 21.1.1: SKIP (no overlay file). The overlay imports with `Alpha mode='Straight'`, `Input Color Space='Rec.709 (Scene)'`, lands on V2 at +15 (`CompositeMode` 0, opacity 100) and composites: the overlay changes 0.50 % of the pixels (its 0.50 % alpha coverage) and keeps 100 % of the V1 picture visible. The test now measures that against a second render with the overlay item disabled, so a landscape V1 (letterboxed, 31.66 % non-black) passes; see "Harness changes". |
| S10 markers | PASS | PASS, identical | Same frame bases and payload round-trip. The item-marker probe at 2000 no longer clamps because this clip has 6629 frames (21.1.1's had 1008); −5 is still clamped to 0. |
| S11 library assets | PASS | PASS (first run ever), identical | Not run on 21.1.1. Findings below. |

### S11 findings (21.1.2 and 21.2 agree)

| Assumption in `docs/resolve-rules.md` | Holds? | What the API does |
|---|---|---|
| Positive `Tilt` moves the image up (`cf.assets.TILT_SIGN = 1`) | Yes | `tilt_up_positive = True`. |
| `Tilt` is in timeline pixels like `Pan` | **No, and neither is `Pan`** (probe on the S11 timeline, 21.2; general rule from the rerun below) | On the 2160x3840 timeline Pan ±480 moves the 512x512 disc exactly ±480 px, but Tilt 120 / 480 / −480 moves it 67.5 / 270 / −270 px up. The rerun with tall and wide sources and a 3840x2160 timeline gives the general rule: **one Pan unit is fitted_w / W px and one Tilt unit fitted_h / H px**, where fitted = the file size × the scaleToFit base scale; zoom does not change the Tilt unit (Pan measured at one zoom). `cf.assets.transform` now converts through `cf.assets.offset_units`. |
| scaleToFit scales a small item up like a large one (`cf.reframe.base_scale`) | Yes | The 512x512 disc at `ZoomX 0.4444` measures 960 px (expected 959.9 if upscaled), base scale 4.2192 = 2160/512. |
| A still appended with `endFrame` N lasts N frames | **No** | A png has `Frames 1`, `Duration 00:00:00:01`; appended with `endFrame` 45 it lasted **150 frames** (5 s, the default still duration), ignoring `endFrame`. The 200-frame append at +150 overlapped the first and read back 250..300. Fixed in `cf.build`: each picture cue is appended alone and a still is trimmed right after with `ResolveDriver.trim_item_end_verified` (rerun below). |
| An mp3 reads at the project frame rate like a WAV | Yes | mp3 clip `FPS 30.0`, `Frames ''`, `Duration 00:00:00:13`; appended with `endFrame` 12 on A3 at +15 it reads 108015..108027. |
| `AudioVolume` range −100…+30 dB | Yes | −7.3, +12, +20 read back exactly; +31 returns `True` and reads **30.0** (clamped silently). |
| A VP9 `.webm` with alpha is never placed | Yes, keep it | It imports (`Video Codec 'VP9'`, `Alpha mode 'Premultiplied'`, 60 frames), but the alpha is lost: the still shows a full 2160x2160 red square and the transparent corner reads `[255, 0, 0]`. |
| A meme mp4 with sound as a picture + sound append | Yes | Video 60 frames on V4, audio on A3 only; the audio track count stays 3 (no spill). |

### S11 rerun after the Pan/Tilt and still fixes (21.2.0.6, 2026-11-12)

PASS with holds 1, 2, 3, `4_png_trim`, 6 and `7_transform_lands`. Raw values: `units_portrait`, `units_landscape`, `png_offsets`, `png_trim_render`, `transform_lands` in `tests/smoke/out/S11_library_assets.json`.

Px moved per unit (Pan 480 / Tilt 480 from a reference shot; the same at ZoomX 0.4444 and 1.0, Pan measured at 0.4444):

| Timeline | Source | Fitted at ZoomX 1 | Tilt px/unit (fitted_h / H) | Pan px/unit (fitted_w / W) |
|---|---|---|---|---|
| 2160x3840 | 512x512 disc | 2160x2160 | 0.5625 | 1.0 |
| 2160x3840 | 512x1024 ellipse | 1920x3840 | 1.0 | 0.8896 (0.8889) |
| 2160x3840 | 1024x512 ellipse | 2160x1080 | 0.2812 (0.28125) | 1.0 |
| 3840x2160 | 512x512 disc | 2160x2160 | 1.0 | 0.5625 |
| 3840x2160 | 1024x512 ellipse | 3840x1920 | 0.8896 (0.8889) | 1.0 |
| 3840x2160 | 512x1024 ellipse | 1080x2160 | 1.0 | 0.2812 (0.28125) |

`7_transform_lands`: each source placed with the `cf.assets.transform` values of a `style.json` pos box (ZoomGang, ZoomX, ZoomY, Pan, Tilt read back), centroid of the red pixels in a fresh still:

| Timeline | Source | pos | ZoomX | Pan | Tilt | Expected centroid | Measured | Size (expected) |
|---|---|---|---|---|---|---|---|---|
| 2160x3840 | 512x512 | center | 0.4444 | 0.0 | 213.3 | 1079.5, 1799.5 | 1079.5, 1799.5 | 960x960 (960x960) |
| 2160x3840 | 512x1024 | bottom-left | 0.2083 | −472.5 | −160.0 | 659.5, 2079.5 | 659.5, 2079.5 | 400x800 (400x800) |
| 2160x3840 | 512x1024 | top-right | 0.2083 | 472.5 | 940.0 | 1499.5, 979.5 | 1499.5, 979.5 | 400x800 (400x800) |
| 2160x3840 | 1024x512 | top | 0.463 | 0.0 | 3342.2 | 1079.5, 979.5 | 1079.5, 979.5 | 1000x500 (1000x500) |
| 2160x3840 | 1280x720 | center | 0.463 | 0.0 | 379.3 | 1079.5, 1799.5 | 1079.5, 1799.5 | 1000x562 (1000x562.5) |
| 3840x2160 | 512x512 | bottom-left | 0.3704 | −2311.1 | −400.0 | 619.5, 1479.5 | 619.5, 1479.5 | 800x800 (800x800) |
| 3840x2160 | 512x1024 | top-right | 0.3704 | 4622.2 | 540.0 | 3219.5, 539.5 | 3219.5, 539.5 | 400x800 (400x800) |
| 3840x2160 | 1024x512 | top | 0.2604 | 0.0 | 607.5 | 1919.5, 539.5 | 1919.5, 539.5 | 1000x500 (1000x500) |

Still trim (`4_png_trim`): a png appended with `endFrame` 45 at +100 reads 108100..108250 (duration 150, left offset 108000, right offset 1691851); `ResolveDriver.trim_item_end_verified(item, 108145)` calls `SetRightOffset(1691956)` and reads 108100..108145, duration 45. The render shows the png on frame 108144 and not on 108145. A png appended with `endFrame` 200 also lasts 150 frames. `Tilt 213.3` reads back `213.3`. No project setting holds the still duration (keys with `still` or `duration`: only gallery-still naming, caption and playout keys).

## 21.2 scripting API changes (CHANGELOG, "Last Updated: 4 Nov 2026")

Added in 21.2 (over 21.1.2):

- Extras Download Manager: `resolve.GetExtrasPackages`, `InstallExtrasPackage`, `UninstallExtrasPackage`.
- Export thumbnails: `Timeline.ExportThumbnails`, `TimelineItem.ExportThumbnails`, `MediaPoolItem.ExportThumbnails`, `PhotoAlbum.ExportThumbnails([frames], {exportThumbnailsOptions})`, a labelled grid to a file or an encoded string.
- Export frame: `exportFrameOptions` gain a normalized region of interest (`roiX`, `roiY`, `roiWidth`, `roiHeight`), `maxDimension` and JPEG quality.
- Auto color: `TimelineItem` / `PhotoAlbumItem` `ApplyAutoColor`, `Get/SetAutoColorEnabled`, `ClearAutoColor`.
- Grade inspection: `TimelineItem.GetCDL(nodeIndex)`, `PhotoAlbumItem.GetCDL`, `Graph.GetNodeEnabled`. Probe on 21.2: `GetCDL(1)` returns `{'NodeIndex': 1, 'Slope': '1.000000 1.000000 1.000000', 'Offset': ..., 'Power': ..., 'Saturation': 1.0}` and reads back a `SetCDL` exactly (Saturation as a float32, `0.800000011920929`); `GetNodeEnabled(1)` is `True`.
- Project settings: `timelinePlaybackFrameRate` can be set with `SetSetting(s)`, and setting `timelineFrameRate` also sets it (as the Project Settings UI does). Not exercised by the smoke tests.
- Updated Fusion tool reference in `Developer/Fusion/` (`FusionTools.md`, `FusionToolReference.md`).

Nothing is listed as removed or changed in behaviour. The one behaviour change the smoke tests saw is S5's `SetInput` return value.

## Harness changes in this run

- `tests/smoke/_common.py`: `CF_SMOKE_HLG_CLIP` / `CF_SMOKE_SDR_CLIP` override the clips (defaults unchanged); the JSON is written as UTF-8 (S10's non-ASCII payload crashed under an ASCII locale). Run with `PYTHONUTF8=1` too, so the printed log does not hit the same error.
- `tests/smoke/S09_remotion_overlay.py`: the old check (`> 50 %` of the frame non-black) assumed a portrait V1 and failed on a letterboxed landscape clip (31.66 %) although the overlay composited correctly. It now renders the frame twice, with the overlay item on and off (`SetClipEnabled`, read back with `GetClipEnabled`), and passes when the overlay changes some pixels, the V1 picture covers more than 20 % of the frame, and at least 90 % of the V1 picture's non-black pixels stay non-black under the overlay. It first used `Timeline.SetTrackEnable('video', 2, False)`: on the Deliver page (where the render switches the UI) that returns `True` and `GetIsTrackEnabled` still reads `True`, so both renders were identical. On the Edit page it works. The JSON records both (`deliver_page_track_disable`, `overlay_disable`).

## Run on 21.1.1 (2026-10-10, other Mac)

- Resolve: DaVinci Resolve Studio `21.1.1.10` (`GetVersion()` = `[21, 1, 1, 10, '']`), macOS 26.6.2
- Client: repo `.venv`, Python 3.12.15
- Project: `smoke-2026-10-10`
- Media: `IMG_0332.MOV` (iPhone HEVC 10-bit HLG, 1080x1920 after rotation, 60 fps), `IMG_1621.mov` (iPhone HEVC SDR, 2160x3840 after rotation, 30 fps)

| Test | Result | What the API actually does |
|---|---|---|
| S1 connect | PASS | `GetVersionString()` = `21.1.1.10`, `GetProductName()` = `DaVinci Resolve Studio`, `IsStudio()` = True. Connected on the first try about 5 s after `open -a "DaVinci Resolve"`. The process is named `Resolve`, so `pgrep -x "DaVinci Resolve"` finds nothing. |
| S2 project settings | PASS | `colorScienceMode=davinciYRGBColorManagedv2`, `isAutoColorManage=0`, `timelineWorkingLuminanceMode=SDR 100`. With `separateColorSpaceAndGamma=0`: `colorSpaceTimeline='DaVinci WG/Intermediate'`, `colorSpaceOutput='Rec.709 Gamma 2.4'`. With `=1`: `colorSpaceTimeline='DaVinci WG'` + `colorSpaceTimelineGamma='DaVinci Intermediate'`, `colorSpaceOutput='Rec.709'` + `colorSpaceOutputGamma='Gamma 2.4'`. `inputDRT`/`outputDRT` = `'DaVinci'` accepted. Unknown values return False and leave the old value. |
| S3 timeline + append | PASS | Project-level `timelineResolutionWidth/Height=1080/1920` and `timelineFrameRate='30'` work while the project has no timelines. Per-timeline `useCustomSettings='1'` + res/fps also read back correctly. Timeline starts at frame `108000` (`01:00:00:00`). `recordFrame` is absolute (108000 + offset). `trackIndex=2` lands on V2 (the track must exist, so call `AddTrack('video')` first). **`endFrame` is exclusive**: source 0..89 gives duration 89. Source frames are in the clip's own fps: 120 source frames of the 60 fps clip become 59 timeline frames. |
| S4 transitions | PASS (with retry) | A transition item comes back only when **both `category: 'simple'` and `alignment`** are passed. Type only, type+alignment, and type+category without alignment all return `None`. Accepted names (case-sensitive): `Cross Dissolve`, `Dip To Color Dissolve`, `Smooth Cut`, `Additive Dissolve`, `Blur Dissolve`, `Non-Additive Dissolve`, `Edge Wipe`, `Push`, `Slide`, `Center Wipe`, `Cross Iris`, `Box`. Rejected: `Fade`, `Dip to Color Dissolve` (lower-case "to"), `Zoom`. `alignment='center', duration=10` on a cut at F gives a transition spanning F-5..F+5, and clip positions do not move. Without `duration`, `left` alignment filled the whole 30-frame clip. `position='start', alignment='right'` on the first clip works (head fade). Categories `fusion`/`ofx` did not find these names. |
| S5 Fusion Text+ | PASS (but unusable for placement) | `InsertFusionTitleIntoTimeline('Text+')` **ripple-inserts on V1 at the playhead**: it splits the V1 clip under the playhead, adds a 150-frame (5 s) title and pushes **every later item on V1 and V2** right by 150 frames. With V1 locked it returns `None`. With V1 disabled it still lands on V1. `GetFusionCompByIndex(1)` works without opening the Fusion page. `comp.GetToolList(False, 'TextPlus')` returns 1 tool. `StyledText` defaults to `'Custom Title'`. `SetInput('StyledText','SMOKE')` returns `None` but the read-back is `'SMOKE'`. `ExportCurrentFrameAsStill` returned True from the Edit page. A 1-frame PNG render shows the text (0.17 % of pixels change between title enabled and disabled). |
| S6 clip color space | PASS (partial) | Auto-detected on import: HLG clip `'Rec.2100 HLG'`, SDR iPhone clip `'Rec.709 (Scene)'`. Accepted `Input Color Space` (combined mode): `Rec.2100 HLG`, `Rec.2100 HLG (Scene)`, `Rec.2020 HLG ARIB STD-B67`, `Apple Log`, `Rec.709 Gamma 2.4`, `Rec.709-A`, `Rec.709 (Scene)`, `sRGB`. Rejected: `Rec.2020 HLG`, `Rec.709`. **`Input Gamma` is not writable**: every value returns False, including after a retry with a separate-mode color space set. **`Input LUT` is not writable**: relative and absolute paths both return False, also after `RefreshLUTList()`. In separate mode, writing `Input Color Space='Rec.2020'` returns True but reads back `'Rec.2020 (Scene)'`, and writing `'Rec.2020 (Scene)'` returns False. |
| S7 audio | PASS | `SetProperties({'AudioVolume': -20.0})` on the A1 item reads back `-20.0`. The deprecated `SetProperty('AudioVolume', -12.0)` also works. The video item has no `AudioVolume` key (`SetProperties` returns False), so use the linked audio item (`GetLinkedItems()` or `GetItemListInTrack('audio', n)`). `SetFades({'FadeIn':15,'FadeOut':20})` on audio reads back exactly, and on video too. `GetNormalizeAudioModes()` returns 14 modes (`Sample Peak Program`, `True Peak`, `ITU-R BS.1770-1`, `ITU-R BS.1770-4`, `ATSC A/85`, `EBU R128`, …, `YouTube`). `NormalizeAudioLevel` returns True and **writes the result into `AudioVolume`**: BS.1770-4 at -14 LKFS set +12.4 dB and +20.5 dB on two quiet clips. The relative mode keeps the offset between clips. |
| S8 render | PASS | `SetCurrentRenderFormatAndCodec('mp4','H264')` OK. 1080x1920 30 fps, 90 frames, 2–3 s per render. `ColorSpaceTag='Rec.709'` + `GammaTag='Rec.709-A'` gives `bt709/bt709/bt709` (1-1-1), `yuv420p`, `tv` range, H.264 High, AAC 48 kHz stereo. `Rec.709`+`Rec.709` also gives 1-1-1. `Same as Project` and `Gamma 2.4` leave **color_transfer untagged**. `ColorSpaceTag='Rec.709-A'` is rejected (SetRenderSettings returns False). The decoded pixels are bit-identical across all tag choices, so the tags change only metadata. Unknown keys or values make SetRenderSettings return False. |
| S9 Remotion overlay | SKIP | `~/Movies/content-factory/smoke/overlay_test.mov` did not exist yet. |
| S10 markers | PASS | `AddMarker(frame, color, name, note, duration, customData)` with a JSON string (incl. non-ASCII) round-trips exactly on the timeline and on the item. `GetMarkerByCustomData`, `UpdateMarkerCustomData` and `GetMarkerCustomData` work. **Timeline marker frames are offsets from the timeline start** (45 means 01:00:01:15). An absolute frame (108060) is accepted silently and lands an hour later; 5000 on a 90-frame timeline is also accepted. **TimelineItem marker frames are source-media frames**: values outside the media are clamped to `[0, 1007]` for a 1008-frame clip, not to the item. Item markers do not appear on the MediaPoolItem. |
| S11 library assets | NOT RUN | First run on 21.1.2 (above). |

## Discovered strings (unchanged on 21.2)

- Project color (combined): `colorSpaceTimeline='DaVinci WG/Intermediate'`, `colorSpaceOutput='Rec.709 Gamma 2.4'`, `inputDRT='DaVinci'`, `outputDRT='DaVinci'`.
- Project color (separate): `'DaVinci WG'` + `'DaVinci Intermediate'`, `'Rec.709'` + `'Gamma 2.4'`.
- Clip `Input Color Space`: iPhone HLG `'Rec.2100 HLG'` (auto-detected; `'Rec.2100 HLG (Scene)'` and `'Rec.2020 HLG ARIB STD-B67'` also accepted), iPhone SDR and DJI `'Rec.709 (Scene)'` (auto-detected; `'Rec.709 Gamma 2.4'` and `'Rec.709-A'` accepted), `'Apple Log'` accepted.
- Transitions: `{'type': 'Cross Dissolve', 'category': 'simple', 'position': 'end', 'alignment': 'center', 'duration': N}`. Accepted names are listed under S4.
- Render: `SetCurrentRenderFormatAndCodec('mp4', 'H264')`, `{'ColorSpaceTag': 'Rec.709', 'GammaTag': 'Rec.709-A', 'FormatWidth': 1080, 'FormatHeight': 1920}`. mp4 codecs: `H264`, `H265`, `APVYUV422_10`. Alpha-capable mov codec: `ProRes4444`.
- Normalize modes: see S7. The default is `Sample Peak Program`.

## Surprises

1. **The canonical `MediaPool.ImportMedia([{'FilePath': p}])` returns `None`** for plain movie files, even though the README documents it. The deprecated `ImportMedia([path])` works, and so does `MediaStorage.AddItemListToMediaPool([{'media': p}])`. The driver uses the latter.
2. The 21.1 canonical calls are `GetSettings`/`SetSettings({k: v})`, `GetProperties`/`SetProperties({k: v})` and `GetClipProperty()` (a dict). `GetSetting`/`SetSetting`/`SetProperty`/`GetProperty` are deprecated but still work.
3. `AddTransition` needs `category` **and** `alignment`. The research said only `alignment` mattered; that alone still returns `None`.
4. A Fusion title is a ripple insert on V1 at the playhead (5 s) that also shifts V2. It cannot be targeted at V2, and locking V1 makes it fail.
5. `endFrame` in `AppendClipInfo` is exclusive (duration = endFrame − startFrame, in source frames).
6. The iPhone HLG clip (spatial audio) brings **5 audio tracks**: a plain append grew the timeline from A1 to A5. Overlay and B-roll appends need `mediaType: 1`.
7. `useCustomSettings='1'` snapshots the project color settings into the timeline. Later project-level color changes do **not** reach that timeline (checked with `outputDRT`).
8. `SetCurrentRenderMode()` also switches the UI to the Deliver page, not only `GetCurrentRenderMode()`.
9. `Input Gamma` and `Input LUT` are listed in the stub's ClipProperties but cannot be written. After a separate-mode round trip, `Input Gamma` reads stale values in combined mode, so read only `Input Color Space`.
10. `NormalizeAudioLevel` sets `AudioVolume`, so a manual `AudioVolume` written before it is overwritten.
11. Marker frame bases differ: timeline markers use offsets from the timeline start, item markers use source frames, and neither validates range.
12. `timelineWorkingLuminanceMode='SDR 100'` leaves `timelineWorkingLuminance` reading `'1000'`.
13. `SetSettings` returns a plain `False` on a bad key or value. The "error message listing the keys" from the README never reaches the Python caller.
14. (21.1.2 / 21.2) `Pan` and `Tilt` are not in timeline pixels: one Pan unit moves the image fitted_w / W px and one Tilt unit fitted_h / H px (fitted = file size × the scaleToFit base scale), so a square file on 9:16 moves 1 px per Pan unit and 0.5625 px per Tilt unit, and the unit depends on the source shape and the canvas; the Tilt unit is the same at ZoomX 0.4444 and 1.0 (Pan measured at 0.4444 only).
15. (21.1.2 / 21.2) A png still appended with `endFrame` N lasts the default 150 frames, not N.
16. (21.2) `Timeline.SetTrackEnable` on the Deliver page returns `True` and changes nothing; `TimelineItem.SetClipEnabled` works on any page.

## Impact on build-reel

Nothing changes for the main timeline on 21.2. Asset cues needed two fixes, both done (S11 rerun above):

- Done: `cf.assets.transform` converts the pos box offset through `cf.assets.offset_units` (Pan and Tilt both change: one unit is fitted_w / W and fitted_h / H px); a picture cue on a timeline that is not `scaleToFit` fails the build.
- Done: each picture cue is appended alone, and a png still is trimmed to its planned duration right after its append with `ResolveDriver.trim_item_end_verified`, read back; `laid_end` and `trimmed` go into the build report.

The rest still holds:

- Import through `MediaStorage.AddItemListToMediaPool` (driver `import_media`).
- Set project resolution, fps and color **before** creating the timeline. Use custom timeline settings only if needed, and never change project color afterwards.
- Use `endFrame` as exclusive. Convert cuts to source frames at the clip's own fps.
- Append video with `mediaType: 1` and place audio explicitly, so iPhone spatial-audio clips do not spill onto A2–A5.
- Pass `category: 'simple'` + `alignment` in every `AddTransition`.
- Overlays: Remotion ProRes 4444 on V2/V3 composites with its alpha (S9). Fusion titles via API are out, because of the ripple on V1.
- Color: tag clips with combined `Input Color Space` strings (above). D-Log M needs a LUT on a node (`Graph.SetLUT`), since `Input LUT` cannot be written.
- Render with `ColorSpaceTag='Rec.709'`, `GammaTag='Rec.709-A'` and verify 1-1-1 with ffprobe.
