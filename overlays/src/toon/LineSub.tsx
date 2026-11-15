import React, { useMemo } from "react";
import { useCurrentFrame } from "remotion";
import { captionBand } from "./captionFit.ts";
import type { FaceBox } from "./faceBoxes.ts";
import { fitBuildSub, visiblePrefix } from "./subWords.ts";
import { tokens } from "./theme.ts";
import type { Aspect, Sub } from "./timeline.ts";
import { canvasMeasure, useFaces } from "./useFonts.ts";

export const LineSub: React.FC<{ sub: Sub; aspect: Aspect; width: number; faces: FaceBox[] }> = ({ sub, aspect, width, faces }) => {
  const f = useCurrentFrame();
  const shown = visiblePrefix(sub.words, f);
  const t = tokens.dp.type.caption;
  const { fonts, ready } = useFaces([t]);
  const font = fonts[0];
  const fit = useMemo(() => {
    if (!ready || !shown) return null;
    const band = captionBand(tokens, aspect, width);
    if (aspect === "9x16") Object.assign(band, { band: [1400, 1690], maxW: 880, inkX: [90, 990], rail: null });
    return fitBuildSub(sub.words.map((w) => w.w), shown.key, canvasMeasure(font, t.weight), band, t, faces);
  }, [ready, shown, sub.words, aspect, width, font, t, faces]);
  if (!fit) return null;
  const ink = tokens.color(t.stroke_color);
  const fill = tokens.color(t.fill);
  const slab = tokens.color("key");
  const slabText = tokens.color(t.slab.text);
  const [sx, sy] = t.shadow;
  const text = (size: number): React.CSSProperties => ({
    position: "absolute",
    whiteSpace: "pre",
    fontFamily: font.css,
    fontWeight: t.weight,
    fontSize: size,
    fontKerning: "normal",
    lineHeight: `${fit.lineHeight}px`,
    textTransform: "uppercase",
  });
  return (
    <div style={{ position: "absolute", inset: 0, filter: `drop-shadow(${sx}px ${sy}px 0 ${ink})` }}>
      {fit.lines.map((line, i) =>
        line.parts.map((p, j) =>
          p.key ? (
            <div
              key={`${i}-${j}`}
              style={{
                position: "absolute",
                left: p.x,
                top: line.top + fit.lineHeight / 2 - fit.slab.h / 2,
                width: p.w,
                height: fit.slab.h,
                backgroundColor: slab,
                borderRadius: t.slab.radius,
                rotate: `${t.slab.tilt_deg}deg`,
              }}
            >
              <div style={{ ...text(p.size), left: fit.slab.padX, top: fit.slab.padY, lineHeight: `${fit.slab.h - 2 * fit.slab.padY}px`, color: slabText }}>{p.text}</div>
            </div>
          ) : (
            <React.Fragment key={`${i}-${j}`}>
              <div style={{ ...text(p.size), left: p.x, top: line.top, color: ink, WebkitTextStroke: `${2 * t.stroke_px}px ${ink}` }}>{p.text}</div>
              <div style={{ ...text(p.size), left: p.x, top: line.top, color: fill }}>{p.text}</div>
            </React.Fragment>
          ),
        ),
      )}
    </div>
  );
};
