import styleJson from "../../../formats/cartoon/style.json";
import { toonTokens, type ToonStyle } from "./tokens.ts";

export const tokens = toonTokens(styleJson as unknown as ToonStyle);
