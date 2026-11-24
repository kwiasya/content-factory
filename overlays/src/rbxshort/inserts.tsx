import { useId } from "react";
import type { ReactNode } from "react";
import { AbsoluteFill, Easing, Img, interpolate, random, staticFile } from "remotion";
import style from "../../../formats/roblox-family/style.json";
import { fontStack } from "./fonts";
import { PHONE } from "./layout";
import type { Box } from "./layout";
import type { Insert } from "./types";

const { color } = style;

type PhoneInsert = Extract<Insert, { type: "phone_screen" }>;

const InBox = ({ box, children }: { box?: Box; children: ReactNode }) => box ? (
  <div style={{
    position: "absolute", left: box.x, top: box.y, width: box.w, height: box.h,
    display: "flex", alignItems: "center", justifyContent: "center",
  }}>
    {children}
  </div>
) : children;

export const PhoneScreen = ({ text, image, fill = false, box, scale }: PhoneInsert & {
  fill?: boolean;
  box?: Box;
  scale?: number;
}) => {
  const imageHeight = text ? 580 : 790;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", background: color.phone_backdrop }}>
      <InBox box={box}>
      <div style={{
        position: "relative", width: PHONE.w, height: PHONE.h, padding: 18, boxSizing: "border-box", flexShrink: 0,
        ...(scale === undefined || scale === 1 ? {} : { scale: String(scale) }),
        background: color.phone_body, border: `5px solid ${color.phone_rim}`, borderRadius: 96,
        boxShadow: `0 30px 82px ${color.phone_shadow}`,
      }}>
        <div style={{
          position: "absolute", top: 33, left: "50%", translate: "-50% 0",
          width: 162, height: 40, borderRadius: 32, background: color.phone_body, zIndex: 1,
        }} />
        <div style={{
          position: "relative", width: "100%", height: "100%", borderRadius: 73, overflow: "hidden",
          background: `linear-gradient(150deg, ${color.phone_screen_top}, ${color.phone_screen_bottom})`,
          display: "flex", flexDirection: "column", justifyContent: "center", padding: "75px 34px",
          boxSizing: "border-box",
        }}>
          {fill && image && !text && (
            <Img src={staticFile(image)} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }} />
          )}
          {(text || image) && !(fill && image && !text) && (
            <div style={{
              background: color.phone_bubble, borderRadius: "44px 44px 44px 14px", padding: image ? 18 : 34,
              boxShadow: `0 14px 35px ${color.phone_bubble_shadow}`, display: "grid", gap: 20,
            }}>
              {image && <Img src={staticFile(image)} style={{ width: "100%", maxHeight: imageHeight, borderRadius: 28, objectFit: "contain", background: color.phone_media }} />}
              {text && (
                <div style={{
                  color: color.phone_text, fontFamily: fontStack("title"), fontWeight: style.fonts.title.weight,
                  fontSize: image ? 42 : 54, lineHeight: 1.17, overflowWrap: "anywhere", padding: image ? "0 8px 8px" : 0,
                }}>
                  {text}
                </div>
              )}
            </div>
          )}
          <div style={{
            position: "absolute", bottom: 22, left: "50%", translate: "-50% 0",
            width: 196, height: 9, borderRadius: 9, background: color.phone_home_bar,
          }} />
        </div>
      </div>
      </InBox>
    </AbsoluteFill>
  );
};

type Point = readonly [number, number];

const rim: Point[] = [
  [0, 0], [19, 0], [46, 0], [72, 0], [100, 0], [100, 23], [100, 48], [100, 78],
  [100, 100], [79, 100], [53, 100], [26, 100], [0, 100], [0, 73], [0, 50], [0, 25],
];
const impact: Point = [51, 44];

const ring = (inner: number, outer: number, label: string): Point[] => rim.map(([x, y], index) => {
  const radius = inner + (outer - inner) * random(`rbx-shatter-${label}-${index}`);
  return [impact[0] + (x - impact[0]) * radius, impact[1] + (y - impact[1]) * radius];
});

const inner = ring(0.21, 0.43, "inner");
const middle = ring(0.56, 0.79, "middle");

const shards = rim.flatMap((edge, index) => {
  const next = (index + 1) % rim.length;
  const pieces: Point[][] = [
    [impact, inner[index], inner[next]],
    [inner[index], middle[index], middle[next]],
    [inner[index], middle[next], inner[next]],
    [middle[index], edge, rim[next], middle[next]],
  ];
  return pieces.map((points, piece) => {
    const center = points.reduce(([x, y], [px, py]) => [x + px / points.length, y + py / points.length], [0, 0]);
    const speed = 0.8 + 0.6 * random(`rbx-shatter-speed-${index}-${piece}`);
    const spin = (random(`rbx-shatter-spin-${index}-${piece}`) - 0.5) * 190;
    return { points, center, speed, spin };
  });
});

export const ShatterCard = ({ source, offset, frames }: { source: string | undefined; offset: number; frames: number }) => {
  const progress = offset / Math.max(1, frames - 1);
  const travel = interpolate(progress, [0.13, 1], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.quad),
  });
  const opacity = interpolate(progress, [0.62, 1], [1, 0], { extrapolateLeft: "clamp" });
  const backgroundImage = source ? `url("${staticFile(source)}")` : undefined;

  return (
    <AbsoluteFill style={{ background: style.layout.background }}>
      {source && <Img src={staticFile(source)} style={{ position: "absolute", width: "100%", height: "100%", opacity: 0 }} />}
      {progress <= 0.13 ? (
        <AbsoluteFill style={{ backgroundImage, backgroundSize: "cover", backgroundPosition: "center" }} />
      ) : (
        shards.map(({ points, center: [x, y], speed, spin }, index) => (
          <AbsoluteFill key={index} style={{
            backgroundImage, backgroundSize: "cover", backgroundPosition: "center", opacity,
            clipPath: `polygon(${points.map(([px, py]) => `${px}% ${py}%`).join(", ")})`,
            transformOrigin: `${x}% ${y}%`,
            translate: `${(x - impact[0]) * 22 * travel * speed}px ${(y - impact[1]) * 11 * travel * speed + 510 * travel * travel}px`,
            rotate: `${spin * travel}deg`,
            filter: `brightness(${1 + 0.25 * travel * speed})`,
          }} />
        ))
      )}
      {progress > 0.07 && progress < 0.32 && (
        <svg width="100%" height="100%" viewBox="0 0 100 100" preserveAspectRatio="none"
          style={{ position: "absolute", inset: 0, opacity: interpolate(progress, [0.13, 0.32], [0.85, 0], { extrapolateLeft: "clamp" }) }}>
          <g fill="none" stroke={color.shatter_crack} strokeWidth={0.24} strokeLinejoin="round">
            {rim.map(([x, y], i) => (
              <polyline key={i} points={`${impact.join(",")} ${inner[i].join(",")} ${middle[i].join(",")} ${x},${y}`} />
            ))}
            <polygon points={inner.map((point) => point.join(",")).join(" ")} />
            <polygon points={middle.map((point) => point.join(",")).join(" ")} />
          </g>
        </svg>
      )}
    </AbsoluteFill>
  );
};

const DAY_NIGHT_H = 1290;

export const DayNight = ({ offset, frames, height = DAY_NIGHT_H }: { offset: number; frames: number; height?: number }) => {
  const gradient = useId();
  const cut = Math.floor(frames / 2);
  const progress = offset < cut
    ? 0.5 * offset / cut
    : 0.5 + 0.5 * (offset - cut) / Math.max(1, frames - 1 - cut);
  const x = interpolate(progress, [0, 0.5, 1], [-1830, -365, 1110], { easing: Easing.inOut(Easing.quad) });
  return (
    <svg width="100%" height="100%" viewBox={`0 0 1080 ${height}`} style={{ position: "absolute", inset: 0 }}>
      <defs>
        <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1" gradientUnits="objectBoundingBox">
          <stop offset="0%" stopColor={color.cloud_top} />
          <stop offset="67%" stopColor={color.cloud_mid} />
          <stop offset="100%" stopColor={color.cloud_bottom} />
        </linearGradient>
      </defs>
      <g transform={height === DAY_NIGHT_H ? `translate(${x} 0)`
        : `translate(540 0) scale(${height / DAY_NIGHT_H}) translate(${x - 540} 0)`}>
        <path d="M260 -220H1450C1665 -168 1695 -38 1595 86C1785 133 1820 347 1670 460C1835 587 1804 796 1637 845C1796 921 1772 1117 1603 1172C1705 1270 1659 1402 1450 1500H240C64 1441 24 1310 152 1190C-8 1119 -25 947 122 846C-25 738 -17 577 118 479C-25 351 7 168 172 96C43 -20 82 -159 260 -220Z"
          fill={color.cloud_shade} />
        <path d="M273 -250H1436C1654 -194 1680 -64 1584 59C1771 105 1806 319 1656 431C1818 558 1789 775 1622 825C1783 894 1758 1092 1594 1144C1697 1242 1640 1376 1442 1474H254C79 1415 39 1283 168 1164C8 1092 -8 922 137 820C-7 715 2 552 133 451C-9 325 22 142 188 69C60 -46 98 -187 273 -250Z"
          fill={`url(#${gradient})`} />
        <path d="M188 69C335 26 460 97 514 186C573 110 661 95 724 112C550 109 532 303 446 289C380 164 282 124 188 141ZM1496 418C1375 357 1289 385 1196 485C1179 402 1049 364 960 414C1086 392 1156 544 1210 579C1309 475 1400 431 1527 480ZM137 820C333 723 494 787 549 915C610 869 673 871 734 913C626 885 594 982 528 1008C461 881 318 808 137 885Z"
          fill={color.cloud_highlight} opacity={0.68} />
      </g>
    </svg>
  );
};

export const TimeCard = ({ text, box }: { text: string; box?: Box }) => (
  <AbsoluteFill style={{
    alignItems: "center", justifyContent: "center",
    backgroundColor: color.time_card_fill,
    backgroundImage: [35, 145].map((angle) => `repeating-linear-gradient(${angle}deg, transparent 0 64px, ${color.time_card_stripe} 66px 75px, transparent 77px 122px)`).join(", "),
  }}>
    <InBox box={box}>
    <div style={{
      display: "grid", placeItems: "center", width: 930, minHeight: 316,
      padding: "64px 72px", boxSizing: "border-box", background: color.time_card_fill,
      boxShadow: `0 0 75px 41px ${color.time_card_fill}`, borderRadius: "48%",
    }}>
      <span style={{
        textAlign: "center", color: color.time_card_text, fontFamily: fontStack("card"),
        fontSize: 117, fontWeight: style.fonts.card.weight, lineHeight: 0.95,
        textTransform: "uppercase", letterSpacing: "-0.035em", textWrap: "balance",
        overflowWrap: "anywhere", textShadow: `0 6px ${color.time_card_shadow}`,
      }}>
        {text}
      </span>
    </div>
    </InBox>
  </AbsoluteFill>
);
