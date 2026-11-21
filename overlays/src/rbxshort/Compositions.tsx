import { useEffect, useMemo, useState } from "react";
import {
  AbsoluteFill, Composition, Html5Audio, Img, staticFile, useCurrentFrame, useDelayRender,
} from "remotion";
import type { CalculateMetadataFunction } from "remotion";
import style from "../../../formats/roblox-family/style.json";
import { fontStack, loadFonts, textMeasure } from "./fonts";
import { DayNight, PhoneScreen, ShatterCard, TimeCard } from "./inserts";
import { fitTitle } from "./titleFit";
import type { Insert, RbxShortProps } from "./types";

const { canvas, layout, title: titleStyle, watermark } = style;

const frameBox = ({ x, y, w, h }: typeof layout.picture) => ({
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

const PictureInsert = ({ insert, frames, frame }: {
  insert: Insert;
  frames: string[];
  frame: number;
}) => {
  const offset = frame - insert.at;
  switch (insert.type) {
    case "phone_screen": return <PhoneScreen {...insert} />;
    case "shatter_card": return <ShatterCard source={frames[insert.at]} offset={offset} frames={insert.frames} />;
    case "day_night": return <DayNight offset={offset} frames={insert.frames} />;
    case "time_card": return <TimeCard text={insert.text} />;
  }
};

const RbxShort = ({ title, frames, inserts, audio, localFonts }: RbxShortProps) => {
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
  return (
    <AbsoluteFill style={{ background: layout.background }}>
      {fontsReady && <TitleBand title={title} />}
      <AbsoluteFill style={frameBox(layout.picture)}>
        {source && <Img src={staticFile(source)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}
        {fontsReady && inserts.map((insert, index) => (
          frame >= insert.at && frame < insert.at + insert.frames
            ? <PictureInsert key={index} insert={insert} frames={frames} frame={frame} />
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
