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

export type RbxShortProps = {
  title: string;
  layout?: "letterbox" | "full";
  frames: string[];
  fps: 30 | 60;
  inserts: Insert[];
  audio: string | null;
  localFonts: boolean;
};
