// The app's browser project (docs/conventions/typescript.md, TS-11): its
// Vite config run in the pinned Chromium against the committed goldens. A
// screenshot_test names it; the settings live in the shared tooling.
import { screenshotConfig } from "../screenshots/browser_config";

import base from "./vite.config";

export default await screenshotConfig(base);
