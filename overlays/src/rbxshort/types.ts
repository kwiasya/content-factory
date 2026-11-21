type FrameRange = {
  /** Absolute, zero-based frame offset in the assembled episode. */
  at: number;
  /** The number of frames this insert covers. */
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
  /** Public paths in playback order. Empty only in the unstaged Studio example. */
  frames: string[];
  fps: 30 | 60;
  inserts: Insert[];
  audio: string | null;
  localFonts: boolean;
};
