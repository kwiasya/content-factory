import React, { useMemo } from "react";
import { captionBand, captionPieces, fitCaption } from "./captionFit.ts";
import type { FaceBox } from "./faceBoxes.ts";
import { tokens } from "./theme.ts";
import type { Aspect, Caption as CaptionT } from "./timeline.ts";
import { canvasMeasure, useFaces } from "./useFonts.ts";

export const Caption: React.FC<{ caption: CaptionT; aspect: Aspect; width: number; faces: FaceBox[] }> = ({ caption, aspect, width, faces }) => {
  const t = tokens.dp.type.caption;
  const { fonts, ready } = useFaces([t]);
  const font = fonts[0];
  const fit = useMemo(() => {
    if (!ready) return null;
    return fitCaption(captionPieces(caption), canvasMeasure(font, t.weight), captionBand(tokens, aspect, width), t, aspect, faces, caption.id);
  }, [ready, caption, aspect, width, font, t, faces]);
  if (!fit) return null;
  const ink = tokens.color(t.stroke_color);
  const fill = tokens.color(t.fill);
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
                backgroundColor: caption.ink,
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
