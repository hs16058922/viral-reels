import React from "react";
import { AbsoluteFill, Audio, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont } from "@remotion/google-fonts/Baloo2";
import { Background, FLOOR_Y, H, W } from "./Backgrounds";
import { Puppet, headOf } from "./Puppet";
import type { Action, Character, Emotion, Line, ReelProps, Shot } from "./types";

const { fontFamily } = loadFont("normal", { weights: ["600", "800"], subsets: ["devanagari", "latin"] });

const PIVOT_Y = 1050; // wide shot: zoom around the middle so heads and feet both stay in frame
const SCALE = 1.18; // puppets in the scene
const FACE_Y = 800; // where a close-up puts the face on screen (between the title and the subtitles)
const INK = "#1a1a1a";

const lineAt = (lines: Line[], f: number) => lines.find((l) => f >= l.start && f < l.end);
const shotAt = (shots: Shot[], f: number) => [...shots].reverse().find((s) => s.at <= f) ?? shots[0];

// The camera for this frame: hard cut to the current shot, a quick punch-in on every cut, then a slow push.
const camera = (p: ReelProps, f: number, fps: number) => {
  const shot = shotAt(p.shots, f);
  const t = f - (shot?.at ?? 0);
  const punchIn = (0.92 + 0.08 * spring({ frame: t, fps, config: { damping: 14, stiffness: 180 } })) * (1 + Math.min(t, 90) * 0.0008);
  const shake = shot?.shake && t < 9 ? 14 * Math.sin(t * 2.4) * (1 - t / 9) : 0;
  const c = shot && p.characters.find((x) => x.id === shot.on);
  if (!c) return { ax: W / 2 + shake, ay: PIVOT_Y, z: 1.14 * punchIn, fx: W / 2, fy: PIVOT_Y };
  const h = headOf(c.look);
  const z = Math.max(1.6, Math.min(2.4, 200 / (h.r * SCALE))) * (shot.shake ? 1.08 : 1) * punchIn;
  // keep the frame inside the set: no black edges beside or below it
  const fx = Math.max(W / 2 / z, Math.min(W - W / 2 / z, c.x));
  const fy = Math.max(FACE_Y / z, Math.min(H - (H - FACE_Y) / z, FLOOR_Y + 6 - SCALE * h.y));
  return { ax: W / 2 + shake, ay: FACE_Y, z, fx, fy };
};

const Title: React.FC<{ p: ReelProps; f: number; fps: number }> = ({ p, f, fps }) => {
  // Frame 1 states the series and the game; after the first line it shrinks to a strip that stays up.
  const until = Math.min(p.lines[0]?.end ?? 75, 2.5 * fps);
  const pop = spring({ frame: f, fps, config: { damping: 10, stiffness: 170 } });
  const small = interpolate(f, [until, until + 8], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  if (f >= p.button_at + 18) return null;
  return (
    <div style={{ position: "absolute", top: 150 - 80 * small, left: 40, right: 40, display: "flex", flexDirection: "column", alignItems: "center", gap: 14 - 8 * small, transform: `scale(${(0.85 + 0.15 * pop) * (1 - 0.42 * small)})`, transformOrigin: "top center" }}>
      <div style={{ background: "#c0172b", color: "#fff", fontFamily, fontWeight: 800, fontSize: 52, padding: "4px 30px", borderRadius: 18, border: `5px solid ${INK}`, transform: "rotate(-2deg)" }}>
        {p.series_label}
      </div>
      <div style={{ background: "#ffd23f", color: INK, border: `8px solid ${INK}`, borderRadius: 34, padding: "18px 36px", fontFamily, fontWeight: 800, fontSize: 80, lineHeight: 1.22, textAlign: "center", boxShadow: `0 12px 0 ${INK}` }}>
        {p.hook_text}
      </div>
    </div>
  );
};

// The line being said, each word lighting up as it is spoken (timed across the line).
const Subtitle: React.FC<{ p: ReelProps; f: number }> = ({ p, f }) => {
  const l = lineAt(p.lines, f);
  if (!l) return null;
  const c = p.characters.find((x) => x.id === l.who);
  const words = l.text.split(/\s+/);
  const lit = Math.floor(((f - l.start) / Math.max(1, l.end - l.start)) * words.length * 1.15);
  const k = interpolate(f - l.start, [0, 5], [0.85, 1], { extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", top: FLOOR_Y + 60, left: 36, right: 36, display: "flex", flexDirection: "column", alignItems: "center", transform: `scale(${k})` }}>
      {c && (
        <div style={{ background: c.color, color: "#fff", fontFamily, fontWeight: 800, fontSize: 44, padding: "2px 24px", borderRadius: 20, marginBottom: 10, border: `4px solid ${INK}` }}>
          {c.name}
        </div>
      )}
      <div style={{ fontFamily, fontWeight: 800, fontSize: 72, lineHeight: 1.28, textAlign: "center", WebkitTextStroke: `4px ${INK}`, paintOrder: "stroke fill", textShadow: `0 6px 0 ${INK}`, background: "rgba(20,16,30,0.5)", borderRadius: 28, padding: "8px 26px" }}>
        {words.map((w, i) => (
          <span key={i} style={{ color: i <= lit ? "#ffd23f" : "#ffffff" }}>
            {w}{" "}
          </span>
        ))}
      </div>
    </div>
  );
};

// The household's pressure cooker: it never speaks, it whistles on every button.
const Cooker: React.FC<{ f: number; at: number; fps: number }> = ({ f, at, fps }) => {
  const t = f - at;
  if (t < 0) return null;
  const s = spring({ frame: t, fps, config: { damping: 9, stiffness: 200 } });
  const jig = t < 30 ? 10 * Math.sin(t * 1.9) * (1 - t / 30) : 0;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute" }}>
      <g transform={`translate(${W / 2} ${1690}) scale(${s}) translate(${-W / 2} ${-1690})`}>
        {[0, 1, 2, 3, 4].map((i) => {
          const k = ((t * 2.2 + i * 16) % 80) / 80;
          return <circle key={i} cx={W / 2 + (i % 2 ? 1 : -1) * (20 + 50 * k)} cy={1450 - 260 * k} r={26 + 40 * k} fill="#ffffff" opacity={0.85 * (1 - k)} />;
        })}
        <ellipse cx={W / 2} cy={1800} rx={170} ry={22} fill="#000" opacity={0.25} />
        <path d={`M ${W / 2 - 150} 1590 Q ${W / 2 - 160} 1790 ${W / 2} 1795 Q ${W / 2 + 160} 1790 ${W / 2 + 150} 1590 Z`} fill="#c9ced6" stroke={INK} strokeWidth={8} />
        <path d={`M ${W / 2 - 110} 1620 Q ${W / 2 - 115} 1740 ${W / 2 - 60} 1765`} stroke="#ffffff" strokeWidth={14} fill="none" opacity={0.7} strokeLinecap="round" />
        <rect x={W / 2 - 165} y={1560} width={330} height={44} rx={20} fill="#aeb4bd" stroke={INK} strokeWidth={8} />
        <rect x={W / 2 + 140} y={1568} width={190} height={30} rx={14} fill="#2b2b2b" stroke={INK} strokeWidth={6} />
        <g transform={`rotate(${jig} ${W / 2} 1540)`}>
          <rect x={W / 2 - 16} y={1500} width={32} height={60} rx={8} fill="#2b2b2b" stroke={INK} strokeWidth={6} />
          <circle cx={W / 2} cy={1492} r={22} fill="#2b2b2b" stroke={INK} strokeWidth={6} />
        </g>
        <text x={W / 2 + 120} y={1440} fontFamily={fontFamily} fontWeight={800} fontSize={84} fill="#ffffff" stroke={INK} strokeWidth={10} paintOrder="stroke" transform={`rotate(-12 ${W / 2 + 120} 1440)`}>
          सीटी!
        </text>
      </g>
    </svg>
  );
};

// Show name + series + handle after the button. No "send / follow" ask: Instagram stops recommending posts that ask.
const EndCard: React.FC<{ p: ReelProps; f: number; fps: number }> = ({ p, f, fps }) => {
  const t = f - (p.button_at + 18);
  if (t < 0) return null;
  const s = spring({ frame: t, fps, config: { damping: 11 } });
  return (
    <div style={{ position: "absolute", top: 120, left: 0, right: 0, display: "flex", justifyContent: "center", transform: `translateY(${(1 - s) * -280}px)` }}>
      <div style={{ background: "#ffd23f", border: `6px solid ${INK}`, borderRadius: 36, padding: "12px 44px", textAlign: "center", fontFamily, fontWeight: 800, color: INK, boxShadow: `0 10px 0 ${INK}` }}>
        <div style={{ fontSize: 76, lineHeight: 1.1 }}>{p.show}</div>
        <div style={{ fontSize: 42, color: "#c0172b" }}>{p.series_label} • {p.follow}</div>
      </div>
    </div>
  );
};

// Cover: the text sits low (over the body), so the reaction face above it stays visible in the 3:4 grid crop.
const Cover: React.FC<{ p: ReelProps }> = ({ p }) => (
  <div style={{ position: "absolute", top: 1130, left: 30, right: 30, display: "flex", flexDirection: "column", alignItems: "center", gap: 16, background: "rgba(18,12,28,0.82)", border: `6px solid ${INK}`, borderRadius: 44, padding: "26px 20px 38px" }}>
    <div style={{ background: "#c0172b", color: "#fff", fontFamily, fontWeight: 800, fontSize: 50, padding: "6px 30px", borderRadius: 18, border: `5px solid ${INK}`, transform: "rotate(-3deg)" }}>
      {p.series_label}
    </div>
    <div style={{ fontFamily, fontWeight: 800, fontSize: 124, lineHeight: 1.12, color: "#ffd23f", textAlign: "center", WebkitTextStroke: `10px ${INK}`, paintOrder: "stroke fill", textShadow: `0 12px 0 ${INK}` }}>
      {p.cover_text}
    </div>
    <div style={{ fontFamily, fontWeight: 800, fontSize: 46, color: "#fff" }}>{p.show}</div>
  </div>
);

const emotionOf = (p: ReelProps, c: Character, f: number, cur?: Line): Emotion => {
  const mine = p.lines.filter((l) => l.who === c.id);
  const last = [...mine].reverse().find((l) => l.start <= f);
  if (cur?.who === c.id) return cur.emotion;
  if (f >= p.punch) return p.lines[p.lines.length - 1]?.reactions?.[c.id] ?? "shocked";
  return cur?.reactions?.[c.id] ?? (last && f < last.end + 15 ? last.emotion : "neutral");
};

export const Reel: React.FC<ReelProps> = (p) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cur = lineAt(p.lines, f);
  const cam = camera(p, f, fps);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {p.audio ? <Audio src={staticFile(p.audio)} /> : null}
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute" }}>
        <g transform={`translate(${cam.ax} ${cam.ay}) scale(${cam.z}) translate(${-cam.fx} ${-cam.fy})`}>
          <Background s={p.setting} font={fontFamily} />
          {p.characters.map((c) => {
            const mine = p.lines.filter((l) => l.who === c.id);
            const last = [...mine].reverse().find((l) => l.start <= f);
            const speaking = cur?.who === c.id;
            const recent = last && f < last.end + 15 ? last : undefined;
            const action: Action = recent?.action ?? "none";
            const mouth = speaking ? cur!.mouth[f - cur!.start] ?? 0 : 0;
            const facing = c.side === "left" ? 1 : -1;
            let x = c.x;
            const first = mine[0];
            const off = c.side === "right" ? W + 380 : -380;
            if (first?.action === "walk_in") {
              x = f < first.start ? off : interpolate(f - first.start, [0, 24], [off, c.x], { extrapolateRight: "clamp" });
            }
            const exit = mine.find((l) => l.action === "run_away");
            if (exit && f > exit.start + (exit.end - exit.start) * 0.5) {
              x = interpolate(f, [exit.start + (exit.end - exit.start) * 0.5, exit.end], [c.x, c.x < W / 2 ? -500 : W + 500], { extrapolateRight: "clamp" });
            }
            return (
              <g key={c.id} transform={`translate(${x} ${FLOOR_Y + 6}) scale(${SCALE})`}>
                <Puppet c={c} frame={f} emotion={emotionOf(p, c, f, cur)} action={action} actionT={recent ? f - recent.start : 0} speaking={speaking} mouth={mouth} facing={facing} look={1} />
              </g>
            );
          })}
        </g>
      </svg>
      {p.cover_text ? (
        <Cover p={p} />
      ) : (
        <>
          <Title p={p} f={f} fps={fps} />
          <Subtitle p={p} f={f} />
          <Cooker f={f} at={p.button_at} fps={fps} />
          <EndCard p={p} f={f} fps={fps} />
        </>
      )}
    </AbsoluteFill>
  );
};
