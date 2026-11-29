import { Composition } from "remotion";
import styleJson from "../../style.json";
import { calculateOverlayMetadata, Overlay } from "./Overlay";
import { OverlayProps, Style } from "./style";
import { ToonCompositions } from "./toon/Compositions";
import { GameShortCompositions } from "./gameshort/Compositions";
import { GameLongCompositions } from "./gamelong/Compositions";
import { RbxShortCompositions } from "./rbxshort/Compositions";
import { RbxLongCompositions } from "./rbxlong/Compositions";

const style = styleJson as unknown as Style;

// Defaults are for Studio preview only; render.mjs always passes real props.
const defaultProps: OverlayProps = {
  text: "Potsdam, Sanssouci",
  type: "place",
  durationInFrames: 3 * style.canvas.fps,
  style,
  preset: style.typography.preset ?? "legacy",
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Overlay"
      component={Overlay}
      width={style.canvas.width}
      height={style.canvas.height}
      fps={style.canvas.fps}
      durationInFrames={defaultProps.durationInFrames}
      defaultProps={defaultProps}
      calculateMetadata={calculateOverlayMetadata}
    />
    <ToonCompositions />
    <GameShortCompositions />
    <GameLongCompositions />
    <RbxShortCompositions />
    <RbxLongCompositions />
  </>
);
