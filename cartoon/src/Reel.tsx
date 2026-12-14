import React from "react";
import { AbsoluteFill, Audio, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont } from "@remotion/google-fonts/Baloo2";
import { Background, FLOOR_Y, H, W } from "./Backgrounds";
import { Puppet } from "./Puppet";
import type { Action, Emotion, Line, ReelProps } from "./types";

const { fontFamily } = loadFont("normal", { weights: ["600", "800"], subsets: ["devanagari", "latin"] });

const PIVOT_Y = 1050; // zoom around the middle: signs at the top and feet at the floor both stay in frame

const lineAt = (lines: Line[], f: number) => lines.find((l) => f >= l.start && f < l.end);

// Camera target: centre on whoever is talking (a little), averaged over the last frames so moves are smooth.
const cameraX = (p: ReelProps, f: number) => {
  let sum = 0;
  const N = 10;
  for (let k = 0; k < N; k++) {
    const l = lineAt(p.lines, Math.max(0, f - k));
    const c = l && p.characters.find((x) => x.id === l.who);
    sum += c ? (W / 2 - c.x) * 0.22 : 0;
  }
  return sum / N;
};

const Hook: React.FC<{ text: string; f: number; fps: number; until: number }> = ({ text, f, fps, until }) => {
  // Big teaser first, then it shrinks to a small title strip that stays up (viewers who keep watching are still
  // promised the payoff).
  const pop = spring({ frame: f, fps, config: { damping: 9, stiffness: 160 } });
  const small = interpolate(f, [until, until + 8], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", top: 170 - 90 * small, left: 50, right: 50, display: "flex", justifyContent: "center" }}>
      <div
        style={{
          transform: `scale(${(0.8 + 0.2 * pop) * (1 - 0.45 * small)}) rotate(${(-2 + Math.sin(f / 8)) * (1 - small)}deg)`,
          background: "#ffd23f",
          color: "#1a1a1a",
          border: "8px solid #1a1a1a",
          borderRadius: 34,
          padding: "26px 40px",
          fontFamily,
          fontWeight: 800,
          fontSize: 82,
          lineHeight: 1.25,
          textAlign: "center",
          boxShadow: "0 14px 0 #1a1a1a",
        }}
      >
        {text}
      </div>
    </div>
  );
};

const Subtitle: React.FC<{ p: ReelProps; f: number }> = ({ p, f }) => {
  const l = lineAt(p.lines, f);
  if (!l) return null;
  const c = p.characters.find((x) => x.id === l.who);
  const k = interpolate(f - l.start, [0, 5], [0.85, 1], { extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", top: FLOOR_Y + 70, left: 40, right: 40, display: "flex", flexDirection: "column", alignItems: "center", transform: `scale(${k})` }}>
      {c && (
        <div style={{ background: c.color, color: "#fff", fontFamily, fontWeight: 800, fontSize: 44, padding: "4px 24px", borderRadius: 20, marginBottom: 12, border: "4px solid #1a1a1a" }}>
          {c.name}
        </div>
      )}
      <div
        style={{
          fontFamily,
          fontWeight: 800,
          fontSize: 66,
          lineHeight: 1.3,
          color: "#fff",
          textAlign: "center",
          WebkitTextStroke: "3px #1a1a1a",
          paintOrder: "stroke fill",
          textShadow: "0 6px 0 #1a1a1a",
          background: "rgba(20,16,30,0.45)",
          borderRadius: 28,
          padding: "10px 26px",
        }}
      >
        {l.text}
      </div>
    </div>
  );
};

// "HA HA" bursts after the punchline (drawn text: no emoji font needed on the render machine).
const Laughs: React.FC<{ f: number; punch: number; end: number }> = ({ f, punch, end }) => {
  const t = f - (punch + 10);
  if (t < 0) return null;
  return (
    <>
      {[0, 1, 2, 3].map((i) => {
        const s = spring({ frame: t - i * 7, fps: 30, config: { damping: 8 } });
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: [60, 720, 380, 80][i],
              top: [470, 520, 330, 260][i],
              transform: `scale(${s}) rotate(${[-14, 12, 8, -10][i]}deg)`,
              fontFamily,
              fontWeight: 800,
              fontSize: 92,
              color: ["#ff3d6e", "#ffd23f", "#3ddc97", "#4fc3f7"][i],
              WebkitTextStroke: "4px #1a1a1a",
              paintOrder: "stroke fill",
              opacity: f > end - 3 ? 0 : 1,
            }}
          >
            {i % 2 ? "हा हा!" : "HAHA"}
          </div>
        );
      })}
    </>
  );
};

// Cover image: big tap-bait text over the punchline moment (characters mid-reaction), inside the 3:4 grid crop.
const Cover: React.FC<{ text: string; tag?: string }> = ({ text, tag }) => (
  <div style={{ position: "absolute", top: 170, left: 30, right: 30, display: "flex", flexDirection: "column", alignItems: "center", gap: 18, background: "rgba(18,12,28,0.82)", border: "6px solid #1a1a1a", borderRadius: 44, padding: "30px 20px 40px" }}>
    <div style={{ background: "#c0172b", color: "#fff", fontFamily, fontWeight: 800, fontSize: 46, padding: "6px 30px", borderRadius: 18, border: "5px solid #1a1a1a", transform: "rotate(-3deg)" }}>
      {tag || "सैवेज जोक"}
    </div>
    <div style={{ fontFamily, fontWeight: 800, fontSize: 128, lineHeight: 1.12, color: "#ffd23f", textAlign: "center", WebkitTextStroke: "10px #1a1a1a", paintOrder: "stroke fill", textShadow: "0 12px 0 #1a1a1a" }}>
      {text}
    </div>
  </div>
);

// "Send + follow @handle" card while the spoken CTA plays.
const Follow: React.FC<{ f: number; from: number; handle?: string }> = ({ f, from, handle }) => {
  if (!handle || f < from) return null;
  const s = spring({ frame: f - from, fps: 30, config: { damping: 10 } });
  return (
    <div style={{ position: "absolute", top: 120, left: 0, right: 0, display: "flex", justifyContent: "center", transform: `translateY(${(1 - s) * -260}px)` }}>
      <div style={{ background: "#ffd23f", border: "6px solid #1a1a1a", borderRadius: 36, padding: "14px 44px", textAlign: "center", fontFamily, fontWeight: 800, color: "#1a1a1a", boxShadow: "0 10px 0 #1a1a1a" }}>
        <div style={{ fontSize: 44 }}>दोस्त को भेजो + फॉलो करो</div>
        <div style={{ fontSize: 68, color: "#c0172b" }}>{handle}</div>
      </div>
    </div>
  );
};

export const Reel: React.FC<ReelProps> = (p) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cur = lineAt(p.lines, f);
  const punchT = f - p.punch;
  const zoom = 1.14 + (punchT >= 0 ? 0.14 * Math.min(1, punchT / 6) : 0); // base zoom hides the edges while panning
  const shake = punchT >= 0 && punchT < 12 ? 14 * Math.sin(punchT * 2.2) * (1 - punchT / 12) : 0;
  const camX = cameraX(p, f);
  const hookUntil = Math.min(p.lines[0]?.end ?? 90, 3 * fps);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {p.audio ? <Audio src={staticFile(p.audio)} /> : null}
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute" }}>
        <g transform={`translate(${W / 2 + camX + shake} ${PIVOT_Y}) scale(${zoom}) translate(${-W / 2} ${-PIVOT_Y})`}>
          <Background s={p.setting} font={fontFamily} />
          {p.characters.map((c, idx) => {
            const mine = p.lines.filter((l) => l.who === c.id);
            const last = [...mine].reverse().find((l) => l.start <= f);
            const speaking = cur?.who === c.id;
            const recent = last && f < last.end + 15 ? last : undefined;
            const action: Action = recent?.action ?? "none";
            const actionT = recent ? f - recent.start : 0;
            let emotion: Emotion = speaking ? cur!.emotion : (cur?.reactions?.[c.id] ?? (recent ? recent.emotion : "neutral"));
            if (f >= p.punch && !speaking) emotion = p.lines[p.lines.length - 1]?.reactions?.[c.id] ?? emotion;
            const mouth = speaking ? cur!.mouth[f - cur!.start] ?? 0 : 0;
            const speaker = cur && p.characters.find((x) => x.id === cur.who);
            const facing = c.side === "left" ? 1 : c.side === "right" ? -1 : speaker && speaker.x < c.x ? -1 : 1;
            // entrances and exits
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
            const scale = p.characters.length > 2 ? 1.0 : 1.18;
            return (
              <g key={c.id} transform={`translate(${x} ${FLOOR_Y + 6}) scale(${scale})`} style={{ zIndex: idx }}>
                <Puppet c={c} frame={f} emotion={emotion} action={action} actionT={actionT} speaking={speaking} mouth={mouth} facing={facing} look={1} />
              </g>
            );
          })}
        </g>
      </svg>
      {p.cover_text ? (
        <Cover text={p.cover_text} tag={p.cover_tag} />
      ) : (
        <>
          <Hook text={p.hook_text} f={f} fps={fps} until={hookUntil} />
          <Subtitle p={p} f={f} />
          <Laughs f={f} punch={p.punch} end={p.durationInFrames} />
          <Follow f={f} from={p.cta_at ?? (p.lines[p.lines.length - 1]?.end ?? p.punch) + 12} handle={p.follow} />
        </>
      )}
    </AbsoluteFill>
  );
};
