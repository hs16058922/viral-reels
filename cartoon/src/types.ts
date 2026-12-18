// Props the Python side (automation/comedy) writes for every reel.

export type Emotion = "neutral" | "happy" | "angry" | "shocked" | "sad" | "smug" | "confused" | "laughing" | "scared" | "shy";
export type Action =
  | "none" | "jump" | "shake" | "facepalm" | "point" | "fall" | "dance" | "wave" | "laugh" | "shrug" | "nod"
  | "walk_in" | "run_away" | "spin" | "slap_table" | "cry";

export type Look = {
  body: "thin" | "round" | "tall" | "short" | "kid" | "muscular";
  head: "round" | "oval" | "square" | "long";
  skin: string;
  hair: "bald" | "spiky" | "side_part" | "long" | "bun" | "curly" | "ponytail" | "cap" | "turban" | "receding" | "puff" | "braid" | "crown";
  hair_color: string;
  mustache: "none" | "thin" | "thick" | "handlebar";
  beard: "none" | "stubble" | "full" | "goatee";
  glasses: "none" | "round" | "square" | "sunglasses";
  outfit: "kurta" | "shirt" | "tshirt" | "saree" | "suit" | "uniform" | "vest" | "hoodie" | "lab_coat" | "school" | "robe" | "ghost_sheet";
  outfit_color: string;
  pants_color: string;
  accessory: "none" | "tie" | "chain" | "scarf" | "bindi" | "earrings" | "tilak" | "watch" | "gamcha";
  eyes: "normal" | "big" | "sleepy" | "small";
};

export type Character = { id: string; name: string; look: Look; side: "left" | "right" | "center"; x: number; color: string };

export type Line = {
  who: string;
  text: string;
  emotion: Emotion;
  action: Action;
  start: number; // frame
  end: number; // frame
  mouth: number[]; // 0..1 per frame from start (lip flap from the audio)
  reactions?: Record<string, Emotion>; // how listeners react during this line
};

export type Setting = {
  place: string;
  time: "day" | "evening" | "night";
  sign_text?: string;
  wall?: string;
  accent?: string;
};

export type Shot = { at: number; on: string; shake: boolean }; // on: a character id or "wide"

export type ReelProps = {
  fps: number;
  durationInFrames: number;
  audio: string;
  hook_text: string;
  show: string; // "बंटी का घर"
  series_label: string; // "मम्मी लॉजिक #7"
  setting: Setting;
  characters: Character[];
  lines: Line[];
  shots: Shot[];
  punch: number; // frame where the button line starts
  button_at: number; // frame where the cooker whistles
  follow?: string; // channel handle shown on the end card
  cover_text?: string; // set only when rendering the cover image
};
