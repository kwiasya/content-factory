import { Composition, Folder } from "remotion";
import sample from "./sample.json";
import { calculateGameLongMetadata, GameLong } from "./GameLong";
import { gl } from "./tokens";
import type { GameLongProps } from "./types";

// Studio default: a media-free sample (a timeline, a rename, a strike, a note, a paged quote and captions).
// Renders pass real props from `gamelong.mjs props`.
const defaults = sample as unknown as GameLongProps;

export const GameLongCompositions: React.FC = () => (
  <Folder name="GameLong">
    <Composition
      id="GameLong"
      component={GameLong}
      width={gl.canvas.width}
      height={gl.canvas.height}
      fps={gl.canvas.fps}
      durationInFrames={defaults.durationInFrames}
      defaultProps={defaults}
      calculateMetadata={calculateGameLongMetadata}
    />
  </Folder>
);
