import React from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, random, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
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
const Media: React.FC<{ b: Beat; i: number; format: Format }> = ({ b, i, format }) => {
  const t = useCurrentFrame();
  const len = Math.max(1, b.end - b.start);
  const zoom = interpolate(t, [0, len], [1.0, b.video ? 1.06 : 1.12], clamp);
  const drift = b.video ? 0 : interpolate(t, [0, len], [0, i % 2 ? 30 : -30], clamp);
  const fade = i === 0 ? 1 : interpolate(t, [0, 8], [0, 1], clamp);
  const flicker = format === "horror" && random(`fl${Math.floor((b.start + t) / 2)}`) > 0.93 ? 0.55 : 1;
  const filter = THEME[format].filter;
  const full: React.CSSProperties = { width: "100%", height: "100%", objectFit: "cover", filter, transform: `scale(${zoom}) translateX(${drift}px)` };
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
    </AbsoluteFill>
  );
};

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
      <div style={{ marginTop: 40, display: "flex", flexDirection: "column", gap: 26 }}>
        {q.options.map((o, i) => {
          const right = reveal && i === q.answer;
          const wrong = reveal && i !== q.answer;
          return (
            <div key={i} style={{ width: 900, display: "flex", alignItems: "center", gap: 26, background: right ? "#2ecc71" : "#ffffff1f", border: `5px solid ${right ? "#fff" : "#ffffff55"}`, borderRadius: 26, padding: "14px 30px", opacity: wrong ? 0.35 : 1, transform: right ? `scale(${1 + 0.06 * spring({ frame: f - b.start, fps, config: { damping: 8 } })})` : undefined }}>
              <div style={{ width: 72, height: 72, borderRadius: 36, background: right ? "#fff" : "#ffd23f", color: INK, fontFamily, fontWeight: 800, fontSize: 46, display: "flex", alignItems: "center", justifyContent: "center" }}>{right ? "✓" : "ABC"[i]}</div>
              <div style={{ color: "#fff", fontFamily, fontWeight: 800, fontSize: 60 }}>{o}</div>
            </div>
          );
        })}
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
