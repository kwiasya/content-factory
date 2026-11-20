# cf.rbx: Roblox family episode schema

`cf-rbx-episode/1` is the shot list of one Video of the Roblox family Format (`formats/roblox-family/`): which room, which camera, who stands where, which action clip or pose each character plays, which face decal they wear on which frame, and what props, 2D inserts and sound hints the shot carries. video-writer writes it, video-motion locks the cut list in it, and every later lane reads it. Series rules: `formats/roblox-family/STYLE.md`.

The frozen names (roles, skeleton, face keys, sets and rooms, cameras, impulses, inserts, sound kinds) live in one place, `src/cf/rbx/episode.py`; every lane imports them from there. This page lists them for reading, and `tests/rbx/test_episode.py` fails when the two drift apart. Adding a name is a change to `episode.py`, this page and the lane that draws it, in one commit.

## Where it lives

`~/Movies/content-factory/videos/<slug>/episode.json`; the Video folder holds data and renders only, never code. A sample built on the episode 1 premise: `formats/roblox-family/samples/episode.sample.json`.

## CLI

```
python -m cf.rbx validate <episode.json | video folder>
```

Prints one line per problem, then `- WARN` lines, then `N problems, M warnings`. Exit 0 when there are no problems (warnings allowed), 1 with problems, 2 when the file cannot be read (missing, not JSON, not an object, or a folder without `episode.json`). Every message starts with where it is, for example `shots[3] s04 cast[1] big_bro faces[0]: the first face key must be at frame 0, got 6`.

## Conventions

- Time is whole frames at the episode `fps`. A shot's own frames count from 0; every `at` is a frame offset inside its shot, so `0 <= at < frames`.
- Ids (shot ids, clip and pose ids, marks, prop ids) are lowercase: `a-z`, `0-9`, `_` and `-`, starting with a letter or digit.
- Every object rejects fields it does not know, so a typo is a problem, not a silent default.
- Positions: `mark` names a floor anchor that the house lane defines per room; `pos` is `[x, y]` in metres on the room floor, in the room's own coordinates. Exactly one of the two.

## Episode

| Field | Required | Value |
|---|---|---|
| `schema` | yes | `"cf-rbx-episode/1"` |
| `series` | yes | `roblox-family` |
| `title` | yes | the one-line burned title, e.g. `"POV: lil bro hides the last burger from big bro 💀"` |
| `fps` | yes | `30` or `60` (60 is the look preset flag) |
| `layout` | yes | `letterbox`: black title band, picture window, black band with the watermark slot (`formats/roblox-family/style.json`) |
| `shots` | yes | non-empty list of shots, in cut order |
| `notes` | no | free text |

`title` is a problem when it is empty or holds a line break (the title band wraps it to at most two rows). It warns when it does not open with `POV: ` or `When `, or does not end with 💀 or 😭.

## Shot

| Field | Required | Value |
|---|---|---|
| `id` | yes | unique id, e.g. `s01` |
| `set` | yes | a set id (below) |
| `room` | yes | a room of that set |
| `camera` | yes | a camera preset (below); the camera is locked for the whole shot |
| `frames` | yes | length in frames, whole number > 0 |
| `cast` | yes | list of cast entries (may be empty: an insert-only shot) |
| `impulse` | no | the shot's one camera impulse: `{kind, at}`, `kind` one of `shake`, `snap_zoom` |
| `props` | no | list of props |
| `inserts` | no | list of 2D inserts |
| `sound` | no | list of sound hints for video-sound |
| `notes` | no | free text: the beat, the gag, what the cut is on |

Sets and rooms:

| Set | Rooms |
|---|---|
| `house` | `living_room`, `kitchen`, `bedroom`, `bathroom`, `hallway`, `yard` |

Camera presets (framing is the look lane's preset; the shot only names it):

| Preset | Shot |
|---|---|
| `wide` | the room with everyone in it, eye level |
| `floor` | lens at floor level, looking along the floor or up |
| `face_xcu` | extreme close-up of one face; frame 0 of an episode opens on it, in motion |
| `ots` | over the shoulder of one character onto another |
| `pov_hands` | first person: the character's own hands in the lower frame |
| `doorway` | from inside the room onto its door, for entrances and reveals |

## Cast entry

| Field | Required | Value |
|---|---|---|
| `role` | yes | a role (below), at most once per shot |
| `clip` / `pose` | exactly one | an action clip id or a held pose id from the action library |
| `faces` | family roles | list of face keys `{key, at}` (below); guests may omit it and keep their model's own face |
| `mark` / `pos` | exactly one | where the character stands |
| `facing` | no | degrees in `[0, 360)`, the room's own bearing |
| `notes` | no | free text |

Roles. Family (the shared Bacon Hair body, told apart by costume texture, hair and scale): `big_bro`, `lil_bro`, `mom`, `dad`, `grandma`. Guests (their own models): `noob`, `c00lkid`, `roblox_guest`.

Face keys: `faces` is a list of `{key, at}` with `at` strictly increasing; the first one is at frame 0. A key holds until the next one: decals switch on the frame, never blend. The library has 30 keys; the 16 marked * are the ones episode 1 needs and are drawn first.

`neutral`*, `smile`*, `grin_smug`*, `side_eye`*, `suspicious`*, `shocked`*, `scream`*, `cry`*, `angry`*, `furious`*, `nervous_sweat`*, `evil_grin`*, `void_eyes`*, `drool`*, `chewing`*, `begging`*, `smirk`, `sob`, `laugh`, `wink`, `sleepy`, `sleeping`, `pain`, `disgust`, `confused`, `proud`, `love`, `sick`, `dizzy`, `blank`

## Skeleton

The family roles share one body, `~/Downloads/roblox-bacon-hair.glb` (Sketchfab, CC-BY-4.0), skeleton name `bacon_hair`. Bones carry the plain Mixamo names, so Mixamo action clips bind without a retarget map; the glb's own joint names add Sketchfab suffixes, and the rig lane renames them on import (`BONES` in `episode.py` maps each Mixamo name to its glb joint). The glb also carries two helper roots, `GLTF_created_0_rootJoint` and `_rootJoint_5`, above `mixamorig:Hips`, and one embedded animation, `mixamo.com`.

| Bone | glb joint |
|---|---|
| `mixamorig:Hips` | `mixamorig:Hips_01_20` |
| `mixamorig:Spine` | `mixamorig:Spine_02_21` |
| `mixamorig:Spine1` | `mixamorig:Spine1_03_22` |
| `mixamorig:Spine2` | `mixamorig:Spine2_04_23` |
| `mixamorig:Neck` | `mixamorig:Neck_05_24` |
| `mixamorig:Head` | `mixamorig:Head_06_25` |
| `mixamorig:HeadTop_End` | `mixamorig:HeadTop_End_07_26` |
| `mixamorig:LeftShoulder` | `mixamorig:LeftShoulder_08_27` |
| `mixamorig:LeftArm` | `mixamorig:LeftArm_09_28` |
| `mixamorig:LeftForeArm` | `mixamorig:LeftForeArm_010_29` |
| `mixamorig:LeftHand` | `mixamorig:LeftHand_011_30` |
| `mixamorig:LeftHandIndex1` | `mixamorig:LeftHandIndex1_012_31` |
| `mixamorig:LeftHandIndex2` | `mixamorig:LeftHandIndex2_013_32` |
| `mixamorig:LeftHandIndex3` | `mixamorig:LeftHandIndex3_014_33` |
| `mixamorig:LeftHandIndex4` | `mixamorig:LeftHandIndex4_015_34` |
| `mixamorig:RightShoulder` | `mixamorig:RightShoulder_016_35` |
| `mixamorig:RightArm` | `mixamorig:RightArm_017_36` |
| `mixamorig:RightForeArm` | `mixamorig:RightForeArm_018_37` |
| `mixamorig:RightHand` | `mixamorig:RightHand_019_38` |
| `mixamorig:RightHandIndex1` | `mixamorig:RightHandIndex1_020_39` |
| `mixamorig:RightHandIndex2` | `mixamorig:RightHandIndex2_021_40` |
| `mixamorig:RightHandIndex3` | `mixamorig:RightHandIndex3_022_41` |
| `mixamorig:RightHandIndex4` | `mixamorig:RightHandIndex4_00_42` |
| `mixamorig:LeftUpLeg` | `mixamorig:LeftUpLeg_023_43` |
| `mixamorig:LeftLeg` | `mixamorig:LeftLeg_024_44` |
| `mixamorig:LeftFoot` | `mixamorig:LeftFoot_025_45` |
| `mixamorig:LeftToeBase` | `mixamorig:LeftToeBase_026_46` |
| `mixamorig:LeftToe_End` | `mixamorig:LeftToe_End_027_47` |
| `mixamorig:RightUpLeg` | `mixamorig:RightUpLeg_028_48` |
| `mixamorig:RightLeg` | `mixamorig:RightLeg_029_49` |
| `mixamorig:RightFoot` | `mixamorig:RightFoot_030_50` |
| `mixamorig:RightToeBase` | `mixamorig:RightToeBase_031_51` |
| `mixamorig:RightToe_End` | `mixamorig:RightToe_End_032_52` |

## Prop

| Field | Required | Value |
|---|---|---|
| `id` | yes | prop id from the house or cast library, unique in the shot (e.g. `burger`) |
| `mark` / `pos` / `held_by` | exactly one | where it is: a floor or furniture anchor, a floor position, or the role holding it (that role must be in the shot's cast) |
| `notes` | no | free text |

## Insert

A 2D layer the title-and-inserts lane draws over the picture window.

| Field | Required | Value |
|---|---|---|
| `type` | yes | `phone_screen`, `shatter_card`, `day_night`, `time_card` |
| `at` | yes | first frame in the shot |
| `frames` | yes | length; `at + frames` stays inside the shot |
| `text` | `time_card` | the card's words (e.g. `5 minutes later`); also allowed on `phone_screen`, nowhere else |
| `notes` | no | free text |

- `phone_screen`: a phone UI filling the window (chat, app, call), optional `text` for the one line it shows.
- `shatter_card`: the frame freezes and shatters into shards.
- `day_night`: clouds sweep across and the window comes back in the other time of day.
- `time_card`: a "some time later" card in the cartoon time-card style.

## Sound hint

A hint for video-sound, not a mix: video-sound places the actual bed, hits and interjections after the cut list is locked.

| Field | Required | Value |
|---|---|---|
| `kind` | yes | `bed` (the music bed changes here), `hit` (a hit on a cut or action), `interjection` (a character's wordless sound), `stinger` (a karma or reveal sting) |
| `at` | yes | frame in the shot |
| `role` | interjection only | who makes the sound; must be in the shot's cast |
| `hint` | no | free text, e.g. `"vine boom"`, `"nooo"` |

## Pacing warnings

Measured on the whole episode at its `fps`; they warn, they do not fail: total length outside 38–45 s, median shot length outside 1.2–1.8 s, and a first shot whose camera is not `face_xcu`.
