// The greeting screen's screenshot suite (docs/conventions/typescript.md,
// TS-11): the state table in greeting_states.tsx, captured and compared
// against the goldens under __screenshots__/.
import { screenshotSuite } from "../../screenshots/screenshots";

import { SURFACE } from "./greeting_states";

screenshotSuite(SURFACE);
