import React from "react";
import { AbsoluteFill } from "remotion";
import { panelOffsets } from "../fxMath.ts";
import { tokens } from "../theme.ts";
import { blendSpan } from "../transitionsMath.ts";
import { aspectInfo, findShot, RefCanvas, refSize, ShotPicture } from "../ToonShot";
import type { Aspect } from "../timeline.ts";
import { useFaces } from "../useFonts.ts";
import type { TransitionProps } from "./index.ts";

const TimeChip: React.FC<{ text: string; aspect: Aspect; height: number }> = ({ text, aspect, height }) => {
  const dp = tokens.dp;
  const face = dp.type.number;
  const { fonts, ready } = useFaces([face]);
  if (!ready) return null;
  const layout = tokens.layout(aspect);
  const safe = tokens.safeZone(aspect);
  const size = dp.mg.card[tokens.preset(aspect)].chip_size;
  const ink = tokens.color("ink");
  const [sx, sy] = dp.mg.shadow;
  return (
    <div
      style={{
        position: "absolute",
        left: layout.chip_x ?? safe.left,
        bottom: height - (layout.chip_bottom_y ?? height - safe.bottom),
        padding: `${size * dp.panel.chip_pad[0]}px ${size * dp.panel.chip_pad[1]}px`,
        backgroundColor: tokens.color("paper"),
        border: `${dp.mg.stroke}px solid ${ink}`,
        borderRadius: dp.mg.radius.chip,
        boxShadow: `${sx}px ${sy}px 0 ${ink}`,
        color: ink,
        fontFamily: fonts[0].css,
        fontWeight: face.weight,
        fontSize: size,
        lineHeight: 1,
        whiteSpace: "pre",
      }}
    >
      {text}
    </div>
  );
};

export const PanelSlide: React.FC<TransitionProps> = ({ timeline, tr, aspect, i }) => {
  const gutter = tokens.dp.layout.landscape.panel_gutter;
  if (gutter === undefined) throw new Error("style token layout.landscape.panel_gutter is missing");
  const frame = blendSpan(tr, timeline.shots)[i];
  const info = aspectInfo(timeline, aspect);
  const ref = refSize(info);
  const off = panelOffsets(frame.p, ref.width, gutter);
  const panel = (x: number, side: "from" | "to") => (
    <AbsoluteFill style={{ transform: `translateX(${x * ref.scale}px)` }}>
      <ShotPicture timeline={timeline} shot={findShot(timeline, frame[side].shot)} aspect={aspect} f={frame[side].f} />
      {side === "to" && tr.chip ? (
        <RefCanvas info={info}>
          <TimeChip text={tr.chip} aspect={aspect} height={ref.height} />
        </RefCanvas>
      ) : null}
    </AbsoluteFill>
  );
  return (
    <AbsoluteFill style={{ backgroundColor: tokens.color("paper") }}>
      {panel(off.from, "from")}
      {panel(off.to, "to")}
    </AbsoluteFill>
  );
};
