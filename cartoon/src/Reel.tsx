import React from "react";
import { AbsoluteFill, Audio, Easing, Img, OffthreadVideo, Sequence, interpolate, random, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont } from "@remotion/google-fonts/Mukta";
import type { Beat, Format, ReelProps } from "./types";

const { fontFamily } = loadFont("normal", { weights: ["600", "800"], subsets: ["devanagari", "latin"] });

const W = 1080;
const INK = "#0d0d12";
const THEME: Record<Format, { accent: string; filter: string }> = {
  story: { accent: "#ffc83d", filter: "saturate(0.95) contrast(1.05)" },
  money: { accent: "#36d97f", filter: "saturate(1.05) contrast(1.05)" },
  horror: { accent: "#ff3b3b", filter: "grayscale(0.75) sepia(0.15) contrast(1.3) brightness(0.72)" },
  quiz: { accent: "#ffd23f", filter: "none" },
};
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const stroke = (px: number): React.CSSProperties => ({ WebkitTextStroke: `${px}px ${INK}`, paintOrder: "stroke fill" });

const beatAt = (beats: Beat[], f: number) => beats.find((b) => f >= b.start && f < b.end) ?? beats[beats.length - 1];

// Subtitles: ~3 words at a time, timed across the beat's narration by length.
const chunkAt = (b: Beat, f: number) => {
  const words = b.text.split(/\s+/).filter(Boolean);
  const chunks: string[] = [];
  for (let i = 0; i < words.length; i += 3) chunks.push(words.slice(i, i + 3).join(" "));
  const total = chunks.reduce((n, c) => n + c.length, 0) || 1;
  let t = b.start;
  for (let i = 0; i < chunks.length; i++) {
    const end = b.start + ((b.talk_end - b.start) * chunks.slice(0, i + 1).reduce((n, c) => n + c.length, 0)) / total;
    if (f < end) return { text: chunks[i], since: f - Math.round(t) };
    t = end;
  }
  return f < b.talk_end + 6 ? { text: chunks[chunks.length - 1] ?? "", since: 99 } : null;
};

// One beat's picture, inside its own <Sequence> (so a clip plays from its start): a slow zoom (and drift for
// photos), fading in over the previous beat.
// Every picture gets its own soft camera move (eased, so it glides in and settles), never the same as the beat
// before: push in, pull out, pan, tilt, diagonal. Zoom always leaves room for the pan.
const MOVES = [
  { z: [1.18, 1.05], x: [0, 0], y: [0, 0] },
  { z: [1.05, 1.2], x: [0, 0], y: [0, 0] },
  { z: [1.16, 1.16], x: [-70, 70], y: [0, 0] },
  { z: [1.16, 1.16], x: [70, -70], y: [0, 0] },
  { z: [1.12, 1.2], x: [0, 0], y: [60, -60] },
  { z: [1.2, 1.12], x: [-45, 45], y: [-40, 40] },
];

const Media: React.FC<{ b: Beat; i: number; format: Format }> = ({ b, i, format }) => {
  const t = useCurrentFrame();
  const { fps } = useVideoConfig();
  const len = Math.max(1, b.end - b.start + 8);
  const m = MOVES[(i * 5 + 1) % MOVES.length];
  const p = interpolate(t, [0, len], [0, 1], { ...clamp, easing: Easing.inOut(Easing.sin) });
  const calm = b.video ? 0.35 : 1; // a clip already moves
  const zoom = 1 + (interpolate(p, [0, 1], m.z) - 1) * calm;
  const x = interpolate(p, [0, 1], m.x) * calm;
  const y = interpolate(p, [0, 1], m.y) * calm;
  const sway = format === "quiz" ? 0 : Math.sin((b.start + t) / fps * 0.9) * 0.4;
  const fade = i === 0 ? 1 : interpolate(t, [0, 10], [0, 1], clamp);
  const settle = i === 0 ? 1 : interpolate(t, [0, 10], [1.04, 1], { ...clamp, easing: Easing.out(Easing.quad) });
  const flicker = format === "horror" && random(`fl${Math.floor((b.start + t) / 2)}`) > 0.93 ? 0.55 : 1;
  const filter = THEME[format].filter;
  // a picture shown before is reframed: another part of it, closer in, so it reads as a new shot
  const shot = b.shot ?? 0;
  const focus = ["50% 50%", "18% 35%", "82% 65%", "30% 80%", "70% 20%"][shot % 5];
  const closer = 1 + Math.min(shot, 3) * 0.14;
  const move = `scale(${zoom * settle * closer}) translate(${x}px, ${y}px) rotate(${sway}deg)`;
  const full: React.CSSProperties = { width: "100%", height: "100%", objectFit: "cover", objectPosition: focus, filter, transform: move, transformOrigin: focus };
  return (
    <AbsoluteFill style={{ opacity: fade * flicker }}>
      {b.video ? (
        <OffthreadVideo src={staticFile(b.video)} muted style={full} />
      ) : b.fill ? (
        <Img src={staticFile(b.img)} style={full} />
      ) : (
        <>
          <Img src={staticFile(b.bg)} style={{ ...full, transform: `scale(${1.05 + (zoom - 1) / 2})` }} />
          <div style={{ position: "absolute", top: 330, left: 0, width: W, height: 900, overflow: "hidden", boxShadow: "0 20px 60px rgba(0,0,0,0.6)" }}>
            <Img src={staticFile(b.img)} style={full} />
          </div>
        </>
      )}
      {format === "money" ? <Sweep t={t} /> : null}
    </AbsoluteFill>
  );
};

// money: a soft light sweep across each new picture
const Sweep: React.FC<{ t: number }> = ({ t }) => {
  const x = interpolate(t, [4, 34], [-700, 1300], clamp);
  if (t > 34) return null;
  return <AbsoluteFill style={{ background: `linear-gradient(105deg, transparent ${x - 260}px, rgba(255,255,255,0.22) ${x}px, transparent ${x + 260}px)`, mixBlendMode: "screen" }} />;
};

// Floating specks: gold bokeh rising for money, slow dust for horror. Seeded, so every render is the same.
const Specks: React.FC<{ f: number; kind: "money" | "horror" }> = ({ f, kind }) => {
  const H = 1920;
  const n = kind === "money" ? 26 : 40;
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      {Array.from({ length: n }, (_, k) => {
        const r = (s: string) => random(`${kind}${k}${s}`);
        const size = kind === "money" ? 10 + r("s") * 34 : 2 + r("s") * 5;
        const speed = kind === "money" ? 0.6 + r("v") * 1.4 : 0.15 + r("v") * 0.35;
        const y = (((r("y") * H - f * speed) % H) + H) % H;
        const x = r("x") * W + Math.sin(f / (40 + r("w") * 60) + k) * (kind === "money" ? 30 : 18);
        const glow = kind === "money"
          ? `radial-gradient(circle, rgba(255,214,102,${0.35 + r("a") * 0.35}) 0%, rgba(54,217,127,0.12) 55%, transparent 70%)`
          : `rgba(235,230,220,${0.25 + r("a") * 0.4})`;
        return <div key={k} style={{ position: "absolute", left: x, top: y, width: size, height: size, borderRadius: "50%", background: glow, filter: kind === "money" ? "blur(2px)" : "blur(0.6px)" }} />;
      })}
    </AbsoluteFill>
  );
};

// horror: banks of mist drifting slowly across the frame
const Fog: React.FC<{ f: number }> = ({ f }) => (
  <AbsoluteFill style={{ pointerEvents: "none", mixBlendMode: "screen" }}>
    {[0, 1, 2, 3].map((k) => {
      const x = ((f * (0.6 + k * 0.25) + k * 700) % 2400) - 900;
      return <div key={k} style={{ position: "absolute", left: x, top: 500 + k * 330, width: 1300, height: 520, borderRadius: "50%",
        background: "radial-gradient(ellipse, rgba(200,205,215,0.16) 0%, transparent 70%)", filter: "blur(40px)" }} />;
    })}
  </AbsoluteFill>
);

const Grain: React.FC<{ f: number }> = ({ f }) => (
  <AbsoluteFill style={{ mixBlendMode: "overlay", opacity: 0.35 }}>
    <svg width="100%" height="100%">
      <filter id="g">
        <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} seed={f % 30} />
      </filter>
      <rect width="100%" height="100%" filter="url(#g)" />
    </svg>
  </AbsoluteFill>
);

const Vignette: React.FC<{ strong: boolean }> = ({ strong }) => (
  <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 45%, transparent ${strong ? 35 : 55}%, rgba(0,0,0,${strong ? 0.92 : 0.6}) 100%)` }} />
);

const Pill: React.FC<{ text: string; accent: string }> = ({ text, accent }) => (
  <div style={{ position: "absolute", top: 120, width: "100%", display: "flex", justifyContent: "center" }}>
    <div style={{ background: accent, color: INK, fontFamily, fontWeight: 800, fontSize: 46, padding: "4px 30px", borderRadius: 40 }}>{text}</div>
  </div>
);

// The hook: big on the first frame (stops the scroll), then gone so the story has the screen.
const Hook: React.FC<{ text: string; f: number; until: number; fps: number; accent: string; top: number }> = ({ text, f, until, fps, accent, top }) => {
  const pop = spring({ frame: f, fps, config: { damping: 12, stiffness: 160 } });
  const out = interpolate(f, [until - 6, until], [1, 0], clamp);
  if (f >= until) return null;
  return (
    <div style={{ position: "absolute", top, width: "100%", display: "flex", justifyContent: "center", opacity: out, transform: `scale(${0.85 + 0.15 * pop})` }}>
      <div style={{ maxWidth: 960, background: "rgba(10,10,16,0.82)", border: `6px solid ${accent}`, borderRadius: 30, padding: "18px 40px", color: "#fff", fontFamily, fontWeight: 800, fontSize: 86, lineHeight: 1.2, textAlign: "center" }}>
        {text}
      </div>
    </div>
  );
};

const Subtitle: React.FC<{ b: Beat; f: number; fps: number; accent: string; top: number }> = ({ b, f, fps, accent, top }) => {
  const c = chunkAt(b, f);
  if (!c?.text) return null;
  const pop = spring({ frame: c.since, fps, config: { damping: 14, stiffness: 220 } });
  const words = c.text.split(" ");
  return (
    <div style={{ position: "absolute", top, width: "100%", display: "flex", justifyContent: "center", transform: `scale(${0.9 + 0.1 * pop})` }}>
      <div style={{ maxWidth: 980, textAlign: "center", fontFamily, fontWeight: 800, fontSize: 88, lineHeight: 1.18, color: "#fff", ...stroke(12), textShadow: "0 6px 18px rgba(0,0,0,0.7)" }}>
        {words.map((w, i) => (
          <span key={i} style={{ color: i === words.length - 1 ? accent : "#fff" }}>{w}{i < words.length - 1 ? " " : ""}</span>
        ))}
      </div>
    </div>
  );
};

const Stat: React.FC<{ b: Beat; f: number; fps: number; accent: string }> = ({ b, f, fps, accent }) => {
  if (!b.stat) return null;
  const pop = spring({ frame: f - b.start - 4, fps, config: { damping: 9, stiffness: 140 } });
  return (
    <div style={{ position: "absolute", top: 1040, width: "100%", display: "flex", justifyContent: "center", transform: `scale(${pop})` }}>
      <div style={{ background: INK, border: `6px solid ${accent}`, color: accent, fontFamily, fontWeight: 800, fontSize: 120, padding: "0 44px", borderRadius: 28, boxShadow: `0 0 60px ${accent}66` }}>{b.stat}</div>
    </div>
  );
};

const LEVEL = ["", "आसान", "मीडियम", "मुश्किल"];

const QuizCard: React.FC<{ b: Beat; f: number; fps: number }> = ({ b, f, fps }) => {
  const q = b.quiz!;
  const reveal = b.kind === "answer";
  const enter = reveal ? 1 : spring({ frame: f - b.start, fps, config: { damping: 14, stiffness: 150 } });
  const timerLen = b.end - b.talk_end;
  const left = b.kind === "question" && f >= b.talk_end ? Math.max(0, 1 - (f - b.talk_end) / timerLen) : 1;
  const secs = Math.ceil(left * (timerLen / fps));
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 140, transform: `translateY(${(1 - enter) * 80}px)`, opacity: enter }}>
      <div style={{ background: "#ffffff22", color: "#fff", fontFamily, fontWeight: 800, fontSize: 44, padding: "2px 28px", borderRadius: 30 }}>
        सवाल {q.level}/3 • {LEVEL[q.level]}
      </div>
      <div style={{ marginTop: 34, width: 960, background: "#fff", color: INK, borderRadius: 34, padding: "34px 40px", fontFamily, fontWeight: 800, fontSize: 68, lineHeight: 1.25, textAlign: "center", boxShadow: "0 16px 0 #00000055" }}>
        {q.q}
      </div>
      {/* no options on screen: viewers must come up with the answer themselves */}
      <div style={{ marginTop: 40, width: 900, height: 150, display: "flex", alignItems: "center", justifyContent: "center", gap: 24, borderRadius: 30,
        background: reveal ? "#2ecc71" : "#ffffff14", border: `5px ${reveal ? "solid #fff" : "dashed #ffffff66"}`,
        transform: `scale(${reveal ? 1 + 0.06 * spring({ frame: f - b.start, fps, config: { damping: 8 } }) : 1 + 0.03 * Math.sin(f / 5)})` }}>
        {reveal ? (
          <>
            <div style={{ width: 84, height: 84, borderRadius: 42, background: "#fff", color: "#2ecc71", fontFamily, fontWeight: 800, fontSize: 56, display: "flex", alignItems: "center", justifyContent: "center" }}>✓</div>
            <div style={{ color: "#fff", fontFamily, fontWeight: 800, fontSize: 72 }}>{q.options[q.answer]}</div>
          </>
        ) : (
          <div style={{ color: "#ffd23f", fontFamily, fontWeight: 800, fontSize: 96 }}>?</div>
        )}
      </div>
      <div style={{ marginTop: 50, position: "relative", width: 190, height: 190 }}>
      {b.kind === "question" && f >= b.talk_end ? (
        <>
          <svg width={190} height={190} style={{ position: "absolute", transform: "rotate(-90deg)" }}>
            <circle cx={95} cy={95} r={80} stroke="#ffffff33" strokeWidth={16} fill="none" />
            <circle cx={95} cy={95} r={80} stroke="#ffd23f" strokeWidth={16} fill="none" strokeDasharray={2 * Math.PI * 80} strokeDashoffset={2 * Math.PI * 80 * (1 - left)} strokeLinecap="round" />
          </svg>
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontFamily, fontWeight: 800, fontSize: 96 }}>{secs}</div>
        </>
      ) : null}
      </div>
    </AbsoluteFill>
  );
};

export const Reel: React.FC<ReelProps> = (p) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = THEME[p.format];
  const b = beatAt(p.beats, f);
  const quiz = p.format === "quiz";
  const cover = Boolean(p.cover_text);
  const hookUntil = Math.min(p.beats[0]?.talk_end ?? 75, Math.round(2.6 * fps));
  const scare = p.beats.find((x) => x.scare && f >= x.start && f < x.start + 12);
  const shake = scare ? 18 * Math.sin((f - scare.start) * 2.6) * (1 - (f - scare.start) / 12) : 0;
  const capTop = b.fill || quiz ? 1300 : 1290;
  return (
    <AbsoluteFill style={{ background: quiz ? "linear-gradient(160deg, #3a1c71 0%, #2b5876 100%)" : INK, overflow: "hidden" }}>
      {p.audio && !cover ? <Audio src={staticFile(p.audio)} /> : null}
      <AbsoluteFill style={{ transform: `translateX(${shake}px)` }}>
        {p.beats.map((x, k) => (x.img || x.video ? (
          <Sequence key={k} from={x.start} durationInFrames={x.end - x.start + (k + 1 < p.beats.length ? 8 : 0)} layout="none">
            <Media b={x} i={k} format={p.format} />
          </Sequence>
        ) : null))}
      </AbsoluteFill>
      {!quiz ? <Vignette strong={p.format === "horror"} /> : null}
      {!quiz ? <AbsoluteFill style={{ background: "linear-gradient(to bottom, rgba(0,0,0,0.55) 0%, transparent 22%, transparent 55%, rgba(0,0,0,0.75) 100%)" }} /> : null}
      {p.format === "horror" && !cover ? <Fog f={f} /> : null}
      {(p.format === "money" || p.format === "horror") && !cover ? <Specks f={f} kind={p.format} /> : null}
      {p.format === "horror" ? <Grain f={f} /> : null}
      {scare && f - scare.start < 3 ? <AbsoluteFill style={{ background: "#fff", opacity: 0.85 }} /> : null}
      {quiz && b.quiz ? <QuizCard b={b} f={f} fps={fps} /> : null}
      <Pill text={p.label} accent={th.accent} />
      {cover ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <div style={{ maxWidth: 1000, textAlign: "center", color: "#fff", fontFamily, fontWeight: 800, fontSize: 150, lineHeight: 1.1, ...stroke(16), textShadow: `0 10px 0 ${INK}` }}>
            {p.cover_text}
          </div>
          <div style={{ marginTop: 30, background: th.accent, color: INK, fontFamily, fontWeight: 800, fontSize: 64, padding: "4px 36px", borderRadius: 24 }}>{p.hook_text}</div>
        </AbsoluteFill>
      ) : (
        <>
          {!b.quiz ? <Hook text={p.hook_text} f={f} until={hookUntil} fps={fps} accent={th.accent} top={quiz ? 700 : 240} /> : null}
          <Stat b={b} f={f} fps={fps} accent={th.accent} />
          {!(b.kind === "question") && !(quiz && b.kind === "say" && f < hookUntil) ? (
            <Subtitle b={b} f={f} fps={fps} accent={th.accent} top={quiz && b.quiz ? 1560 : capTop} />
          ) : null}
        </>
      )}
      <div style={{ position: "absolute", bottom: 70, width: "100%", textAlign: "center", color: "#ffffffb0", fontFamily, fontWeight: 600, fontSize: 36 }}>{p.handle}</div>
    </AbsoluteFill>
  );
};
