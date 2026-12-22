/**
 * Zod, configured before any schema is built. The content security policy forbids eval, and Zod
 * would otherwise probe for it.
 */

import { z } from "zod";

z.config({ jitless: true });

export { z };
