import { useEffect, useMemo, useState } from "react";
import { AbsoluteFill, Composition, Img, staticFile, useCurrentFrame, useDelayRender } from "remotion";
import style from "../../../formats/roblox-family-long/style.json";
import family from "../../../formats/roblox-family/style.json";
import { fontStack, loadFonts, textMeasure } from "../rbxshort/fonts";
import { DayNight, PhoneScreen, ShatterCard, TimeCard } from "../rbxshort/inserts";
import { fitTitle } from "../rbxshort/titleFit";
import { povBarTop } from "./card.mjs";
import type { Insert } from "../rbxshort/types";

type Card = { text: string; at: number; frames: number };
type PovCardSpan = Card & { still: number };
type Props = {
  total_frames: number;
  frame_ext: string;
  fps: number;
  cards: Card[];
  pov_cards?: PovCardSpan[];
  inserts: LongInsert[];
  staged: boolean;
};

const { canvas, chapter_card: card, pov_card: pov, fonts } = style;
const cardFont = fonts[card.font as "card"];
const emojiFont = fonts[card.emoji_font as "emoji"];
const frameAsset = (frame: number, ext: string) => `frames/${frame}${ext}`;
type LongInsert = Insert & { motion?: [number, number, number, number][] };
const INSERT_OVERSCAN_PX = 240;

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

const PovCard = ({ text, offset, frames }: { text: string; offset: number; frames: number }) => {
  const { rows, size } = useMemo(() => fitTitle(
    text, pov.max_w - 2 * pov.outline_px, pov.size, pov.size_min, pov.max_rows, textMeasure("title"),
  ), [text]);
  return (
    <div style={{
      position: "absolute", left: 0, top: povBarTop(offset, frames, pov.bar.h), width: canvas.width,
      height: pov.bar.h, background: pov.bar.fill,
    }}>
      <div style={{
        position: "absolute", top: pov.center_y, left: "50%", translate: "-50% -50%",
        width: pov.max_w, textAlign: "center", fontFamily: fontStack("title"),
        fontWeight: fonts[pov.font as "title"].weight, fontSize: size, lineHeight: pov.line_height,
        color: pov.fill, WebkitTextStroke: `${pov.outline_px}px ${pov.outline}`,
        paintOrder: "stroke fill", whiteSpace: "pre",
      }}>
        {rows.map((row, index) => <div key={index}>{row}</div>)}
      </div>
    </div>
  );
};

const PictureInsert = ({ insert, frame, ext }: { insert: LongInsert; frame: number; ext: string }) => {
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
      const [dx, dy, scale, deg] = insert.motion?.[offset] ?? [0, 0, 1, 0];
      const reach = (canvas.width + 2 * INSERT_OVERSCAN_PX) / Math.min(1, scale);
      const edge = insert.motion ? (reach - canvas.width) / 2 : 0;
      const picture = (
        <div style={{
          position: "absolute", width: (canvas.width + 2 * edge) / scaleX,
          height: (canvas.height + 2 * edge) / scaleY, transformOrigin: "top left", transform: `scale(${scaleX}, ${scaleY})`,
        }}>
          {insert.type === "phone_screen" ? <PhoneScreen {...insert} fill />
            : <DayNight offset={offset} frames={insert.frames} />}
        </div>
      );
      return insert.motion ? (
        <div style={{
          position: "absolute", left: -edge, top: -edge, width: canvas.width + 2 * edge, height: canvas.height + 2 * edge,
          transform: `translate(${dx}px, ${dy}px) scale(${scale}) rotate(${deg}deg)`,
        }}>
          {picture}
        </div>
      ) : picture;
    }
  }
};

const RbxLong = ({ cards, pov_cards: povCards = [], inserts, frame_ext, staged }: Props) => {
  const frame = useCurrentFrame();
  const { delayRender, continueRender, cancelRender } = useDelayRender();
  const [handle] = useState(() => delayRender("Load chapter card fonts"));
  const [fontsReady, setFontsReady] = useState(false);
  useEffect(() => {
    loadFonts(staged).then(() => setFontsReady(true)).catch(cancelRender);
  }, [staged, cancelRender]);
  useEffect(() => {
    if (fontsReady) continueRender(handle);
  }, [fontsReady, continueRender, handle]);
  const visible = ({ at, frames }: { at: number; frames: number }) => at <= frame && frame < at + frames;

  return (
    <AbsoluteFill style={{ background: family.layout.background }}>
      {staged && <Img src={staticFile(frameAsset(frame, frame_ext))} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
      {inserts.filter(visible).map((insert, i) => <PictureInsert key={i} insert={insert} frame={frame} ext={frame_ext} />)}
      {cards.filter(visible).map((c) => <ChapterCard key={c.at} text={c.text} />)}
      {fontsReady && povCards.filter(visible).map((c) => <PovCard key={c.at} text={c.text} offset={frame - c.at} frames={c.frames} />)}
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
