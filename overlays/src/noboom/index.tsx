// Entry for the GameShortNoBoom composition (see GameShortNoBoom.tsx). Not registered in src/Root.tsx.
import React from "react";
import { Composition, registerRoot } from "remotion";
import motionTest from "../../../formats/game-mechanics-short/samples/motion-test.json";
import { calculateNoBoomMetadata, GameShortNoBoom } from "./GameShortNoBoom";
import { gs } from "../gameshort/tokens";
import type { GameShortProps } from "../gameshort/types";

const defaults = motionTest as unknown as GameShortProps;
const Root: React.FC = () => (
  <Composition id="GameShortNoBoom" component={GameShortNoBoom} width={gs.canvas.width} height={gs.canvas.height} fps={gs.canvas.fps}
    durationInFrames={defaults.durationInFrames} defaultProps={defaults} calculateMetadata={calculateNoBoomMetadata} />
);
registerRoot(Root);
