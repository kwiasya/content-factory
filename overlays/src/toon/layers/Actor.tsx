import React, { useId } from "react";
import { mul, partBox, scaleM, worldMatrices, type M } from "../rig.ts";
import { browPrim, ellipsePath, eyePrims, mouthPrims, roundRectPath, type Prim } from "../rig/faceParts.ts";
import { handMatrix, handPrims } from "../rig/hands.ts";
import { breath, isBlinking } from "../rig/idle.ts";
import { contactShadow, facePalette, shadowShift, splashLook, tintFill, type Vec } from "../rig/shading.ts";
import type { ActorState } from "../steps.ts";
import type { PartDir, Rig, RigPart, Shape } from "../timeline.ts";
import { tokens } from "../theme.ts";
import type { ActorEnv } from "../world.ts";
import { mixHex } from "../tokens.ts";

const matrix = (m: M) => `matrix(${m.map((v) => Math.round(v * 10000) / 10000).join(" ")})`;
const r2 = (v: number) => Math.round(v * 100) / 100;

const rpoly = (pts: [number, number][], r: number): string => {
  if (r <= 0) return `M ${pts.map((p) => p.join(" ")).join(" L ")} Z`;
  const k = pts.length;
  let d = "";
  for (let i = 0; i < k; i++) {
    const p = pts[i];
    const a = pts[(i - 1 + k) % k];
    const b = pts[(i + 1) % k];
    const da = Math.hypot(a[0] - p[0], a[1] - p[1]) || 1;
    const db = Math.hypot(b[0] - p[0], b[1] - p[1]) || 1;
    const ra = Math.min(r, da / 2);
    const rb = Math.min(r, db / 2);
    const p1 = [p[0] + ((a[0] - p[0]) * ra) / da, p[1] + ((a[1] - p[1]) * ra) / da];
    const p2 = [p[0] + ((b[0] - p[0]) * rb) / db, p[1] + ((b[1] - p[1]) * rb) / db];
    d += `${i ? " L" : "M"} ${r2(p1[0])} ${r2(p1[1])} Q ${p[0]} ${p[1]} ${r2(p2[0])} ${r2(p2[1])}`;
  }
  return `${d} Z`;
};

export const shapePath = (shape: Shape, dir: PartDir): string => {
  const { x, y, w, h } = partBox(shape, dir);
  switch (shape.type) {
    case "ellipse":
      return ellipsePath(0, y + h / 2, w / 2, h / 2);
    case "capsule":
      return roundRectPath(x, y, w, h, Math.min(w, h) / 2);
    case "bean":
      return roundRectPath(x, y, w, h, w * 0.42, h * 0.46);
    case "rect":
      return roundRectPath(x, y, w, h, shape.r ?? Math.min(w, h) * 0.12);
    case "wedge": {
      const w2 = shape.w2 ?? w / 2;
      return rpoly([[-w / 2, y], [w / 2, y], [w2 / 2, y + h], [-w2 / 2, y + h]], 0);
    }
    case "poly":
      return rpoly(shape.pts ?? [], shape.r ?? 0);
    case "path":
      return shape.d ?? "";
  }
};

const toLocal = (m: M, v: Vec): Vec => {
  const det = m[0] * m[3] - m[1] * m[2];
  return [(m[3] * v[0] - m[2] * v[1]) / det, (-m[1] * v[0] + m[0] * v[1]) / det];
};

export const Prims: React.FC<{ prims: Prim[]; id: string }> = ({ prims, id }) => (
  <>
    {prims.map((p, i) => {
      const key = `${id}-${i}`;
      if (p.el === "clip")
        return (
          <React.Fragment key={key}>
            <clipPath id={key}>
              <path d={p.d} />
            </clipPath>
            <g clipPath={`url(#${key})`}>
              <Prims prims={p.children} id={key} />
            </g>
          </React.Fragment>
        );
      if (p.el === "circle") return <circle key={key} cx={p.cx} cy={p.cy} r={p.r} fill={p.fill} />;
      const stroke = p.stroke ? { stroke: p.stroke, strokeWidth: p.sw, strokeLinejoin: "round" as const, strokeLinecap: "round" as const } : {};
      if (p.el === "rect")
        return <rect key={key} x={p.x} y={p.y} width={p.w} height={p.h} rx={p.rx} fill={p.fill} {...stroke} transform={p.rot ? `rotate(${p.rot.join(" ")})` : undefined} />;
      return <path key={key} d={p.d} fill={p.fill} {...stroke} />;
    })}
  </>
);

type Piece = { id: string; d: string; m: M; fill: string; edge: number; sil: boolean; shade: number; extra?: React.ReactNode };

export const Actor: React.FC<{ rig: Rig; state: ActorState; scale: number; env: ActorEnv }> = ({ rig, state, scale, env }) => {
  const uid = `a${useId().replace(/[^A-Za-z0-9]/g, "")}`;
  const dp = tokens.dp;
  const ch = dp.character;
  const painted = env.painted && env.register === "flat";
  const ink = painted ? mixHex(dp.color.ink, dp.color.ink_soft, 0.35) : dp.color.ink;
  const view = rig.views[state.view];
  if (!view) throw new Error(`rig ${rig.id}: unknown view ${state.view}`);
  const flip = state.flip;
  const splash = env.register === "splash";
  const step = dp.steps.character;
  const mats = worldMatrices(view, state.pose);
  const b = breath(env.seed, env.f, { inCycle: state.cycle !== null, deadpanFrom: env.deadpanFrom }, dp.timing_f, step);
  const partM = (p: RigPart): M => (p.role === "torso" && b !== 0 ? mul(mats[p.id], scaleM(1, 1 + b)) : mats[p.id]);
  const edgeW = (line: RigPart["line"]) => (line === "none" ? 0 : line === "prop" ? ch.line_u.prop : ch.line_u.inner) * (painted ? 0.65 : 1);
  const face = state.face;
  const vf = view.face;
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  const inHead = (p: RigPart): boolean => {
    for (let q: RigPart | undefined = p; q; q = q.parent === null ? undefined : byId.get(q.parent)) if (vf && q.id === vf.part) return true;
    return false;
  };
  const parts = view.parts.map((p, i) => ({ p, i })).sort((a, c) => a.p.z - c.p.z || a.i - c.i).map((x) => x.p);
  const lastHead = vf ? parts.reduce((acc, p, i) => (inHead(p) ? i : acc), -1) : -1;

  const pieces: (Piece | { face: true })[] = [];
  parts.forEach((p, i) => {
    pieces.push({ id: p.id, d: shapePath(p.shape, p.dir), m: partM(p), fill: tintFill(p.fill, env), edge: edgeW(p.line), sil: p.line === "outer", shade: p.shade ?? 1 });
    for (const [name, slot] of Object.entries(view.slots)) {
      if (slot.part !== p.id) continue;
      const hm = handMatrix(view, name, mats);
      handPrims(face.hands, slot.style, slot.size_u, tintFill(slot.fill, env), ink, ch.line_u.inner).forEach((h, j) => {
        if (h.el !== "path") return;
        if (h.stroke) pieces.push({ id: `${name}${j}`, d: h.d, m: hm, fill: h.fill, edge: h.fill === "none" ? 0 : (h.sw ?? 0), sil: p.line === "outer" && h.fill !== "none", shade: h.fill === "none" ? 0 : ch.shadow.hand_shade, extra: h.fill === "none" ? <path d={h.d} fill="none" stroke={ink} strokeWidth={h.sw} strokeLinecap="round" /> : undefined });
        else pieces.push({ id: `${name}${j}`, d: h.d, m: hm, fill: h.fill, edge: 0, sil: false, shade: 0 });
      });
    }
    if (i === lastHead) pieces.push({ face: true });
  });
  const solid = pieces.filter((x): x is Piece => !("face" in x) && x.fill !== "none");

  const place = `translate(${state.x} ${state.y}) scale(${scale * (flip ? -1 : 1)} ${scale})`;
  if (env.silhouette)
    return (
      <g transform={place} fill={env.silhouette}>
        {solid.map((x) => (
          <path key={x.id} d={x.d} transform={matrix(x.m)} />
        ))}
      </g>
    );

  const silWidth = 2 * ch.line_u.outer * (painted ? 0.5 : 1);
  const silhouette = solid.filter((x) => x.sil);
  const silGroup = (color: string, shift?: Vec) => (
    <g fill={color} stroke={color} strokeWidth={silWidth} strokeLinejoin="round" transform={shift ? `translate(${r2(shift[0])} ${r2(shift[1])})` : undefined}>
      {silhouette.map((x) => (
        <path key={x.id} d={x.d} transform={matrix(x.m)} />
      ))}
    </g>
  );
  const look = splash ? splashLook(env, dp, scale, flip) : null;
  const ht = look ? `${uid}ht` : "";
  const contact = contactShadow(rig, dp);
  const shadowOpacity = splash ? (look?.halftone.opacity ?? 0) : ch.shadow.part_mult * (painted ? 0.45 : 1);

  const faceEl = () => {
    if (!vf) return null;
    const pal = facePalette(vf.skin, env, dp);
    const eyes = isBlinking(env.seed, env.f, dp.timing_f, step) ? "closed" : face.eyes;
    const eyePs = vf.eyes.flatMap((e) => (e ? eyePrims(eyes, face.gaze, e, vf.eye_wh, vf.pupil_r, pal) : []));
    const browPs = vf.eyes.flatMap((e, i) => (e ? [browPrim(face.brows, i === 0 ? 0 : 1, [e[0], vf.brow_y], vf.brow_wh, ink)] : []));
    return (
      <g key="face" transform={matrix(mats[vf.part])}>
        <Prims prims={eyePs} id={`${uid}e`} />
        <g transform={`translate(${vf.mouth[0]} ${vf.mouth[1]}) scale(${vf.mouth_scale})`}>
          <Prims prims={mouthPrims(face.mouth, pal)} id={`${uid}m`} />
        </g>
        <Prims prims={browPs} id={`${uid}b`} />
      </g>
    );
  };

  return (
    <g transform={place}>
      {painted ? <defs>{solid.map((p) => (
        <linearGradient key={p.id} id={`${uid}-paint-${p.id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={mixHex(p.fill, dp.color.paper, 0.14)} />
          <stop offset="0.55" stopColor={p.fill} />
          <stop offset="1" stopColor={mixHex(p.fill, ink, 0.18)} />
        </linearGradient>
      ))}</defs> : null}
      {look ? (
        <defs>
          <pattern id={ht} width={look.halftone.dot / scale} height={look.halftone.dot / scale} patternUnits="userSpaceOnUse" patternTransform={`rotate(${look.halftone.angle})`}>
            <circle cx={look.halftone.dot / scale / 2} cy={look.halftone.dot / scale / 2} r={(look.halftone.dot * look.halftone.ratio) / scale} fill={look.halftone.color} />
          </pattern>
        </defs>
      ) : null}
      {contact ? <ellipse cx={0} cy={0} rx={contact[0]} ry={contact[1]} fill={ink} fillOpacity={ch.shadow.contact_mult} style={{ mixBlendMode: "multiply" }} /> : null}
      {look && env.rim ? silGroup(env.rim, look.rimShift) : null}
      {silGroup(ink)}
      {pieces.map((x) => {
        if ("face" in x) return faceEl();
        const shift = x.fill === "none" ? null : shadowShift(env.keyDeg, ch.shadow.offset_u, x.shade, flip);
        const mid = `${uid}${x.id}`;
        const local = shift ? toLocal(x.m, shift) : null;
        const mis = look ? toLocal(x.m, look.misregister) : null;
        return (
          <g key={x.id} transform={matrix(x.m)}>
            <g transform={mis ? `translate(${r2(mis[0])} ${r2(mis[1])})` : undefined}>
              {x.fill !== "none" ? <path d={x.d} fill={painted ? `url(#${uid}-paint-${x.id})` : x.fill} /> : null}
              {local ? (
                <>
                  <mask id={mid}>
                    <path d={x.d} fill="white" />
                    <path d={x.d} fill="black" transform={`translate(${r2(local[0])} ${r2(local[1])})`} />
                  </mask>
                  <path d={x.d} fill={ink} fillOpacity={shadowOpacity} mask={`url(#${mid})`} style={{ mixBlendMode: "multiply" }} />
                  {look ? <path d={x.d} fill={`url(#${ht})`} mask={`url(#${mid})`} style={{ mixBlendMode: "multiply" }} /> : null}
                </>
              ) : null}
            </g>
            {x.edge > 0 ? <path d={x.d} fill="none" stroke={ink} strokeWidth={x.edge} strokeLinejoin="round" /> : null}
            {x.extra}
          </g>
        );
      })}
    </g>
  );
};
