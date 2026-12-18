import React from "react";
import { Composition } from "remotion";
import { Reel } from "./Reel";
import type { ReelProps } from "./types";

const look = (o: Partial<ReelProps["characters"][0]["look"]>) => ({
  body: "thin", head: "round", skin: "#e0ac69", hair: "side_part", hair_color: "#1b1b1b", mustache: "none", beard: "none",
  glasses: "none", outfit: "shirt", outfit_color: "#3a7bd5", pants_color: "#2d3436", accessory: "none", eyes: "normal", ...o,
}) as ReelProps["characters"][0]["look"];

// Studio preview only; real reels pass their props from automation/comedy.
const sample: ReelProps = {
  fps: 30,
  durationInFrames: 300,
  audio: "",
  hook_text: "बगीचा बेच दो!",
  show: "बंटी का घर",
  series_label: "घर की अदालत #1",
  setting: { place: "living_room", time: "evening" },
  characters: [
    { id: "papa", name: "पापा", side: "left", x: 300, color: "#c0392b", look: look({ body: "round", hair: "receding", mustache: "thick", outfit: "vest", glasses: "square" }) },
    { id: "pappu", name: "पप्पू", side: "right", x: 780, color: "#2980b9", look: look({ body: "kid", hair: "spiky", outfit: "tshirt", outfit_color: "#f39c12", eyes: "big" }) },
  ],
  lines: [
    { who: "pappu", text: "पापा, मुझे 500 रुपये चाहिए!", emotion: "happy", action: "jump", start: 0, end: 90, mouth: Array.from({ length: 90 }, (_, i) => Math.abs(Math.sin(i / 3))) },
    { who: "papa", text: "पैसे पेड़ पर उगते हैं क्या?", emotion: "angry", action: "point", start: 95, end: 170, mouth: Array.from({ length: 75 }, (_, i) => Math.abs(Math.sin(i / 3))) },
    { who: "pappu", text: "तो फिर बगीचा बेच दो!", emotion: "smug", action: "shrug", start: 175, end: 235, mouth: Array.from({ length: 60 }, (_, i) => Math.abs(Math.sin(i / 3))), reactions: { papa: "shocked" } },
  ],
  shots: [
    { at: 0, on: "pappu", shake: false },
    { at: 95, on: "papa", shake: false },
    { at: 175, on: "pappu", shake: false },
    { at: 237, on: "papa", shake: true },
  ],
  punch: 175,
  button_at: 238,
  follow: "@ulti__hasi",
};

export const Root: React.FC = () => (
  <Composition
    id="Reel"
    component={Reel}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={240}
    defaultProps={sample}
    calculateMetadata={({ props }) => ({ durationInFrames: props.durationInFrames, fps: props.fps })}
  />
);
