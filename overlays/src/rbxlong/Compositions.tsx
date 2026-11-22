import { useEffect, useState } from "react";
import { AbsoluteFill, Composition, Img, staticFile, useCurrentFrame, useDelayRender } from "remotion";
import style from "../../../formats/roblox-family-long/style.json";
import family from "../../../formats/roblox-family/style.json";
import { loadFonts } from "../rbxshort/fonts";
import { DayNight, PhoneScreen, ShatterCard, TimeCard } from "../rbxshort/inserts";
import type { Insert } from "../rbxshort/types";

type Card = { text: string; at: number; frames: number };
type PovCardSpan = Card & { still: number };
type Props = {
  total_frames: number;
  frame_ext: string;
  fps: number;
  cards: Card[];
  pov_cards?: PovCardSpan[];
  inserts: Insert[];
  staged: boolean;
};

const { canvas, chapter_card: card, pov_card: pov, fonts } = style;
const cardFont = fonts[card.font as "card"];
const emojiFont = fonts[card.emoji_font as "emoji"];
const frameAsset = (frame: number, ext: string) => `frames/${frame}${ext}`;

const ChapterCard = ({ text }: { text: string }) => {
  const content = text.trim();
  const emoji = card.emoji.find((glyph) => content.endsWith(glyph));
  return (
    <div style={{
      position: "absolute", left: card.x, top: card.y, width: canvas.width, boxSizing: "border-box",
      transform: `translate(${-100 * card.anchor.x}%, ${-100 * card.anchor.y}%)`,
      padding: `${card.padding.y}px ${card.padding.x}px`, textAlign: "center",
      fontFamily: `"${cardFont.family}", "${emojiFont.family}", sans-serif`, fontSize: card.font_size,
      fontWeight: cardFont.weight, lineHeight: card.line_height, overflowWrap: "anywhere",
      color: card.fill, WebkitTextStroke: `${card.outline_px}px ${card.outline}`,
      paintOrder: "stroke fill",
    }}>
      {emoji ? content.slice(0, -emoji.length) : content}
      {emoji && <span style={{ fontFamily: `"${emojiFont.family}"`, WebkitTextStroke: 0 }}>{emoji}</span>}
    </div>
  );
};

const PovCard = ({ text, still, ext, staged }: { text: string; still: number; ext: string; staged: boolean }) => {
  const content = text.trim();
  const emoji = pov.emoji.find((glyph) => content.endsWith(glyph));
  const font = fonts[pov.font as "card"];
  const emojiFamily = fonts[pov.emoji_font as "emoji"].family;
  return (
    <AbsoluteFill style={{ background: family.layout.background }}>
      {staged && <Img src={staticFile(frameAsset(still, ext))} style={{
        width: "100%", height: "100%", objectFit: "cover", filter: `blur(${pov.still_blur_px}px)`, transform: "scale(1.03)",
      }} />}
      <AbsoluteFill style={{ background: `rgba(0, 0, 0, ${pov.still_dim})` }} />
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div style={{
          width: pov.width, textAlign: "center", fontFamily: `"${font.family}", "${emojiFamily}", sans-serif`,
          fontSize: pov.font_size, fontWeight: font.weight, lineHeight: pov.line_height, color: pov.fill,
          WebkitTextStroke: `${pov.outline_px}px ${pov.outline}`, paintOrder: "stroke fill",
          maxHeight: pov.font_size * pov.line_height * pov.max_rows, overflow: "hidden", textWrap: "balance",
        }}>
          {emoji ? content.slice(0, -emoji.length) : content}
          {emoji && <span style={{ fontFamily: `"${emojiFamily}"`, WebkitTextStroke: 0 }}>{emoji}</span>}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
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
      const scaleY = canvas.height / family.layout.picture.h;
      const scaleX = insert.type === "day_night" ? canvas.width / family.layout.picture.w : scaleY;
      return (
        <div style={{
          position: "absolute", width: canvas.width / scaleX, height: family.layout.picture.h,
          transformOrigin: "top left", transform: `scale(${scaleX}, ${scaleY})`,
        }}>
          {insert.type === "phone_screen" ? <PhoneScreen {...insert} fill />
            : <DayNight offset={offset} frames={insert.frames} />}
        </div>
      );
    }
  }
};

const RbxLong = ({ cards, pov_cards: povCards = [], inserts, frame_ext, staged }: Props) => {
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
      {povCards.filter(visible).map((c) => <PovCard key={c.at} text={c.text} still={c.still} ext={frame_ext} staged={staged} />)}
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
