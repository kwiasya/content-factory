import { useEffect, useMemo, useState } from "react";
import {
  AbsoluteFill, Composition, Html5Audio, Img, staticFile, useCurrentFrame, useDelayRender,
} from "remotion";
import type { CalculateMetadataFunction } from "remotion";
import style from "../../../formats/roblox-family/style.json";
import { fontStack, loadFonts, textMeasure } from "./fonts";
import { DayNight, PhoneScreen, ShatterCard, TimeCard } from "./inserts";
import { EmojiBubble, placeBubbles } from "./bubble";
import { burnedTitle, insertBoxes, phoneFit } from "./layout";
import type { Box, LayoutKind } from "./layout";
import { fitTitle } from "./titleFit";
import type { Insert, RbxShortProps } from "./types";

const { canvas, layout, layout_full: full, title: titleStyle, title_full: fullTitle, watermark } = style;

const frameBox = ({ x, y, w, h }: Box) => ({
  left: x, top: y, width: w, height: h, right: "auto", bottom: "auto", overflow: "hidden" as const,
});

const TitleBand = ({ title }: { title: string }) => {
  const { rows, size } = useMemo(() => fitTitle(
    title, titleStyle.max_w - 2 * titleStyle.outline_px, titleStyle.size, titleStyle.size_min,
    titleStyle.max_rows, textMeasure("title"),
  ), [title]);

  return (
    <AbsoluteFill style={frameBox(layout.title_band)}>
      <div style={{
        position: "absolute", top: titleStyle.center_y, left: "50%", translate: "-50% -50%",
        width: titleStyle.max_w, textAlign: "center", fontFamily: fontStack("title"),
        fontWeight: style.fonts.title.weight, fontSize: size, lineHeight: titleStyle.line_height,
        color: titleStyle.fill, WebkitTextStroke: `${titleStyle.outline_px}px ${titleStyle.outline}`,
        paintOrder: "stroke fill", whiteSpace: "pre",
      }}>
        {rows.map((row, index) => <div key={index}>{row}</div>)}
      </div>
    </AbsoluteFill>
  );
};

const FullTitle = ({ title }: { title: string }) => {
  const box = full.title_box;
  const { rows, size } = useMemo(() => fitTitle(
    title, box.w - 2 * fullTitle.outline_px, fullTitle.size, fullTitle.size_min,
    fullTitle.max_rows, textMeasure("title"),
  ), [title, box.w]);

  return (
    <div style={{
      position: "absolute", left: box.x, top: box.y, width: box.w, height: box.h, textAlign: "center",
      fontFamily: fontStack("title"), fontWeight: style.fonts.title.weight, fontSize: size,
      lineHeight: fullTitle.line_height, color: fullTitle.fill,
      WebkitTextStroke: `${fullTitle.outline_px}px ${fullTitle.outline}`, paintOrder: "stroke fill",
      textShadow: fullTitle.shadow, whiteSpace: "pre",
    }}>
      {rows.map((row, index) => <div key={index}>{row}</div>)}
    </div>
  );
};

const fullPhone = phoneFit(
  full.frame_window, full.title_box.y + full.title_box.h,
  style.insert_full.title_gap_px, style.insert_full.phone_shrink,
);

const PictureInsert = ({ insert, frames, frame, kind }: {
  insert: Insert;
  frames: string[];
  frame: number;
  kind: LayoutKind;
}) => {
  const offset = frame - insert.at;
  const isFull = kind === "full";
  const content = isFull ? insertBoxes(style, kind).content : undefined;
  switch (insert.type) {
    case "phone_screen": return <PhoneScreen {...insert} box={content} scale={isFull ? fullPhone.scale : undefined} />;
    case "shatter_card": return <ShatterCard source={frames[insert.at]} offset={offset} frames={insert.frames} />;
    case "day_night": return <DayNight offset={offset} frames={insert.frames} height={isFull ? full.picture.h : undefined} />;
    case "time_card": return <TimeCard text={insert.text} box={content} />;
  }
};

const RbxShort = ({ format, title: propsTitle, bubbles = [], frames, inserts, audio, localFonts, layout: kind = "letterbox" }: RbxShortProps) => {
  const title = burnedTitle({ format, title: propsTitle });
  const placed = useMemo(() => placeBubbles(bubbles), [bubbles]);
  const frame = useCurrentFrame();
  const { delayRender, continueRender, cancelRender } = useDelayRender();
  const [fontHandle] = useState(() => delayRender("Load Roblox family fonts"));
  const [fontsReady, setFontsReady] = useState(false);

  useEffect(() => {
    loadFonts(localFonts).then(() => setFontsReady(true)).catch((error: unknown) => cancelRender(error));
  }, [localFonts, cancelRender]);

  useEffect(() => {
    if (fontsReady) continueRender(fontHandle);
  }, [fontsReady, continueRender, fontHandle]);

  const source = frames[frame];
  if (kind === "full") {
    return (
      <AbsoluteFill style={{ background: layout.background }}>
        <AbsoluteFill style={frameBox(full.picture)}>
          {source && <Img src={staticFile(source)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
          {fontsReady && inserts.map((insert, index) => (
            frame >= insert.at && frame < insert.at + insert.frames
              ? <PictureInsert key={index} insert={insert} frames={frames} frame={frame} kind={kind} />
              : null
          ))}
        </AbsoluteFill>
        {fontsReady && bubbles.map((bubble, index) => (
          frame >= bubble.at && frame < bubble.at + bubble.frames
            ? <EmojiBubble key={index} bubble={bubble} place={placed[index]} frame={frame} />
            : null
        ))}
        {fontsReady && title !== null && <FullTitle title={title} />}
        {fontsReady && watermark.text && (
          <span style={{
            position: "absolute", left: watermark.full_center.x, top: watermark.full_center.y, translate: "-50% -50%",
            fontFamily: fontStack("title"), fontSize: watermark.size, color: watermark.fill, opacity: watermark.opacity,
          }}>{watermark.text}</span>
        )}
        {audio && <Html5Audio src={staticFile(audio)} />}
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{ background: layout.background }}>
      {fontsReady && title !== null && <TitleBand title={title} />}
      <AbsoluteFill style={frameBox(layout.picture)}>
        {source && <Img src={staticFile(source)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
        {fontsReady && inserts.map((insert, index) => (
          frame >= insert.at && frame < insert.at + insert.frames
            ? <PictureInsert key={index} insert={insert} frames={frames} frame={frame} kind={kind} />
            : null
        ))}
      </AbsoluteFill>
      <AbsoluteFill style={frameBox(layout.bottom_band)}>
        {fontsReady && watermark.text && (
          <span style={{
            position: "absolute", left: watermark.center_x - layout.bottom_band.x,
            top: watermark.center_y - layout.bottom_band.y, translate: "-50% -50%",
            fontFamily: fontStack("title"), fontSize: watermark.size, color: watermark.fill, opacity: watermark.opacity,
          }}>{watermark.text}</span>
        )}
      </AbsoluteFill>
      {audio && <Html5Audio src={staticFile(audio)} />}
    </AbsoluteFill>
  );
};

const defaultProps: RbxShortProps = {
  title: "POV: lil bro hides the last burger from big bro 💀",
  frames: [],
  fps: 30,
  inserts: [],
  audio: null,
  localFonts: false,
};
const studioFrames = 4 * canvas.fps;

const calculateMetadata: CalculateMetadataFunction<RbxShortProps> = ({ props }) => ({
  fps: props.fps,
  durationInFrames: props.frames.length || studioFrames,
});

export const RbxShortCompositions = () => (
  <Composition
    id="RbxShort"
    component={RbxShort}
    defaultProps={defaultProps}
    width={canvas.width}
    height={canvas.height}
    fps={canvas.fps}
    durationInFrames={studioFrames}
    calculateMetadata={calculateMetadata}
  />
);
