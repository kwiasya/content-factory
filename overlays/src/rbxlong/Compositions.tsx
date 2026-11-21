import { useEffect, useState } from "react";
import { AbsoluteFill, Composition, Img, staticFile, useCurrentFrame, useDelayRender } from "remotion";
import style from "../../../formats/roblox-family-long/style.json";
import family from "../../../formats/roblox-family/style.json";
import { loadFonts } from "../rbxshort/fonts";
import { DayNight, PhoneScreen, ShatterCard, TimeCard } from "../rbxshort/inserts";
import type { Insert } from "../rbxshort/types";

type Card = { text: string; at: number; frames: number };
type Props = {
  total_frames: number;
  frame_ext: string;
  fps: number;
  cards: Card[];
  inserts: Insert[];
  staged: boolean;
};

const { canvas, chapter_card: card, fonts } = style;
const cardFont = fonts[card.font as "card"];
const emojiFont = fonts[card.emoji_font as "emoji"];
const frameAsset = (frame: number, ext: string) => `frames/${frame}${ext}`;

const ChapterCard = ({ text }: { text: string }) => {
  const content = text.trim();
  const emoji = card.emoji.find((glyph) => content.endsWith(glyph));
  return (
    <div style={{
      position: "absolute", left: "5%", top: "6%", maxWidth: "90%",
      fontFamily: `"${cardFont.family}", "${emojiFont.family}", sans-serif`, fontSize: family.title.size,
      fontWeight: cardFont.weight, lineHeight: family.title.line_height, overflowWrap: "anywhere",
      color: family.title.fill, WebkitTextStroke: `${family.title.outline_px}px ${family.title.outline}`,
      paintOrder: "stroke fill",
    }}>
      {emoji ? content.slice(0, -emoji.length) : content}
      {emoji && <span style={{ fontFamily: `"${emojiFont.family}"`, WebkitTextStroke: 0 }}>{emoji}</span>}
    </div>
  );
};

const PictureInsert = ({ insert, frame, ext }: { insert: Insert; frame: number; ext: string }) => {
  const offset = frame - insert.at;
  switch (insert.type) {
    case "shatter_card":
      return <ShatterCard source={frameAsset(insert.at, ext)} offset={offset} frames={insert.frames} />;
    case "time_card":
      return <TimeCard text={insert.text} />;
    case "phone_screen":
    case "day_night": {
      // The shared inserts are authored for the Short's picture window. Fit the phone
      // vertically; span the landscape width with the wipe so the light cut is covered.
      const scaleY = canvas.height / family.layout.picture.h;
      const scaleX = insert.type === "day_night" ? canvas.width / family.layout.picture.w : scaleY;
      return (
        <div style={{
          position: "absolute", width: canvas.width / scaleX, height: family.layout.picture.h,
          transformOrigin: "top left", transform: `scale(${scaleX}, ${scaleY})`,
        }}>
          {insert.type === "phone_screen" ? <PhoneScreen {...insert} />
            : <DayNight offset={offset} frames={insert.frames} />}
        </div>
      );
    }
  }
};

const RbxLong = ({ cards, inserts, frame_ext, staged }: Props) => {
  const frame = useCurrentFrame();
  const { delayRender, continueRender, cancelRender } = useDelayRender();
  const [handle] = useState(() => delayRender("Load chapter card fonts"));
  useEffect(() => {
    loadFonts(staged).then(() => continueRender(handle)).catch(cancelRender);
  }, [staged, handle, continueRender, cancelRender]);
  const visible = ({ at, frames }: { at: number; frames: number }) => at <= frame && frame < at + frames;

  return (
    <AbsoluteFill style={{ background: family.layout.background }}>
      {staged && <Img src={staticFile(frameAsset(frame, frame_ext))} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
      {inserts.filter(visible).map((insert, i) => <PictureInsert key={i} insert={insert} frame={frame} ext={frame_ext} />)}
      {cards.filter(visible).map((c) => <ChapterCard key={c.at} text={c.text} />)}
    </AbsoluteFill>
  );
};

const preview: Props = {
  total_frames: 90, frame_ext: ".webp", fps: canvas.fps, cards: [{ text: "Keep Away 💀", at: 15, frames: card.frames }],
  inserts: [], staged: false,
};

export const RbxLongCompositions = () => (
  <Composition id="RbxLong" component={RbxLong} defaultProps={preview}
    width={canvas.width} height={canvas.height} fps={canvas.fps} durationInFrames={preview.total_frames}
    calculateMetadata={({ props }) => ({ durationInFrames: props.total_frames, fps: props.fps })}
  />
);
