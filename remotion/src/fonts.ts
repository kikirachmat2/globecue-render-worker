import { loadFont as loadSpaceGrotesk } from "@remotion/google-fonts/SpaceGrotesk";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";

const spaceGrotesk = loadSpaceGrotesk("normal", { weights: ["700"], subsets: ["latin"] });
const inter = loadInter("normal", { weights: ["600", "700", "800"], subsets: ["latin"] });
const mono = loadMono("normal", { weights: ["500", "700"], subsets: ["latin"] });

export const FONT_DISPLAY = spaceGrotesk.fontFamily;
export const FONT_SANS = inter.fontFamily;
export const FONT_MONO = mono.fontFamily;
