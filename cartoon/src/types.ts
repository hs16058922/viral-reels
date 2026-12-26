// Props the Python side (automation/comedy/build.py) writes for every reel.

export type Format = "story" | "money" | "horror" | "quiz";

export type Quiz = { q: string; options: string[]; answer: number; level: number };

export type Beat = {
  start: number; // frame the beat starts
  end: number; // frame the next beat starts
  talk_end: number; // frame the narration of this beat ends (a quiz timer runs from here to `end`)
  text: string; // narration, also the subtitles
  kind: "say" | "question" | "answer";
  video: string; // staticFile path of a 9:16 clip cut to this beat ("" for a photo)
  img: string; // staticFile path ("" for quiz and video beats)
  bg: string; // blurred backdrop for a wide photo ("" when the photo fills the frame)
  fill: boolean;
  stat: string; // big number on screen ("" for none)
  scare: boolean;
  shot?: number; // how many earlier beats showed this picture: a repeat is framed as a different shot
  quiz?: Quiz;
};

export type ReelProps = {
  fps: number;
  durationInFrames: number;
  audio: string;
  format: Format;
  label: string; // "सच्ची कहानी #3"
  hook_text: string;
  beats: Beat[];
  handle: string;
  cover_text?: string; // set only when rendering the cover image
};
