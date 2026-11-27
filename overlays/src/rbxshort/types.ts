type FrameRange = {
  at: number;
  frames: number;
};

export type Insert = FrameRange & (
  | { type: "phone_screen"; text?: string; image?: string }
  | { type: "shatter_card" }
  | { type: "day_night" }
  | { type: "time_card"; text: string }
);

export type Bubble = FrameRange & {
  shot: string;
  role: string;
  emoji: string[];
  head: ([number, number, number, number] | null)[];
};

export type RbxShortProps = {
  format?: "roblox-family" | "roblox-world";
  title: string | null;
  bubbles?: Bubble[];
  layout?: "letterbox" | "full";
  frames: string[];
  fps: 30 | 60;
  inserts: Insert[];
  audio: string | null;
  localFonts: boolean;
};
