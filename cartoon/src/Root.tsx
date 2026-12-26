import React from "react";
import { Composition } from "remotion";
import { Reel } from "./Reel";
import type { ReelProps } from "./types";

// Studio preview only; real reels pass their props from automation/comedy/build.py.
const quiz = { q: "ऐसी कौन सी चीज़ है जो जितनी बढ़ती है, उतनी कम दिखती है?", options: ["धुआँ", "अँधेरा", "पानी"], answer: 1, level: 1 };
const sample: ReelProps = {
  fps: 30,
  durationInFrames: 330,
  audio: "",
  format: "quiz",
  label: "दिमाग़ लगाओ #1",
  hook_text: "तीसरा सवाल 90% गलत करते हैं",
  beats: [
    { start: 0, end: 75, talk_end: 70, text: "तीन सवाल, तीन सेकंड, चलो देखते हैं!", kind: "say", video: "", img: "", bg: "", fill: false, stat: "", scare: false },
    { start: 75, end: 225, talk_end: 135, text: quiz.q, kind: "question", video: "", img: "", bg: "", fill: false, stat: "", scare: false, quiz },
    { start: 225, end: 330, talk_end: 300, text: "जवाब है: अँधेरा. जितना बढ़े, उतना कम दिखे.", kind: "answer", video: "", img: "", bg: "", fill: false, stat: "", scare: false, quiz },
  ],
  handle: "@hairat_hindi",
};

export const Root: React.FC = () => (
  <Composition
    id="Reel"
    component={Reel}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={330}
    defaultProps={sample}
    calculateMetadata={({ props }) => ({ durationInFrames: props.durationInFrames, fps: props.fps })}
  />
);
