// The Roblox family assembler renders opaque Rec.709 pictures.
import { Config } from "@remotion/cli/config";

Config.setRspack(true);
Config.setColorSpace("bt709");
