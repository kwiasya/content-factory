import { Composition, Folder } from "remotion";
import motionTest from "../../../formats/game-mechanics-short/samples/motion-test.json";
import { calculateGameShortMetadata, GameShort } from "./GameShort";
import { gs } from "./tokens";
import type { GameShortProps } from "./types";

// Studio default: the EN motion test. Renders pass real props (--props); the style
// stills use samples/style-board.json with only `lang` changed.
const defaults = motionTest as unknown as GameShortProps;

export const GameShortCompositions: React.FC = () => (
  <Folder name="GameShort">
    <Composition
      id="GameShort"
      component={GameShort}
      width={gs.canvas.width}
      height={gs.canvas.height}
      fps={gs.canvas.fps}
      durationInFrames={defaults.durationInFrames}
      defaultProps={defaults}
      calculateMetadata={calculateGameShortMetadata}
    />
  </Folder>
);
