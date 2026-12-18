import React from "react";
import type { Action, Character, Emotion, Look } from "./types";

// A cartoon puppet assembled from the parts the AI picked (body, head, hair, face, outfit, accessories).
// Origin = between the feet; y grows downward (SVG), so everything above the floor is negative.

export const shade = (hex: string, k: number): string => {
  const n = parseInt(hex.replace("#", "").padEnd(6, "0").slice(0, 6), 16);
  const f = (c: number) => Math.max(0, Math.min(255, Math.round(k < 0 ? c * (1 + k) : c + (255 - c) * k)));
  return `rgb(${f((n >> 16) & 255)},${f((n >> 8) & 255)},${f(n & 255)})`;
};

export const hash = (s: string) => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return (h >>> 0) / 4294967295;
};

const BODY: Record<Look["body"], { w: number; t: number; leg: number; head: number; s: number; belly: number }> = {
  thin: { w: 140, t: 250, leg: 240, head: 92, s: 1, belly: 0 },
  round: { w: 220, t: 250, leg: 200, head: 96, s: 1, belly: 1 },
  tall: { w: 155, t: 290, leg: 280, head: 90, s: 1.05, belly: 0 },
  short: { w: 170, t: 220, leg: 180, head: 96, s: 0.9, belly: 0.4 },
  kid: { w: 135, t: 180, leg: 150, head: 104, s: 0.8, belly: 0.2 },
  muscular: { w: 230, t: 260, leg: 230, head: 90, s: 1.05, belly: 0 },
};

// Height of a puppet's head centre above its feet, and the head radius (puppet units, before the scene's scale).
export const headOf = (l: Look) => {
  const b = BODY[l.body] ?? BODY.thin;
  return { y: (b.leg + b.t + 14 + b.head) * b.s, r: b.head * b.s };
};

type Pose = { aL: number; aR: number; dx: number; dy: number; rot: number; headRot: number; squash: number; flip: number };

// Body/arm motion for an action, `t` frames after it started; `speaking` adds talking gestures.
const pose = (action: Action, t: number, frame: number, speaking: boolean, seed: number, mouth: number): Pose => {
  const p: Pose = { aL: 8, aR: 8, dx: 0, dy: 0, rot: 0, headRot: 0, squash: 0, flip: 1 };
  const breath = Math.sin((frame + seed * 100) / 18);
  p.squash = 0.012 * breath;
  p.aL += 2 * breath;
  p.aR -= 2 * breath;
  if (speaking) {
    p.aR = 28 + 22 * Math.sin(frame / 6 + seed * 6) + 30 * mouth; // the front hand talks
    p.headRot = 4 * Math.sin(frame / 9 + seed);
    p.dy = -6 * mouth;
  }
  const once = (d: number) => Math.min(1, t / d);
  switch (action) {
    case "jump": {
      const k = t % 16;
      if (t < 32) p.dy = -140 * Math.sin((Math.PI * k) / 16);
      p.aL = p.aR = 120;
      break;
    }
    case "shake":
      if (t < 24) p.dx = 10 * Math.sin(t * 2.6);
      p.aL = p.aR = 25;
      break;
    case "facepalm":
      p.aR = 140 * once(6);
      p.headRot = -8 * once(6);
      break;
    case "point":
      p.aR = 95 * once(5);
      break;
    case "fall":
      p.rot = 82 * Math.min(1, (t / 12) ** 2);
      p.aL = p.aR = 60;
      break;
    case "dance":
      p.rot = 7 * Math.sin(t / 4);
      p.dy = -12 * Math.abs(Math.sin(t / 4));
      p.aL = 110 + 30 * Math.sin(t / 4);
      p.aR = 110 - 30 * Math.sin(t / 4);
      break;
    case "wave":
      p.aR = 150 + 18 * Math.sin(t / 3);
      break;
    case "laugh":
      p.dy = -10 * Math.abs(Math.sin(t / 2.5));
      p.rot = -4 + 3 * Math.sin(t / 2.5);
      p.aL = p.aR = -18;
      break;
    case "shrug":
      p.aL = p.aR = 50 * once(6);
      p.dy = -10 * once(6);
      p.headRot = 6 * once(6);
      break;
    case "nod":
      p.headRot = 8 * Math.sin(t / 3) * (t < 24 ? 1 : 0);
      break;
    case "spin":
      if (t < 24) p.flip = Math.cos((t / 24) * Math.PI * 4);
      break;
    case "slap_table":
      p.aR = 70 + 50 * Math.abs(Math.sin(t / 3));
      p.dy = -6 * Math.abs(Math.sin(t / 3));
      break;
    case "cry":
      p.aL = p.aR = 155;
      p.dy = 3 * Math.sin(t / 2);
      break;
    case "walk_in":
    case "run_away":
    case "none":
      break;
  }
  return p;
};

const Hair: React.FC<{ l: Look; r: number; cy: number; layer: "back" | "front" }> = ({ l, r, cy, layer }) => {
  const c = l.hair_color;
  const top = cy - r;
  if (layer === "back") {
    if (l.hair === "long") return <path d={`M ${-r - 8} ${cy - 10} Q ${-r - 20} ${cy + r + 90} ${-r + 10} ${cy + r + 110} L ${r - 10} ${cy + r + 110} Q ${r + 20} ${cy + r + 90} ${r + 8} ${cy - 10} Z`} fill={c} />;
    if (l.hair === "puff") return <circle cx={0} cy={cy - 20} r={r * 1.45} fill={c} />;
    if (l.hair === "ponytail") return <path d={`M ${-r + 10} ${cy - 30} Q ${-r - 70} ${cy + 20} ${-r - 40} ${cy + 120} Q ${-r - 10} ${cy + 40} ${-r + 30} ${cy - 20} Z`} fill={c} />;
    if (l.hair === "braid")
      return (
        <g fill={c}>
          {[0, 1, 2, 3, 4].map((i) => (
            <ellipse key={i} cx={-r + 18} cy={cy + 10 + i * 30} rx={16} ry={18} />
          ))}
        </g>
      );
    return null;
  }
  switch (l.hair) {
    case "bald":
      return <ellipse cx={-r * 0.35} cy={top + r * 0.35} rx={r * 0.25} ry={r * 0.12} fill="#fff" opacity={0.35} />;
    case "spiky":
      return <path d={`M ${-r} ${cy - 10} L ${-r + 5} ${top - 25} L ${-r * 0.5} ${top + 5} L ${-r * 0.25} ${top - 40} L 0 ${top} L ${r * 0.3} ${top - 42} L ${r * 0.5} ${top + 2} L ${r * 0.85} ${top - 28} L ${r} ${cy - 10} Q ${r * 0.6} ${top + 25} 0 ${top + 22} Q ${-r * 0.6} ${top + 25} ${-r} ${cy - 10} Z`} fill={c} />;
    case "side_part":
    case "long":
    case "ponytail":
    case "braid":
      return (
        <g>
          <path d={`M ${-r - 4} ${cy} Q ${-r - 8} ${top - 18} 0 ${top - 16} Q ${r + 8} ${top - 18} ${r + 4} ${cy - 5} Q ${r * 0.5} ${top + 10} ${-r * 0.2} ${top + 28} Q ${-r * 0.7} ${top + 30} ${-r - 4} ${cy} Z`} fill={c} />
          <path d={`M ${-r * 0.25} ${top - 14} Q ${-r * 0.15} ${top + 10} ${-r * 0.2} ${top + 26}`} stroke={shade(c, 0.25)} strokeWidth={3} fill="none" />
        </g>
      );
    case "bun":
      return (
        <g fill={c}>
          <circle cx={0} cy={top - 22} r={r * 0.42} />
          <path d={`M ${-r - 4} ${cy} Q ${-r - 6} ${top - 12} 0 ${top - 12} Q ${r + 6} ${top - 12} ${r + 4} ${cy} Q ${r * 0.6} ${top + 22} 0 ${top + 20} Q ${-r * 0.6} ${top + 22} ${-r - 4} ${cy} Z`} />
        </g>
      );
    case "curly":
    case "puff":
      return (
        <g fill={c}>
          {Array.from({ length: 11 }, (_, i) => {
            const a = Math.PI * (1.05 + (i / 10) * 0.9);
            return <circle key={i} cx={Math.cos(a) * r * 0.95} cy={cy + Math.sin(a) * r * 0.95} r={r * 0.3} />;
          })}
        </g>
      );
    case "cap":
      return (
        <g>
          <path d={`M ${-r - 4} ${cy - 15} Q ${-r} ${top - 22} 0 ${top - 22} Q ${r} ${top - 22} ${r + 4} ${cy - 15} Z`} fill={l.outfit_color} />
          <path d={`M ${r * 0.2} ${cy - 18} L ${r + 70} ${cy - 10} Q ${r + 70} ${cy - 2} ${r * 0.2} ${cy - 4} Z`} fill={shade(l.outfit_color, -0.25)} />
          <circle cx={0} cy={top - 22} r={8} fill={shade(l.outfit_color, -0.25)} />
        </g>
      );
    case "turban":
      return (
        <g>
          <path d={`M ${-r - 10} ${cy - 5} Q ${-r - 10} ${top - 50} 0 ${top - 55} Q ${r + 10} ${top - 50} ${r + 10} ${cy - 5} Q 0 ${cy - 30} ${-r - 10} ${cy - 5} Z`} fill={c === "#000000" ? "#e05a1a" : shade(l.outfit_color, 0.15)} />
          {[0, 1, 2].map((i) => (
            <path key={i} d={`M ${-r - 4} ${cy - 20 - i * 25} Q 0 ${cy - 55 - i * 25} ${r + 4} ${cy - 25 - i * 22}`} stroke="#00000033" strokeWidth={4} fill="none" />
          ))}
        </g>
      );
    case "crown":
      return (
        <g>
          <path d={`M ${-r * 0.75} ${top + 18} L ${-r * 0.8} ${top - 50} L ${-r * 0.4} ${top - 20} L 0 ${top - 62} L ${r * 0.4} ${top - 20} L ${r * 0.8} ${top - 50} L ${r * 0.75} ${top + 18} Z`} fill="#f2c230" stroke="#a87b00" strokeWidth={5} />
          {[-0.45, 0, 0.45].map((k) => (
            <circle key={k} cx={k * r} cy={top - 2} r={9} fill={k ? "#d6142a" : "#1e88e5"} />
          ))}
        </g>
      );
    case "receding":
      return (
        <g fill={c}>
          <path d={`M ${-r - 3} ${cy + 5} Q ${-r - 4} ${cy - r * 0.6} ${-r * 0.55} ${cy - r * 0.75} L ${-r * 0.7} ${cy} Z`} />
          <path d={`M ${r + 3} ${cy + 5} Q ${r + 4} ${cy - r * 0.6} ${r * 0.55} ${cy - r * 0.75} L ${r * 0.7} ${cy} Z`} />
        </g>
      );
  }
  return null;
};

const Face: React.FC<{ l: Look; r: number; cy: number; emotion: Emotion; mouth: number; blink: boolean; look: number; frame: number }> = ({ l, r, cy, emotion, mouth, blink, look, frame }) => {
  const ink = "#1d1b1f";
  const brow = l.hair === "bald" || l.hair === "receding" ? shade(l.skin, -0.55) : shade(l.hair_color, -0.1);
  const eyeR = { normal: [19, 23], big: [25, 30], sleepy: [19, 12], small: [13, 15] }[l.eyes];
  const ex = r * 0.38;
  const ey = cy - r * 0.08;
  const shocked = emotion === "shocked" || emotion === "scared";
  const ry = blink ? 2 : eyeR[1] * (shocked ? 1.25 : emotion === "smug" ? 0.55 : 1);
  const closedArc = emotion === "laughing" || (emotion === "happy" && mouth < 0.05 && Math.sin(frame / 40) > 0.85);
  const browTilt: Record<Emotion, number> = { neutral: 0, happy: -4, angry: 18, shocked: -14, sad: -16, smug: 6, confused: 0, laughing: -6, scared: -18, shy: -10 };
  const tilt = browTilt[emotion];
  const browY = ey - eyeR[1] - (shocked ? 26 : 14);
  const mouthY = cy + r * 0.5;
  const mw = r * 0.42;
  let mouthEl: React.ReactNode;
  if (mouth > 0.06) {
    const h = 8 + 46 * mouth;
    mouthEl = (
      <g>
        <ellipse cx={4} cy={mouthY + h / 4} rx={mw * (0.7 + 0.3 * mouth)} ry={h / 2} fill="#4a0f14" />
        <ellipse cx={4} cy={mouthY + h / 2.2} rx={mw * 0.45} ry={h / 5} fill="#e05a6a" />
      </g>
    );
  } else if (emotion === "laughing" || emotion === "happy") {
    mouthEl = <path d={`M ${-mw} ${mouthY - 4} Q 4 ${mouthY + 40} ${mw + 8} ${mouthY - 4} Z`} fill="#4a0f14" />;
  } else if (emotion === "sad" || emotion === "scared" || emotion === "angry") {
    mouthEl = <path d={`M ${-mw * 0.8} ${mouthY + 12} Q 4 ${mouthY - (emotion === "angry" ? 4 : 14)} ${mw * 0.8 + 8} ${mouthY + 12}`} stroke={ink} strokeWidth={6} fill="none" strokeLinecap="round" />;
  } else if (emotion === "shocked") {
    mouthEl = <ellipse cx={4} cy={mouthY + 8} rx={14} ry={20} fill="#4a0f14" />;
  } else if (emotion === "confused") {
    mouthEl = <path d={`M ${-mw * 0.7} ${mouthY + 4} q 12 -10 24 0 t 24 0 t 24 0`} stroke={ink} strokeWidth={5} fill="none" strokeLinecap="round" />;
  } else {
    mouthEl = <path d={`M ${-mw * 0.8} ${mouthY} Q 4 ${mouthY + (emotion === "smug" || emotion === "shy" ? 18 : 10)} ${mw * 0.8 + 8} ${mouthY - (emotion === "smug" ? 8 : 0)}`} stroke={ink} strokeWidth={6} fill="none" strokeLinecap="round" />;
  }
  const hairC = l.hair === "bald" ? shade(l.skin, -0.5) : l.hair_color;
  return (
    <g>
      {(emotion === "happy" || emotion === "shy" || emotion === "laughing") && (
        <g fill="#ff6b81" opacity={0.35}>
          <ellipse cx={-ex - 8} cy={cy + r * 0.28} rx={22} ry={13} />
          <ellipse cx={ex + 14} cy={cy + r * 0.28} rx={22} ry={13} />
        </g>
      )}
      {emotion === "angry" && <ellipse cx={0} cy={cy} rx={r} ry={r} fill="#ff2a2a" opacity={0.18} />}
      {[-1, 1].map((side) => (
        <g key={side}>
          {closedArc ? (
            <path d={`M ${side * ex - 18} ${ey + 4} Q ${side * ex} ${ey - 16} ${side * ex + 18} ${ey + 4}`} stroke={ink} strokeWidth={6} fill="none" strokeLinecap="round" />
          ) : (
            <g>
              <ellipse cx={side * ex} cy={ey} rx={eyeR[0]} ry={ry} fill="#fff" stroke={ink} strokeWidth={3} />
              {!blink && <circle cx={side * ex + look * 7} cy={ey + 2} r={shocked ? 6 : Math.min(eyeR[0], ry) * 0.5} fill={ink} />}
              {!blink && !shocked && <circle cx={side * ex + look * 7 + 3} cy={ey - 2} r={2.5} fill="#fff" />}
            </g>
          )}
          <path
            d={`M ${side * ex - 22} ${browY + side * tilt * 0.6} L ${side * ex + 22} ${browY - side * tilt * 0.6}`}
            transform={emotion === "confused" && side === 1 ? `translate(0 -14)` : undefined}
            stroke={brow}
            strokeWidth={8}
            strokeLinecap="round"
          />
        </g>
      ))}
      <path d={`M 6 ${cy + 2} Q 22 ${cy + r * 0.3} 4 ${cy + r * 0.32}`} stroke={shade(l.skin, -0.35)} strokeWidth={5} fill="none" strokeLinecap="round" />
      {l.mustache !== "none" && (
        <path
          d={
            l.mustache === "handlebar"
              ? `M -50 ${mouthY - 6} Q -40 ${mouthY - 30} 4 ${mouthY - 20} Q 48 ${mouthY - 30} 58 ${mouthY - 6} Q 40 ${mouthY - 16} 4 ${mouthY - 10} Q -32 ${mouthY - 16} -50 ${mouthY - 6} Z`
              : `M -${l.mustache === "thick" ? 34 : 26} ${mouthY - 8} Q 4 ${mouthY - (l.mustache === "thick" ? 34 : 22)} ${l.mustache === "thick" ? 42 : 34} ${mouthY - 8} Q 4 ${mouthY - 14} -${l.mustache === "thick" ? 34 : 26} ${mouthY - 8} Z`
          }
          fill={hairC}
        />
      )}
      {mouthEl}
      {l.beard === "full" && <path d={`M ${-r * 0.92} ${cy + 5} Q ${-r * 0.8} ${cy + r * 1.25} 4 ${cy + r * 1.3} Q ${r * 0.8} ${cy + r * 1.25} ${r * 0.92} ${cy + 5} Q ${r * 0.5} ${cy + r * 0.75} 4 ${cy + r * 0.85} Q ${-r * 0.5} ${cy + r * 0.75} ${-r * 0.92} ${cy + 5} Z`} fill={hairC} />}
      {l.beard === "goatee" && <path d={`M -18 ${cy + r * 0.78} L 26 ${cy + r * 0.78} L 4 ${cy + r * 1.15} Z`} fill={hairC} />}
      {l.beard === "stubble" && <ellipse cx={4} cy={cy + r * 0.62} rx={r * 0.75} ry={r * 0.38} fill={hairC} opacity={0.22} />}
      {l.glasses !== "none" && (
        <g stroke={ink} strokeWidth={5} fill={l.glasses === "sunglasses" ? "#111" : "#ffffff22"}>
          {[-1, 1].map((side) =>
            l.glasses === "round" ? (
              <circle key={side} cx={side * ex} cy={ey} r={28} />
            ) : (
              <rect key={side} x={side * ex - 32} y={ey - 22} width={64} height={44} rx={l.glasses === "sunglasses" ? 14 : 6} />
            ),
          )}
          <path d={`M ${-ex + 28} ${ey - 4} Q 0 ${ey - 14} ${ex - 28} ${ey - 4}`} fill="none" />
        </g>
      )}
      {l.accessory === "bindi" && <circle cx={4} cy={browY - 14} r={8} fill="#d6142a" />}
      {l.accessory === "tilak" && <rect x={0} y={browY - 40} width={9} height={36} rx={4} fill="#ff7a00" />}
      {(emotion === "scared" || emotion === "shocked") && <path d={`M ${r * 0.85} ${cy - r * 0.6} q 10 18 0 26 q -10 -8 0 -26 Z`} fill="#6ac8ff" />}
    </g>
  );
};

const Torso: React.FC<{ l: Look; w: number; t: number; belly: number; hipY: number; shY: number; legLen: number }> = ({ l, w, t, belly, hipY, shY, legLen }) => {
  const c = l.outfit_color;
  const dark = shade(c, -0.2);
  const hw = w / 2;
  const bulge = belly * 40;
  const long = l.outfit === "kurta" || l.outfit === "lab_coat" ? legLen * 0.55 : l.outfit === "saree" || l.outfit === "robe" ? legLen - 10 : 0;
  const bottom = hipY + long;
  const body = `M ${-hw + 12} ${shY} Q ${-hw - bulge} ${(shY + hipY) / 2 + 20} ${-hw + 4 - (long ? 14 : 0)} ${bottom} L ${hw - 4 + (long ? 14 : 0)} ${bottom} Q ${hw + bulge} ${(shY + hipY) / 2 + 20} ${hw - 12} ${shY} Q 0 ${shY - 18} ${-hw + 12} ${shY} Z`;
  const main = l.outfit === "vest" ? "#f4f1ea" : l.outfit === "lab_coat" ? "#f7f7f7" : c;
  return (
    <g>
      <path d={body} fill={main} stroke={shade(main, -0.35)} strokeWidth={4} />
      {l.outfit === "kurta" && (
        <g>
          <path d={`M 0 ${shY + 4} L 0 ${shY + t * 0.45}`} stroke={dark} strokeWidth={5} />
          {[0.12, 0.24, 0.36].map((k) => (
            <circle key={k} cx={0} cy={shY + t * k} r={5} fill={shade(c, 0.5)} />
          ))}
          <path d={`M ${-hw + 4} ${bottom - 14} L ${hw - 4} ${bottom - 14}`} stroke={shade(c, 0.45)} strokeWidth={8} />
        </g>
      )}
      {(l.outfit === "shirt" || l.outfit === "school") && (
        <g>
          <path d={`M -34 ${shY - 6} L 0 ${shY + 34} L 34 ${shY - 6} L 18 ${shY - 10} L 0 ${shY + 14} L -18 ${shY - 10} Z`} fill={shade(main, 0.4)} stroke={dark} strokeWidth={3} />
          <path d={`M 0 ${shY + 34} L 0 ${hipY}`} stroke={dark} strokeWidth={3} />
          <rect x={-hw + 26} y={shY + 50} width={38} height={34} rx={4} fill="none" stroke={dark} strokeWidth={3} />
        </g>
      )}
      {(l.outfit === "tshirt" || l.outfit === "hoodie") && <path d={`M -36 ${shY - 6} Q 0 ${shY + 30} 36 ${shY - 6}`} stroke={dark} strokeWidth={6} fill="none" />}
      {l.outfit === "hoodie" && (
        <g>
          <path d={`M -54 ${shY - 4} Q 0 ${shY + 50} 54 ${shY - 4}`} stroke={dark} strokeWidth={12} fill="none" />
          <rect x={-hw * 0.6} y={hipY - 80} width={hw * 1.2} height={56} rx={14} fill={dark} opacity={0.5} />
        </g>
      )}
      {l.outfit === "suit" && (
        <g>
          <path d={`M -40 ${shY - 6} L 0 ${shY + 110} L 40 ${shY - 6} Z`} fill="#f5f5f5" />
          <path d={`M -40 ${shY - 6} L -10 ${shY + 110} L -54 ${shY + 40} Z M 40 ${shY - 6} L 10 ${shY + 110} L 54 ${shY + 40} Z`} fill={dark} />
          <circle cx={0} cy={shY + 150} r={7} fill="#111" />
        </g>
      )}
      {l.outfit === "uniform" && (
        <g>
          <rect x={-hw + 4} y={hipY - 34} width={w - 8} height={18} fill="#3b2a1a" />
          <rect x={-12} y={hipY - 36} width={24} height={22} fill="#d9b44a" />
          <path d={`M ${hw - 60} ${shY + 40} l 12 -8 l 12 8 l -4 14 h -16 Z`} fill="#d9b44a" />
        </g>
      )}
      {l.outfit === "robe" && (
        <g>
          <path d={`M 0 ${shY + 4} L 0 ${bottom}`} stroke="#f2c230" strokeWidth={14} />
          <path d={`M ${-hw + 4} ${bottom - 16} L ${hw - 4} ${bottom - 16}`} stroke="#f2c230" strokeWidth={14} />
          <path d={`M -60 ${shY - 2} Q 0 ${shY + 60} 60 ${shY - 2}`} stroke="#f2c230" strokeWidth={12} fill="none" />
        </g>
      )}
      {l.outfit === "lab_coat" && <path d={`M 0 ${shY + 10} L 0 ${bottom}`} stroke="#c8c8c8" strokeWidth={4} />}
      {l.outfit === "saree" && (
        <g>
          <path d={`M ${-hw + 6} ${shY + 6} L ${hw - 10} ${hipY - 20} L ${hw + 8} ${hipY + 30} L ${-hw + 10} ${shY + 60} Z`} fill={l.pants_color} opacity={0.95} />
          <path d={`M ${-hw + 2} ${bottom - 20} L ${hw - 2} ${bottom - 20}`} stroke="#e8b923" strokeWidth={12} />
        </g>
      )}
      {(l.accessory === "tie" || l.outfit === "school") && (l.outfit === "shirt" || l.outfit === "suit" || l.outfit === "school") && (
        <path d={`M -10 ${shY + 12} L 10 ${shY + 12} L 16 ${shY + 120} L 0 ${shY + 140} L -16 ${shY + 120} Z`} fill={l.outfit === "school" ? "#1e3a8a" : "#c0392b"} />
      )}
      {l.accessory === "chain" && <path d={`M -40 ${shY} Q 0 ${shY + 80} 40 ${shY}`} stroke="#e8b923" strokeWidth={7} fill="none" />}
      {l.accessory === "scarf" && <path d={`M -48 ${shY - 4} Q 0 ${shY + 30} 48 ${shY - 4} L 40 ${shY + 120} L 20 ${shY + 120} L 26 ${shY + 24} Z`} fill={shade(c, 0.5)} />}
      {l.accessory === "gamcha" && (
        <g>
          <path d={`M ${hw - 40} ${shY - 8} L ${hw - 10} ${shY - 6} L ${hw - 4} ${shY + 130} L ${hw - 36} ${shY + 130} Z`} fill="#d23" />
          {[0, 1, 2, 3].map((i) => (
            <path key={i} d={`M ${hw - 38} ${shY + 20 + i * 28} L ${hw - 6} ${shY + 20 + i * 28}`} stroke="#fff" strokeWidth={5} />
          ))}
        </g>
      )}
    </g>
  );
};

const Arm: React.FC<{ x: number; y: number; angle: number; len: number; sleeve: string; skin: string; bare: boolean; watch: boolean }> = ({ x, y, angle, len, sleeve, skin, bare, watch }) => (
  <g transform={`translate(${x} ${y}) rotate(${angle})`}>
    <rect x={-20} y={-6} width={40} height={len} rx={20} fill={bare ? skin : sleeve} stroke={shade(bare ? skin : sleeve, -0.35)} strokeWidth={3} />
    {!bare && <rect x={-17} y={len * 0.62} width={34} height={len * 0.38} rx={17} fill={skin} />}
    {watch && <rect x={-19} y={len * 0.78} width={38} height={12} rx={4} fill="#333" />}
    <circle cx={0} cy={len + 6} r={24} fill={skin} stroke={shade(skin, -0.3)} strokeWidth={3} />
  </g>
);

export const Puppet: React.FC<{
  c: Character;
  frame: number;
  emotion: Emotion;
  action: Action;
  actionT: number;
  speaking: boolean;
  mouth: number;
  facing: number;
  look: number;
}> = ({ c, frame, emotion, action, actionT, speaking, mouth, facing, look }) => {
  const l = c.look;
  const b = BODY[l.body] ?? BODY.thin;
  const seed = hash(c.id);
  const p = pose(action, actionT, frame, speaking, seed, mouth);
  const hipY = -b.leg;
  const shY = hipY - b.t;
  const r = b.head;
  const headCY = shY - 14 - r;
  const blinkPeriod = 95 + Math.round(seed * 60);
  const blink = (frame + Math.round(seed * 300)) % blinkPeriod < 4;
  const walk = action === "walk_in" && actionT < 24 ? Math.sin(actionT / 2.5) * 22 : 0;
  const longCoat = l.outfit === "saree" || l.outfit === "robe";
  const legW = b.w * 0.3;
  const bare = l.outfit === "vest";
  const sleeve = l.outfit === "lab_coat" ? "#f7f7f7" : l.outfit_color;
  const armLen = b.t * 0.82 + (l.body === "tall" ? 20 : 0);
  if (l.outfit === "ghost_sheet") {
    const bob = -40 - 18 * Math.sin(frame / 14 + seed * 6);
    const top = shY - 2 * r;
    const hem = Array.from({ length: 6 }, (_, i) => `q ${(b.w + 60) / 12} ${i % 2 ? -26 : 26} ${(b.w + 60) / 6} 0`).join(" ");
    const eyeY = headCY - 6;
    return (
      <g transform={`scale(${b.s * facing * p.flip} ${b.s}) translate(${p.dx} ${p.dy + bob}) rotate(${p.rot})`}>
        <ellipse cx={0} cy={40 - bob} rx={b.w * 0.6} ry={12} fill="#000" opacity={0.12} />
        <path d={`M ${-(b.w + 60) / 2} ${-30} C ${-(b.w + 60) / 2} ${top + 120} ${-r * 1.2} ${top} 0 ${top} C ${r * 1.2} ${top} ${(b.w + 60) / 2} ${top + 120} ${(b.w + 60) / 2} ${-30} ${hem.replace(/q (\S+) (\S+) (\S+) 0/g, (_m, a, c, d) => `q ${-a} ${c} ${-d} 0`)} Z`} fill="#f4f6ff" stroke="#b8bfdc" strokeWidth={5} opacity={0.93} />
        <g transform={`rotate(${-p.aL * 0.4} ${-(b.w + 40) / 2} ${shY + 40})`}>
          <ellipse cx={-(b.w + 70) / 2} cy={shY + 70} rx={26} ry={44} fill="#f4f6ff" stroke="#b8bfdc" strokeWidth={4} />
        </g>
        <g transform={`rotate(${p.aR * 0.4} ${(b.w + 40) / 2} ${shY + 40})`}>
          <ellipse cx={(b.w + 70) / 2} cy={shY + 70} rx={26} ry={44} fill="#f4f6ff" stroke="#b8bfdc" strokeWidth={4} />
        </g>
        {[-1, 1].map((sd) => (
          <ellipse key={sd} cx={sd * r * 0.38 + look * 5} cy={eyeY} rx={18} ry={blink ? 3 : emotion === "shocked" || emotion === "scared" ? 30 : 24} fill="#1d1b1f" />
        ))}
        <ellipse cx={6} cy={headCY + r * 0.5} rx={22 + 10 * mouth} ry={8 + 34 * mouth + (emotion === "laughing" ? 14 : 0)} fill="#1d1b1f" />
        {(emotion === "angry" || emotion === "smug") && [-1, 1].map((sd) => (
          <path key={sd} d={`M ${sd * r * 0.38 - 22} ${eyeY - 34 + sd * 6} L ${sd * r * 0.38 + 22} ${eyeY - 34 - sd * 6}`} stroke="#1d1b1f" strokeWidth={7} strokeLinecap="round" />
        ))}
      </g>
    );
  }
  return (
    <g transform={`scale(${b.s * facing * p.flip} ${b.s * (1 + p.squash)}) translate(${p.dx} ${p.dy}) rotate(${p.rot})`}>
      <ellipse cx={0} cy={4} rx={b.w * 0.75} ry={14} fill="#000" opacity={0.18} transform={`translate(${-p.dx} ${-p.dy})`} />
      {!longCoat &&
        [-1, 1].map((s) => (
          <g key={s} transform={`rotate(${s * walk} ${s * legW * 0.6} ${hipY})`}>
            <rect x={s * legW * 0.6 - legW / 2} y={hipY - 10} width={legW} height={b.leg + 4} rx={legW / 2.5} fill={l.pants_color} stroke={shade(l.pants_color, -0.35)} strokeWidth={3} />
            <ellipse cx={s * legW * 0.6 + 18} cy={-6} rx={legW * 0.75} ry={18} fill="#2b2522" />
          </g>
        ))}
      {longCoat && <ellipse cx={20} cy={-6} rx={38} ry={14} fill="#7a3b1e" />}
      <Hair l={l} r={r} cy={headCY} layer="back" />
      <Arm x={-b.w / 2 + 14} y={shY + 18} angle={p.aL} len={armLen} sleeve={sleeve} skin={l.skin} bare={bare} watch={false} />
      <Torso l={l} w={b.w} t={b.t} belly={b.belly} hipY={hipY} shY={shY} legLen={b.leg} />
      <rect x={-22} y={shY - 30} width={44} height={40} fill={l.skin} />
      <g transform={`rotate(${p.headRot} 0 ${shY})`}>
        <ellipse cx={-r * 0.98} cy={headCY + 6} rx={16} ry={24} fill={l.skin} stroke={shade(l.skin, -0.3)} strokeWidth={3} />
        <ellipse cx={r * 0.98} cy={headCY + 6} rx={16} ry={24} fill={l.skin} stroke={shade(l.skin, -0.3)} strokeWidth={3} />
        {l.accessory === "earrings" && [-1, 1].map((s) => <circle key={s} cx={s * r * 0.98} cy={headCY + 38} r={9} fill="#e8b923" />)}
        <ellipse
          cx={0}
          cy={headCY}
          rx={l.head === "long" ? r * 0.88 : l.head === "square" ? r * 1.02 : r}
          ry={l.head === "long" ? r * 1.15 : l.head === "oval" ? r * 1.08 : r}
          fill={l.skin}
          stroke={shade(l.skin, -0.3)}
          strokeWidth={4}
        />
        <Face l={l} r={r} cy={headCY} emotion={emotion} mouth={mouth} blink={blink} look={look} frame={frame} />
        <Hair l={l} r={r} cy={headCY} layer="front" />
        {action === "cry" && (
          <g fill="#6ac8ff">
            {[-1, 1].map((s) => (
              <ellipse key={s} cx={s * r * 0.4} cy={headCY + 20 + ((actionT * 6) % 120)} rx={7} ry={11} />
            ))}
          </g>
        )}
      </g>
      <Arm x={b.w / 2 - 14} y={shY + 18} angle={-p.aR} len={armLen} sleeve={sleeve} skin={l.skin} bare={bare} watch={l.accessory === "watch"} />
    </g>
  );
};
